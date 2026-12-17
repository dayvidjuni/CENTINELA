"""Aplicación OS-Ken de CENTINELA: conmutador L2 con aprendizaje MAC sobre OpenFlow 1.3.

Lógica de RED (este módulo): eventos OpenFlow, aprendizaje MAC, flujos, estadísticas.
Lógica de APLICACIÓN (otros módulos): políticas (policy.py), cuarentenas (quarantine.py),
estado/registro (state.py), API local (rest.py), configuración (config.py).

Cuarentena (fase 8): flujos DROP de prioridad 200 con cookie propia y hard_timeout. El switch
los elimina solo al expirar, de modo que la conectividad vuelve aunque fallen el procesador de
alertas o este controlador. Reiniciar el controlador NO borra esos flujos (cookie distinta).

Ejecutar SIEMPRE junto con os_ken.controller.ofp_handler (el paquete de PyPI no lo carga solo):
  osken-manager --ofp-listen-host 127.0.0.1 --ofp-tcp-listen-port 6653 \
      os_ken.controller.ofp_handler centinela_controller.app
"""
from __future__ import annotations

import math
import os
import time

from os_ken.base import app_manager
from os_ken.controller import ofp_event
from os_ken.controller.handler import (CONFIG_DISPATCHER, DEAD_DISPATCHER,
                                       MAIN_DISPATCHER, set_ev_cls)
from os_ken.lib import hub
from os_ken.lib.packet import ether_types, ethernet, packet
from os_ken.ofproto import ofproto_v1_3

from . import __version__
from .config import ControllerConfig
from .policy import Action, QuarantineAwarePolicy, build_policy
from .quarantine import QuarantineError, QuarantineManager, iso, utcnow
from .rest import make_wsgi_app
from .state import NetworkState, dpid_str

COOKIE_MASK = 0xFFFFFFFFFFFFFFFF
PRIO_TABLE_MISS = 0
PRIO_MONITOR_DROP = 100
PRIO_FOREIGN_DROP = 90


