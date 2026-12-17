import { useState } from 'react'
import { ArrowDownRight, ArrowUpRight, CheckCircle2, Clock, Lock, Monitor, PlayCircle, ShieldAlert, Timer } from 'lucide-react'
import { api, type Sesion } from '../api'
import { fechaHora, hace, hora, ms, num, SEV_CLASE, SEV_TXT } from '../format'
import { useDatos, useTic, useVivo } from '../live'
import { Barras, SerieTemporal } from '../components/Graficas'
import { Cargando, ErrorCaja, Insignia, Panel, Vacio } from '../components/ui'
import { type Seleccion } from '../topology/Topologia'
import { SelectorVista, useVistaTopologia, VistaTopologia } from '../topology/VistaTopologia'
import { TopoDetalle } from './TopologiaPagina'

function Variacion({ v, invertir = false, unidad = '' }: { v: number | null | undefined; invertir?: boolean; unidad?: string }) {
  if (v === null || v === undefined) return <span title="Se mostrará cuando haya historial suficiente para comparar">sin variación (historial insuficiente)</span>
  if (v === 0) return <span>sin cambios</span>
  const sube = v > 0, malo = invertir ? !sube : sube
  return <span style={{ color: malo ? 'var(--peligro)' : 'var(--ok)', display: 'inline-flex', alignItems: 'center', gap: 2 }}>
    {sube ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}{sube ? '+' : ''}{num(v, unidad ? 1 : 0)}{unidad} vs. periodo anterior</span>
}

