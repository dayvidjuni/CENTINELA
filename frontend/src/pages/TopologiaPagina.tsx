import { useState } from 'react'
import { X } from 'lucide-react'
import { api } from '../api'
import { bytes, duracion, ESTADO_DISP, num, tasaBytes, tasaPaq } from '../format'
import { restante, useDatos, useVivo } from '../live'
import { Cargando, ErrorCaja, Insignia, Panel } from '../components/ui'
import { type Seleccion } from '../topology/Topologia'
import { SelectorVista, useVistaTopologia, VistaTopologia } from '../topology/VistaTopologia'

export function TopologiaPagina() {
  const topo = useDatos(() => api('/topologia'), [], 3000)
  const disp = useDatos(() => api('/dispositivos'), [], 5000)
  const [sel, setSel] = useState<Seleccion | null>(null)
  const [vista, setVista] = useVistaTopologia()
  if (topo.error && !topo.datos) return <ErrorCaja mensaje={topo.error} />
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) clamp(280px, 22vw, 340px)', gap: 14, height: 'calc(100vh - 110px)', minHeight: 540 }}>
      <Panel titulo="Red SDN del laboratorio" cuerpo={false} style={{ display: 'flex', flexDirection: 'column' }}
        acciones={<><span className="tenue" style={{ fontSize: 12.5 }}>3 máquinas virtuales · servicios agrupados en cada una</span><SelectorVista vista={vista} onCambio={setVista} /></>}>
        <div style={{ flex: 1, position: 'relative' }}>{topo.datos ? <VistaTopologia vista={vista} datos={topo.datos} onSeleccion={setSel} /> : <Cargando />}</div>
      </Panel>
      <div className="pila" style={{ overflowY: 'auto' }}>
        {sel ? <TopoDetalle sel={sel} dispositivos={disp.datos?.dispositivos} onCerrar={() => setSel(null)} />
          : <Panel titulo="Detalles"><p className="tenue" style={{ margin: 0 }}>Selecciona una máquina, un servicio o un enlace para ver su información y sus estadísticas reales.</p></Panel>}
        <Panel titulo="Cómo leer la topología">
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, display: 'grid', gap: 6 }}>
            <li><strong>Experimental</strong> (naranja): tráfico entre equipos a través de <span className="mono">br-exp</span>. El trazo se mueve solo si los contadores OpenFlow del puerto aumentan.</li>
            <li><strong>Control</strong> (punteado): OpenFlow 1.3 y API local de cuarentena.</li>
            <li><strong>Monitorización</strong> (ámbar): espejo hacia Suricata y entrega de alertas.</li>
            <li><strong>Administración</strong> (gris): red de gestión; sigue disponible durante una cuarentena.</li>
          </ul>
          <div className="topo-leyenda-lista">
            <span><span className="punto ok" /> Borde verde: disponible</span>
            <span><span className="punto peligro" /> Borde rojo y candado: en cuarentena (con cuenta regresiva)</span>
            <span><span className="punto neutro" /> Borde gris discontinuo: sin conexión</span>
            <span className="tenue">Rueda del ratón: zoom · arrastrar: desplazar · clic: detalles</span>
          </div>
        </Panel>
      </div>
    </div>
  )
}

export function TopoDetalle({ sel, dispositivos, onCerrar }: { sel: Seleccion; dispositivos?: any[]; onCerrar: () => void }) {
  const vivo = useVivo()
  const d = sel.datos
  const cerrar = <button className="btn fantasma icono-btn peq" onClick={onCerrar} aria-label="Cerrar detalles"><X size={15} /></button>
  if (sel.tipo === 'enlace') {
    const s = d.stats ?? {}
    return (
      <Panel titulo={d.titulo} acciones={cerrar}>
        <dl className="definiciones">
          <dt>Capa</dt><dd>{d.capa}</dd>
          {d.puerto && <><dt>Puerto OVS</dt><dd className="mono">{d.puerto}</dd></>}
          {d.capa === 'experimental' && <>
            <dt>Recepción</dt><dd className="num">{tasaPaq(s.rx_pps)} · {tasaBytes(s.rx_Bps)}</dd>
            <dt>Envío</dt><dd className="num">{tasaPaq(s.tx_pps)} · {tasaBytes(s.tx_Bps)}</dd>
            <dt>Total recibido</dt><dd className="num">{num(s.rx_packets)} paq · {bytes(s.rx_bytes)}</dd>
            <dt>Total enviado</dt><dd className="num">{num(s.tx_packets)} paq · {bytes(s.tx_bytes)}</dd>
            <dt>Descartes</dt><dd className="num">{num(s.rx_dropped)} / {num(s.tx_dropped)}</dd></>}
          {d.capa === 'monitorizacion' && d.Bps !== undefined && <><dt>Copiado al sensor</dt><dd className="num">{tasaPaq(d.pps)} · {tasaBytes(d.Bps)}</dd></>}
          {d.activo !== undefined && <><dt>Estado</dt><dd>{d.activo ? <Insignia tipo="ok">activo</Insignia> : <Insignia tipo="neutro">inactivo</Insignia>}</dd></>}
          {d.bloqueado && <><dt>Política</dt><dd><Insignia tipo="peligro" icono="cuarentena">bloqueado por cuarentena</Insignia></dd></>}
        </dl>
      </Panel>)
  }
  if (d.tipo === 'vm') {
    const m = dispositivos?.find(x => x.nombre === d.id)
    const q = vivo.cuarentenas.find(x => x.target === d.id)
    const [txt, cls] = ESTADO_DISP[q ? 'cuarentena' : d.estado] ?? ['—', 'neutro']
    return (
      <Panel titulo={d.titulo} acciones={cerrar}>
        <p className="tenue" style={{ marginTop: 0 }}>{d.funcion}</p>
        <dl className="definiciones">
          <dt>Estado</dt><dd><Insignia tipo={cls} icono={q ? 'cuarentena' : undefined}>{txt}{q && ` · ${Math.ceil(restante(q, vivo))} s`}</Insignia></dd>
          <dt>IP experimental</dt><dd className="mono">{d.ip_exp}</dd>
          <dt>IP administración</dt><dd className="mono">{d.ip_mgmt}</dd>
          <dt>MAC</dt><dd className="mono">{d.mac}</dd>
          {m && <><dt>CPU / RAM</dt><dd className="num">{num(m.cpu_pct, 1)} % · {num(m.memoria?.pct, 1)} %</dd>
            <dt>Tráfico exp.</dt><dd className="num">↓ {tasaBytes(m.rx_Bps)} · ↑ {tasaBytes(m.tx_Bps)}</dd>
            <dt>Activo desde</dt><dd>{duracion(m.uptime_s)}</dd></>}
          {q && <><dt>Administración</dt><dd><Insignia tipo="ok">disponible (red de gestión)</Insignia></dd></>}
        </dl>
      </Panel>)
  }
  return (
    <Panel titulo={d.titulo} acciones={cerrar}>
      <dl className="definiciones">
        {d.tipo === 'servicio' && <><dt>Unidad systemd</dt><dd className="mono">{d.unidad}</dd><dt>Se ejecuta en</dt><dd>{d.padre}</dd>
          <dt>Estado</dt><dd>{d.estado === 'active' ? <Insignia tipo="ok">activo</Insignia> : <Insignia tipo="peligro">{d.estado}</Insignia>}</dd></>}
        {d.tipo === 'anfitrion' && <><dt>Función</dt><dd>{d.funcion}</dd><dt>IP gestión</dt><dd className="mono">{d.ip_mgmt}</dd></>}
      </dl>
    </Panel>)
}