class CentinelaController(app_manager.OSKenApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cfg = ControllerConfig.load()
        self.state = NetworkState(self.cfg.state_file, self.cfg.event_log,
                                  self.cfg.max_events, __version__)
        qc = self.cfg.quarantine
        self.q_cookie, self.q_priority = int(qc["cookie"]), int(qc["priority"])
        self.quarantines = QuarantineManager(self.cfg.inventory, qc["allowed_durations"],
                                             qc["default_duration"], qc["max_duration"],
                                             qc.get("state_file"))
        self.policy = QuarantineAwarePolicy(build_policy(self.cfg.policy, self.cfg.denied_macs),
                                            self.quarantines.active_macs)
        self.state.policy = self.policy.describe()
        self.datapaths: dict[int, object] = {}
        self._flow_buf: dict[int, list] = {}
        self._port_buf: dict[int, list] = {}
        self._barriers: dict[int, object] = {}
        self._q_changed = 0.0      # instante (monotónico) del último cambio de cuarentenas
        self._ultimo_evento_flujo: dict = {}
        self.api_token = self._read_token()
        self.state.event("controller_start",
                         f"Controlador CENTINELA {__version__} iniciado (OpenFlow 1.3, "
                         f"política {self.policy.name})")
        for q in self.quarantines.load():
            self.state.event("quarantine_end",
                             f"Cuarentena {q.id} de {q.target} expiró mientras el controlador estaba detenido "
                             f"(el switch ya la había retirado por hard_timeout)", target=q.target,
                             quarantine_id=q.id, end_reason=q.end_reason)
        for q in self.quarantines.active.values():
            self.state.event("quarantine_recovered",
                             f"Cuarentena activa de {q.target} recuperada tras reinicio "
                             f"({q.remaining_s():.0f}s restantes)", target=q.target, quarantine_id=q.id)
        self._threads = [hub.spawn(self._monitor_loop), hub.spawn(self._serve_rest),
                         hub.spawn(self._quarantine_loop)]

    def _read_token(self) -> str | None:
        try:
            with open(self.cfg.api_token_file, encoding="utf-8") as fh:
                tok = fh.read().strip()
            return tok if len(tok) >= 16 else None
        except OSError:
            self.state.event("api_token", "Sin token de API: operaciones de cuarentena deshabilitadas",
                             level="warning")
            return None

    # ================================================================ utilidades
    def _port_name(self, port: int) -> str:
        if port == 0xFFFFFFFE:
            return "LOCAL (Centinela)"
        return self.cfg.port_names.get(port, str(port))

    def _add_flow(self, dp, priority, match, actions, idle=0, hard=0, notify=False):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        inst = [parser.OFPInstructionActions(ofp.OFPIT_APPLY_ACTIONS, actions)] if actions else []
        dp.send_msg(parser.OFPFlowMod(
            datapath=dp, cookie=self.cfg.cookie, priority=priority, match=match,
            instructions=inst, idle_timeout=idle, hard_timeout=hard,
            flags=ofp.OFPFF_SEND_FLOW_REM if notify else 0))

    def _delete_flows(self, dp, match=None):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        dp.send_msg(parser.OFPFlowMod(
            datapath=dp, cookie=self.cfg.cookie, cookie_mask=COOKIE_MASK,
            table_id=ofp.OFPTT_ALL, command=ofp.OFPFC_DELETE,
            out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY,
            match=match or parser.OFPMatch()))

    # ===================================================== conexión del switch
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def on_switch_features(self, ev):
        dp = ev.msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        # Estado limpio: borrar flujos previos de CENTINELA (p. ej. tras reiniciar el controlador)
        self._delete_flows(dp)
        # Table-miss: lo desconocido se envía al controlador completo (sin buffer)
        self._add_flow(dp, PRIO_TABLE_MISS, parser.OFPMatch(),
                       [parser.OFPActionOutput(ofp.OFPP_CONTROLLER, ofp.OFPCML_NO_BUFFER)])
        # Lo que entre por el puerto espejo (mon0) nunca se reenvía
        for p in self.cfg.monitor_ports:
            self._add_flow(dp, PRIO_MONITOR_DROP, parser.OFPMatch(in_port=p), [])
        # Tramas de origen ajeno al laboratorio (p. ej. taps libvirt del anfitrión, fe:54:00:*)
        for spec in self.cfg.drop_src_macs:
            mac, _, mask = spec.partition("/")
            m = parser.OFPMatch(eth_src=(mac, mask) if mask else mac)
            self._add_flow(dp, PRIO_FOREIGN_DROP, m, [])
        # Cuarentenas activas (p. ej. tras reiniciar el controlador): se reafirman con el tiempo restante
        for q in self.quarantines.active.values():
            self._q_install(dp, q)
        self.state.switch_up(dp.id, f"{dp.address[0]}:{dp.address[1]}",
                             ev.msg.n_tables, ofp.OFP_VERSION)
        self.state.event("switch_features",
                         f"Switch {dpid_str(dp.id)} negoció OpenFlow 0x{ofp.OFP_VERSION:02x} "
                         f"(1.3), {ev.msg.n_tables} tablas; table-miss instalado",
                         dpid=dpid_str(dp.id), ofp_version=ofp.OFP_VERSION)

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def on_state_change(self, ev):
        dp = ev.datapath
        if dp.id is None:
            return
        if ev.state == MAIN_DISPATCHER and dp.id not in self.datapaths:
            self.datapaths[dp.id] = dp
            self.state.event("switch_connected", f"Switch {dpid_str(dp.id)} conectado",
                             dpid=dpid_str(dp.id))
        elif ev.state == DEAD_DISPATCHER and dp.id in self.datapaths:
            del self.datapaths[dp.id]
            self.state.switch_down(dp.id)
            self.state.event("switch_disconnected", f"Switch {dpid_str(dp.id)} desconectado",
                             level="warning", dpid=dpid_str(dp.id))
        self.state.persist()

    # ========================================================== aprendizaje L2
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def on_packet_in(self, ev):
        msg = ev.msg
        dp = msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        in_port = msg.match["in_port"]
        if in_port in self.cfg.monitor_ports:
            return
        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)
        if eth is None or eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return
        self.state.counters["packet_in"] += 1
        src, dst, d = eth.src, eth.dst, dpid_str(dp.id)

        prev = self.state.mac_table.get(d, {}).get(src)
        if self.state.learn(dp.id, src, in_port):
            if prev is not None:   # la MAC cambió de puerto: invalidar sus flujos
                self._delete_flows(dp, parser.OFPMatch(eth_dst=src))
                self._delete_flows(dp, parser.OFPMatch(eth_src=src))
            self.state.event("mac_learned",
                             f"MAC {src} aprendida en puerto {self._port_name(in_port)}",
                             dpid=d, mac=src, port=in_port)

        decision = self.policy.decide(dp.id, in_port, src, dst)
        match = parser.OFPMatch(in_port=in_port, eth_src=src, eth_dst=dst)
        if decision.action == Action.DROP:
            self.state.counters["drops_policy"] += 1
            if not decision.install_flow:
                return      # se descarta solo este paquete; el switch ya aplica la cuarentena
            self._add_flow(dp, self.cfg.flow_priority + 10, match, [],
                           idle=self.cfg.flow_idle_timeout, notify=True)
            self.state.event("policy_drop", f"{src}→{dst} bloqueado: {decision.reason}",
                             level="warning", dpid=d, src=src, dst=dst)
            return

        entry = self.state.mac_table.get(d, {}).get(dst)
        out_port = entry["port"] if entry else ofp.OFPP_FLOOD
        if out_port == in_port:
            return   # no devolver tramas por el puerto de entrada
        actions = [parser.OFPActionOutput(out_port)]
        if out_port != ofp.OFPP_FLOOD:
            self._add_flow(dp, self.cfg.flow_priority, match, actions,
                           idle=self.cfg.flow_idle_timeout, hard=self.cfg.flow_hard_timeout,
                           notify=True)
            self.state.counters["flows_installed"] += 1
            # Una ráfaga de paquetes puede llegar antes de que el switch aplique el flujo: se
            # registra un único evento por par y puerto cada 2 s (los contadores siguen siendo exactos)
            clave, ahora = (dp.id, in_port, src, dst), time.monotonic()
            if ahora - self._ultimo_evento_flujo.get(clave, 0) < 2:
                pass
            else:
                self._ultimo_evento_flujo[clave] = ahora
                self.state.event("flow_installed",
                                 f"Flujo {src}→{dst}: puerto {self._port_name(in_port)} → "
                                 f"{self._port_name(out_port)}",
                                 dpid=d, src=src, dst=dst, in_port=in_port, out_port=out_port)
        else:
            self.state.counters["floods"] += 1
        data = msg.data if msg.buffer_id == ofp.OFP_NO_BUFFER else None
        dp.send_msg(parser.OFPPacketOut(datapath=dp, buffer_id=msg.buffer_id,
                                        in_port=in_port, actions=actions, data=data))

    # ================================================== mensajes asíncronos
    @set_ev_cls(ofp_event.EventOFPFlowRemoved, MAIN_DISPATCHER)
    def on_flow_removed(self, ev):
        msg = ev.msg
        ofp = msg.datapath.ofproto
        reason = {ofp.OFPRR_IDLE_TIMEOUT: "idle_timeout", ofp.OFPRR_HARD_TIMEOUT: "hard_timeout",
                  ofp.OFPRR_DELETE: "delete"}.get(msg.reason, str(msg.reason))
        m = dict(msg.match.items())
        if msg.cookie == self.q_cookie:
            self.state.event("quarantine_flow_removed",
                             f"Flujo de cuarentena {m} retirado por el switch ({reason}); "
                             f"descartó {msg.packet_count} paquetes", dpid=dpid_str(msg.datapath.id),
                             reason=reason, packets=msg.packet_count, match=m)
            return
        self.state.counters["flows_removed"] += 1
        self.state.event("flow_removed",
                         f"Flujo {m.get('eth_src')}→{m.get('eth_dst')} eliminado ({reason}): "
                         f"{msg.packet_count} paquetes, {msg.byte_count} bytes",
                         dpid=dpid_str(msg.datapath.id), reason=reason,
                         packets=msg.packet_count, bytes=msg.byte_count, match=m)

    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def on_port_status(self, ev):
        msg = ev.msg
        ofp = msg.datapath.ofproto
        reason = {ofp.OFPPR_ADD: "añadido", ofp.OFPPR_DELETE: "eliminado",
                  ofp.OFPPR_MODIFY: "modificado"}.get(msg.reason, str(msg.reason))
        p = msg.desc
        link_down = bool(p.state & ofp.OFPPS_LINK_DOWN)
        self.state.event("port_status",
                         f"Puerto {p.name.decode(errors='replace')} ({p.port_no}) {reason}"
                         f"{' — enlace caído' if link_down else ''}",
                         level="warning" if link_down else "info",
                         dpid=dpid_str(msg.datapath.id), port=p.port_no, reason=reason)

    @set_ev_cls(ofp_event.EventOFPErrorMsg, [CONFIG_DISPATCHER, MAIN_DISPATCHER])
    def on_error(self, ev):
        msg = ev.msg
        self.state.event("openflow_error", f"Error OpenFlow type={msg.type} code={msg.code}",
                         level="warning", dpid=dpid_str(msg.datapath.id))

    # ============================================================ estadísticas
    def _monitor_loop(self):
        while True:
            for dp in list(self.datapaths.values()):
                parser, ofp = dp.ofproto_parser, dp.ofproto
                dp.send_msg(parser.OFPFlowStatsRequest(dp, table_id=ofp.OFPTT_ALL))
                dp.send_msg(parser.OFPPortStatsRequest(dp, 0, ofp.OFPP_ANY))
            hub.sleep(self.cfg.stats_interval)
            self.state.persist()

    @staticmethod
    def _actions_str(stat, ofp) -> list[str]:
        out = []
        for inst in stat.instructions:
            for a in getattr(inst, "actions", []):
                port = getattr(a, "port", None)
                if port == ofp.OFPP_CONTROLLER:
                    out.append("CONTROLLER")
                elif port == ofp.OFPP_FLOOD:
                    out.append("FLOOD")
                elif port is not None:
                    out.append(f"output:{port}")
                else:
                    out.append(a.__class__.__name__)
        return out or ["drop"]

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def on_flow_stats(self, ev):
        msg = ev.msg
        dp = msg.datapath
        ofp = dp.ofproto
        buf = self._flow_buf.setdefault(dp.id, [])
        for s in msg.body:
            buf.append({"table_id": s.table_id, "priority": s.priority,
                        "cookie": f"0x{s.cookie:x}", "match": dict(s.match.items()),
                        "actions": self._actions_str(s, ofp),
                        "packets": s.packet_count, "bytes": s.byte_count,
                        "duration_s": s.duration_sec, "idle_timeout": s.idle_timeout})
        if not msg.flags & ofp.OFPMPF_REPLY_MORE:
            self.state.flows[dpid_str(dp.id)] = sorted(buf, key=lambda f: -f["priority"])
            self._flow_buf[dp.id] = []
            self._reconcile(dp, buf)

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def on_port_stats(self, ev):
        msg = ev.msg
        dp = msg.datapath
        ofp = dp.ofproto
        buf = self._port_buf.setdefault(dp.id, [])
        for s in msg.body:
            name = "LOCAL" if s.port_no == ofp.OFPP_LOCAL else self._port_name(s.port_no)
            buf.append({"port": s.port_no, "name": name,
                        "rx_packets": s.rx_packets, "tx_packets": s.tx_packets,
                        "rx_bytes": s.rx_bytes, "tx_bytes": s.tx_bytes,
                        "rx_dropped": s.rx_dropped, "tx_dropped": s.tx_dropped,
                        "rx_errors": s.rx_errors, "tx_errors": s.tx_errors})
        if not msg.flags & ofp.OFPMPF_REPLY_MORE:
            self.state.ports[dpid_str(dp.id)] = sorted(buf, key=lambda p: p["port"])
            self._port_buf[dp.id] = []

    # ============================================================== cuarentena
    def _q_matches(self, parser, q):
        return [parser.OFPMatch(in_port=q.port), parser.OFPMatch(eth_dst=q.mac)]

    def _q_install(self, dp, q):
        """Flujos DROP de alta prioridad con hard_timeout = tiempo restante (expiran en el switch)."""
        ofp, parser = dp.ofproto, dp.ofproto_parser
        hard = max(1, math.ceil(q.remaining_s()))
        # 1º los DROP de prioridad 200 (sin ventana en la que el equipo siga reenviando)…
        for match in self._q_matches(parser, q):
            dp.send_msg(parser.OFPFlowMod(datapath=dp, cookie=self.q_cookie, priority=self.q_priority,
                                          match=match, instructions=[], hard_timeout=hard,
                                          flags=ofp.OFPFF_SEND_FLOW_REM))
        # …2º se retiran los flujos de reenvío aprendidos del equipo, que ya no son válidos
        self._purge_host_flows(dp, q.mac)

    def _purge_host_flows(self, dp, mac):
        """Borra los flujos de CENTINELA (cookie de reenvío) en los que participa una MAC."""
        parser = dp.ofproto_parser
        self._delete_flows(dp, parser.OFPMatch(eth_src=mac))
        self._delete_flows(dp, parser.OFPMatch(eth_dst=mac))

    def _q_remove(self, dp, q):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        for match in self._q_matches(parser, q):
            dp.send_msg(parser.OFPFlowMod(datapath=dp, cookie=self.q_cookie, cookie_mask=COOKIE_MASK,
                                          table_id=ofp.OFPTT_ALL, command=ofp.OFPFC_DELETE,
                                          out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY, match=match))

    def _barrier(self, dp, timeout: float = 2.0) -> bool:
        req = dp.ofproto_parser.OFPBarrierRequest(dp)
        xid = dp.set_xid(req)
        ev = hub.Event()
        self._barriers[xid] = ev
        dp.send_msg(req)
        ok = ev.wait(timeout)
        self._barriers.pop(xid, None)
        return ok

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def on_barrier_reply(self, ev):
        e = self._barriers.get(ev.msg.xid)
        if e is not None:
            e.set()

    def _learned_port(self, mac: str):
        for table in self.state.mac_table.values():
            if mac in table:
                return table[mac]["port"]
        return None

    def _quarantine_loop(self):
        """Marca como finalizadas las cuarentenas vencidas (el switch ya retiró sus flujos)."""
        while True:
            hub.sleep(1)
            for q in self.quarantines.expire_due():
                self._q_changed = time.monotonic()
                for dp in list(self.datapaths.values()):
                    self._q_remove(dp, q)      # idempotente: normalmente ya no existen
                    self._purge_host_flows(dp, q.mac)   # nada de la cuarentena sobrevive
                self.state.event("quarantine_end",
                                 f"Cuarentena {q.id} de {q.target} finalizada automáticamente tras "
                                 f"{q.duration_s}s; conectividad restaurada", target=q.target,
                                 quarantine_id=q.id, end_reason="expirada")

    def _reconcile(self, dp, flows):
        """Compara las cuarentenas activas con los flujos reales del switch y corrige diferencias."""
        # Las estadísticas pueden ser anteriores a un cambio reciente: no se reconcilia hasta que
        # pasen dos intervalos completos sin cambios (evita correcciones espurias).
        if time.monotonic() - self._q_changed < 2 * self.cfg.stats_interval + 1:
            return
        cookie = f"0x{self.q_cookie:x}"
        present = [f for f in flows if f["cookie"] == cookie]
        for q in list(self.quarantines.active.values()):
            mine = [f for f in present if f["match"].get("in_port") == q.port
                    or f["match"].get("eth_dst") == q.mac]
            if len(mine) < 2 and q.remaining_s() > 1.5:
                self._q_install(dp, q)
                self.quarantines.counters["reconciliaciones"] += 1
                self.state.event("quarantine_reconciled",
                                 f"Flujos de cuarentena de {q.target} ausentes en el switch: reinstalados",
                                 level="warning", target=q.target, quarantine_id=q.id)
        active_ports = {q.port for q in self.quarantines.active.values()}
        active_macs = self.quarantines.active_macs()
        orphans = [f for f in present if f["match"].get("in_port") not in active_ports
                   and f["match"].get("eth_dst") not in active_macs]
        if orphans:
            ofp, parser = dp.ofproto, dp.ofproto_parser
            dp.send_msg(parser.OFPFlowMod(datapath=dp, cookie=self.q_cookie, cookie_mask=COOKIE_MASK,
                                          table_id=ofp.OFPTT_ALL, command=ofp.OFPFC_DELETE,
                                          out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY,
                                          match=parser.OFPMatch()))
            for q in self.quarantines.active.values():   # reafirma las legítimas
                self._q_install(dp, q)
            self.quarantines.counters["reconciliaciones"] += 1
            self.state.event("quarantine_reconciled",
                             f"{len(orphans)} flujos de cuarentena huérfanos eliminados", level="warning")

    # ---- operaciones expuestas a la API local (con token)
    def quarantine_snapshot(self):
        return self.quarantines.snapshot()

    def quarantine_start(self, body: dict):
        t0 = time.perf_counter()
        received = iso(utcnow())
        if not self.datapaths:
            return 503, {"error": "switch no conectado"}
        target = str(body.get("target", ""))[:64]
        try:
            q = self.quarantines.start(
                target, body.get("duration_s"), self._learned_port,
                reason=str(body.get("reason", ""))[:200], alert_id=body.get("alert_id"),
                requested_by=str(body.get("requested_by", "api"))[:64],
                observed_ip=body.get("observed_ip"), observed_mac=body.get("observed_mac"))
        except QuarantineError as exc:
            self.state.event("quarantine_rejected", f"Cuarentena de '{target}' rechazada: {exc.message}",
                             level="warning", target=target, code=exc.code)
            return exc.status, {"error": exc.message, "code": exc.code}
        except (TypeError, ValueError):
            return 400, {"error": "parámetros inválidos"}
        confirmed = True
        self._q_changed = time.monotonic()
        for dp in list(self.datapaths.values()):
            self._q_install(dp, q)
            confirmed = self._barrier(dp) and confirmed
        q.apply_ms = round((time.perf_counter() - t0) * 1000, 2)
        q.extra["barrier_confirmed"] = confirmed
        q.extra["received_utc"] = received
        q.extra["applied_utc"] = iso(utcnow())
        self.quarantines.persist()
        self.state.event("quarantine_start",
                         f"Cuarentena {q.id}: {q.target} ({q.ip}, {q.mac}, puerto {self._port_name(q.port)}) "
                         f"aislado {q.duration_s}s — {q.reason} (aplicada en {q.apply_ms} ms)",
                         level="warning", target=q.target, quarantine_id=q.id,
                         duration_s=q.duration_s, alert_id=q.alert_id, apply_ms=q.apply_ms)
        return 201, {"quarantine": {**q.__dict__, "remaining_s": round(q.remaining_s(), 1)}}

    def quarantine_release(self, body: dict):
        target = str(body.get("target", ""))[:64]
        try:
            q = self.quarantines.release(target, reason="manual")
        except QuarantineError as exc:
            return exc.status, {"error": exc.message, "code": exc.code}
        self._q_changed = time.monotonic()
        for dp in list(self.datapaths.values()):
            self._q_remove(dp, q)
            self._purge_host_flows(dp, q.mac)
            self._barrier(dp)
        self.state.event("quarantine_end",
                         f"Cuarentena {q.id} de {q.target} finalizada MANUALMENTE "
                         f"({str(body.get('requested_by', 'api'))[:64]}); conectividad restaurada",
                         target=q.target, quarantine_id=q.id, end_reason="manual")
        return 200, {"released": q.__dict__}

    # ================================================================= API
    def _serve_rest(self):
        self.state.event("rest_start",
                         f"API de estado en http://{self.cfg.rest_host}:{self.cfg.rest_port}")
        # eventlet.wsgi sin registro por petición (la API se consulta varias veces por segundo)
        import eventlet.wsgi
        sock = hub.listen((self.cfg.rest_host, self.cfg.rest_port))
        eventlet.wsgi.server(sock, make_wsgi_app(self.state, ops=self, token=self.api_token),
                             log_output=False)