export function Resumen({ sesion }: { sesion: Sesion }) {
  const vivo = useVivo()
  useTic(1000)
  const est = useDatos(() => api('/estado'), [], 5000)
  const topo = useDatos(() => api('/topologia'), [], 3000)
  const traf = useDatos(() => api('/trafico?rango=15m'), [], 10000)
  const recientes = useDatos(() => api('/alertas?por_pagina=7'), [], 6000)
  const disp = useDatos(() => api('/dispositivos'), [], 5000)
  const met = useDatos(() => api('/metricas?rango=24h'), [], 30000)
  const [sel, setSel] = useState<Seleccion | null>(null)
  const [vista, setVista] = useVistaTopologia()
  if (est.error && !est.datos) return <ErrorCaja mensaje={est.error} />
  if (!est.datos) return <Cargando />
  const e = est.datos, k = e.indicadores
  const nivel = e.nivel as string

  return (<>
    <div className="resumen-cab">
      <div className={`estado-general ${nivel}`}>
        {nivel === 'ok' ? <CheckCircle2 size={18} /> : nivel === 'cuarentena' ? <Lock size={18} /> : <ShieldAlert size={18} />}
        {e.resumen}
      </div>
      <span className="tenue" style={{ fontSize: 13 }} title="Momento de la última lectura de la infraestructura">
        <Clock size={13} style={{ verticalAlign: -2 }} /> Datos actualizados {hace(e.datos_desde ? e.datos_desde * 1000 : null, Date.now() + vivo.desfaseMs)}</span>
      <a className="btn" href="#/demo" style={{ marginLeft: 'auto' }}><PlayCircle size={16} />Demostración</a>
      <a className="btn primario" href="#/exposicion"><PlayCircle size={16} />Modo exposición</a>
    </div>

    <div className="kpis">
      <Panel className={`kpi ${k.dispositivos.valor === k.dispositivos.total ? 'ok' : 'aviso'}`} cuerpo={false}>
        <div className="titulo"><Monitor size={15} />Dispositivos disponibles</div>
        <div className="valor num">{k.dispositivos.valor}<small>/ {k.dispositivos.total} {k.dispositivos.unidad}</small></div>
        <div className="pie">{k.dispositivos.detalle.map((d: any) => (
          <Insignia key={d.nombre} tipo={d.estado === 'disponible' ? 'ok' : d.estado === 'cuarentena' ? 'peligro' : 'neutro'}
            icono={d.estado === 'cuarentena' ? 'cuarentena' : undefined}>{d.titulo.replace('Lab-', '')}</Insignia>))}</div>
      </Panel>
      <Panel className={`kpi ${k.alertas.por_severidad?.alta ? 'peligro' : k.alertas.valor ? 'aviso' : 'ok'}`} cuerpo={false}>
        <div className="titulo"><ShieldAlert size={15} />Alertas recientes</div>
        <div className="valor num">{k.alertas.valor}<small>{k.alertas.unidad} · {k.alertas.contexto}</small></div>
        <div className="pie">{['alta', 'media', 'baja'].map(s => <span key={s}><span className={`punto ${SEV_CLASE[s]}`} /> {SEV_TXT[s]} {k.alertas.por_severidad?.[s] ?? 0}</span>)}
          <Variacion v={k.alertas.variacion} /></div>
      </Panel>
      <Panel className={`kpi ${k.cuarentenas.valor ? 'peligro' : 'ok'}`} cuerpo={false}>
        <div className="titulo"><Lock size={15} />Cuarentenas activas</div>
        <div className="valor num">{vivo.cuarentenas.length}<small>{k.cuarentenas.unidad} · {k.cuarentenas.contexto}</small></div>
        <div className="pie">{vivo.cuarentenas[0]
          ? <Insignia tipo="peligro" icono="cuarentena">{vivo.cuarentenas[0].target} · {Math.ceil(Math.max(0, (new Date(vivo.cuarentenas[0].expires_utc).getTime() - Date.now() - vivo.desfaseMs) / 1000))} s</Insignia>
          : <span>{num(k.cuarentenas.total_aplicadas)} aplicadas desde el inicio del controlador</span>}</div>
      </Panel>
      <Panel className="kpi" cuerpo={false}>
        <div className="titulo"><Timer size={15} />Tiempo medio de respuesta</div>
        <div className="valor num">{k.respuesta.valor === null ? '—' : num(k.respuesta.valor, 0)}<small>{k.respuesta.unidad}</small></div>
        <div className="pie"><span title="Desde que Suricata detecta el paquete hasta que el switch confirma la política">{k.respuesta.contexto} · n = {k.respuesta.n}</span>
          <Variacion v={k.respuesta.variacion} invertir unidad=" ms" /></div>
      </Panel>
    </div>

    <div className="rejilla-resumen">
      <Panel titulo="Topología en tiempo real" cuerpo={false} acciones={<><SelectorVista vista={vista} onCambio={setVista} /><a className="btn peq" href="#/topologia">Vista completa</a></>} style={{ display: 'flex', flexDirection: 'column' }}>
        <div style={{ height: 'clamp(340px, calc(100vh - 400px), 600px)', position: 'relative' }}>
          {topo.datos ? <VistaTopologia vista={vista} datos={topo.datos} onSeleccion={setSel} compacto /> : <Cargando texto="Construyendo la topología…" />}
          {sel && <div className="topo-detalle"><TopoDetalle sel={sel} dispositivos={disp.datos?.dispositivos} onCerrar={() => setSel(null)} /></div>}
        </div>
      </Panel>
      <Panel titulo="Eventos recientes" cuerpo={false} acciones={<a className="btn peq fantasma" href="#/alertas">Ver todas</a>}>
        <EventosRecientes alertas={recientes.datos?.items} />
      </Panel>
    </div>

    <div className="rejilla-inferior">
      <Panel titulo="Tráfico experimental · últimos 15 min" acciones={<span className="tenue" style={{ fontSize: 12 }}>paquetes/s por puerto OpenFlow</span>}>
        {traf.datos ? <SerieTemporal unidad="paq/s" alto={210} area series={[
          { clave: 'c', nombre: 'Lab-Cliente (puerto 2)', datos: suma(traf.datos.series['p2.rx_pps'], traf.datos.series['p2.tx_pps']), color: '#D96028' },
          { clave: 'v', nombre: 'Lab-Victima (puerto 1)', datos: suma(traf.datos.series['p1.rx_pps'], traf.datos.series['p1.tx_pps']), color: '#27815B' }]} /> : <Cargando />}
      </Panel>
      <Panel titulo="Estado de servicios" cuerpo={false}><Servicios dispositivos={disp.datos?.dispositivos} /></Panel>
      <Panel titulo="Distribución de alertas · 24 h">
        {met.datos ? <Barras alto={210} datos={['alta', 'media', 'baja'].map(s => ({ nombre: SEV_TXT[s], n: met.datos.alertas_por_severidad[s] ?? 0 }))}
          claves={[{ clave: 'n', nombre: 'Alertas', color: '#D96028' }]} /> : <Cargando />}
      </Panel>
    </div>
    {sesion.rol !== 'admin' && <p className="tenue" style={{ fontSize: 12.5 }}>Sesión de solo lectura: las acciones administrativas están deshabilitadas.</p>}
  </>)
}

export function suma(a: [number, number][] = [], b: [number, number][] = []): [number, number][] {
  const m = new Map<number, number>()
  for (const [t, v] of [...a, ...b]) m.set(t, (m.get(t) ?? 0) + v)
  return [...m.entries()].sort((x, y) => x[0] - y[0])
}

function EventosRecientes({ alertas }: { alertas?: any[] }) {
  const vivo = useVivo()
  const ev: { t: string; tipo: string; texto: React.ReactNode; enlace?: string }[] = []
  for (const q of vivo.cuarentenas) ev.push({ t: q.started_utc, tipo: 'peligro', texto: <><strong>Cuarentena activa</strong> sobre {q.target} ({q.duration_s} s)</>, enlace: '#/cuarentenas' })
  for (const q of vivo.historial.slice(0, 4)) {
    ev.push({ t: q.started_utc, tipo: 'peligro', texto: <>Cuarentena de {q.target} aplicada ({q.duration_s} s)</> })
    if (q.ended_utc) ev.push({ t: q.ended_utc, tipo: 'ok', texto: <>Conectividad restaurada · {q.end_reason === 'manual' ? 'restauración manual' : 'expiración automática'}</> })
  }
  for (const a of alertas ?? []) ev.push({ t: a.fecha_evento_utc, tipo: SEV_CLASE[a.severidad],
    texto: <><strong>{a.descripcion}</strong><br /><span className="mono">{a.ip_origen}</span> → <span className="mono">{a.ip_destino}</span> · {a.estado}</>, enlace: `#/alertas?id=${a.id}` })
  ev.sort((a, b) => b.t.localeCompare(a.t))
  if (!ev.length) return <Vacio titulo="Sin eventos recientes">Las alertas y cuarentenas aparecerán aquí en cuanto ocurran.</Vacio>
  return (
    <ul className="eventos" style={{ maxHeight: 'clamp(340px, calc(100vh - 400px), 600px)' }}>
      {ev.slice(0, 12).map((e, i) => (
        <li key={i}><span className={`ev-ico ${e.tipo}`}>{e.tipo === 'ok' ? <CheckCircle2 size={13} /> : e.tipo === 'peligro' ? <Lock size={13} /> : <ShieldAlert size={13} />}</span>
          <div className="ev-txt">{e.enlace ? <a href={e.enlace} style={{ color: 'inherit', textDecoration: 'none' }}>{e.texto}</a> : e.texto}
            <div className="ev-hora">{fechaHora(e.t)} · {hace(e.t)}</div></div></li>))}
    </ul>
  )
}

function Servicios({ dispositivos }: { dispositivos?: any[] }) {
  if (!dispositivos) return <Cargando />
  return (
    <table className="tabla"><tbody>
      {dispositivos.flatMap(d => Object.entries(d.servicios as Record<string, string>).map(([s, st]) => (
        <tr key={d.nombre + s}><td className="mono" style={{ fontSize: 12.5 }}>{s}</td><td className="tenue" style={{ fontSize: 12.5 }}>{d.titulo}</td>
          <td style={{ textAlign: 'right' }}>{st === 'active' ? <Insignia tipo="ok">activo</Insignia> : <Insignia tipo="peligro">{st}</Insignia>}</td></tr>)))}
      {dispositivos.filter(d => !d.alcanzable).map(d => <tr key={d.nombre}><td colSpan={3}><Insignia tipo="neutro" icono="sin">{d.titulo}: sin conexión con el agente</Insignia></td></tr>)}
    </tbody></table>
  )
}
export { hora }
