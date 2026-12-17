import { useState } from 'react'
import { Monitor, Server } from 'lucide-react'
import { api } from '../api'
import { bytes, duracion, ESTADO_DISP, fechaHora, num, tasaBytes } from '../format'
import { restante, useDatos, useTic, useVivo } from '../live'
import { Cajon, Cargando, ErrorCaja, Insignia, Panel } from '../components/ui'
import { SerieTemporal } from '../components/Graficas'

export function EstadoDisp({ d }: { d: any }) {
  const vivo = useVivo()
  const q = vivo.cuarentenas.find(x => x.target === d.nombre)
  const est = q ? 'cuarentena' : d.estado
  const [t, c] = ESTADO_DISP[est] ?? ['—', 'neutro']
  return <Insignia tipo={c} icono={est === 'cuarentena' ? 'cuarentena' : est === 'sin_conexion' ? 'sin' : undefined}
    title={est === 'cuarentena' ? 'Máquina encendida y administrable; solo su tráfico experimental está bloqueado' : undefined}>
    {t}{q ? ` · ${Math.ceil(restante(q, vivo))} s` : ''}</Insignia>
}

// Una tasa necesita dos lecturas (5 s): mientras tanto se indica, en lugar de un vacío ambiguo
const tasa = (v: number | null | undefined, alcanzable: boolean) =>
  v === null || v === undefined ? <span className="tenue" title="Se necesitan dos lecturas de los contadores (5 s)">{alcanzable ? 'calculando…' : '—'}</span> : tasaBytes(v)

export function Dispositivos() {
  useTic(1000)
  const { datos, error } = useDatos(() => api('/dispositivos'), [], 4000)
  const [sel, setSel] = useState<string | null>(null)
  if (error && !datos) return <ErrorCaja mensaje={error} />
  if (!datos) return <Cargando />
  const lista = datos.dispositivos
  const d = lista.find((x: any) => x.nombre === sel)
  return (<>
    <Panel titulo="Máquinas virtuales del laboratorio" cuerpo={false} acciones={<span className="tenue" style={{ fontSize: 12.5 }}>Datos reales: agentes en la red de gestión y métricas locales de Lab-Centinela</span>}>
      <div className="tabla-env">
        <table className="tabla">
          <thead><tr><th>Equipo</th><th>Estado</th><th>IP administración</th><th>IP experimental</th><th>MAC</th>
            <th>CPU</th><th>RAM</th><th>Recibido (exp.)</th><th>Enviado (exp.)</th><th>Activo</th><th>Servicios</th></tr></thead>
          <tbody>
            {lista.map((x: any) => (
              <tr key={x.nombre} className={`clic ${sel === x.nombre ? 'sel' : ''}`} onClick={() => setSel(x.nombre)} tabIndex={0}
                onKeyDown={e => e.key === 'Enter' && setSel(x.nombre)} aria-label={`Ver detalles de ${x.titulo}`}>
                <td><div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                  {x.nombre === 'lab-cliente' ? <Monitor size={18} /> : <Server size={18} />}
                  <div><strong>{x.titulo}</strong><div className="tenue" style={{ fontSize: 12 }}>{x.funcion}</div></div></div></td>
                <td><EstadoDisp d={x} /></td>
                <td className="mono">{x.ip_mgmt}</td><td className="mono">{x.ip_exp}</td><td className="mono">{x.mac}</td>
                <td className="num nw">{num(x.cpu_pct, 1)} %</td>
                <td className="num">{num(x.memoria?.pct, 1)} %<div className="tenue" style={{ fontSize: 11.5 }}>{bytes(x.memoria?.usada_bytes)} / {bytes(x.memoria?.total_bytes)}</div></td>
                <td className="num nw">{tasa(x.rx_Bps, x.alcanzable)}<div className="tenue" style={{ fontSize: 11.5 }}>{bytes(x.rx_bytes)} total</div></td>
                <td className="num nw">{tasa(x.tx_Bps, x.alcanzable)}<div className="tenue" style={{ fontSize: 11.5 }}>{bytes(x.tx_bytes)} total</div></td>
                <td className="nw">{duracion(x.uptime_s)}</td>
                <td>{Object.values(x.servicios).filter(v => v === 'active').length}/{Object.keys(x.servicios).length} activos</td>
              </tr>))}
          </tbody>
        </table>
      </div>
    </Panel>
    <p className="tenue" style={{ fontSize: 12.5 }}>«En cuarentena» no significa apagada: la VM sigue encendida y administrable por la red de gestión; solo se bloquea su tráfico experimental.</p>
    {d && <DetalleDispositivo d={d} onCerrar={() => setSel(null)} />}
  </>)
}

function DetalleDispositivo({ d, onCerrar }: { d: any; onCerrar: () => void }) {
  const met = useDatos(() => api('/metricas?rango=15m'), [], 10000)
  const s = met.datos?.series.series ?? {}
  return (
    <Cajon titulo={<>{d.titulo} <EstadoDisp d={d} /></>} onCerrar={onCerrar}>
      <p className="tenue" style={{ marginTop: 0 }}>{d.funcion}</p>
      <dl className="definiciones">
        <dt>Puerto OVS</dt><dd className="mono">{d.puerto_ovs} ({d.interfaz_exp})</dd>
        <dt>IP administración</dt><dd className="mono">{d.ip_mgmt}</dd><dt>IP experimental</dt><dd className="mono">{d.ip_exp}</dd>
        <dt>MAC</dt><dd className="mono">{d.mac}</dd>
        <dt>CPU</dt><dd className="num">{num(d.cpu_pct, 1)} % · {d.nucleos} vCPU · carga {d.carga?.map((x: number) => num(x, 2)).join(' / ')}</dd>
        <dt>Memoria</dt><dd className="num">{bytes(d.memoria?.usada_bytes)} de {bytes(d.memoria?.total_bytes)} ({num(d.memoria?.pct, 1)} %)</dd>
        <dt>Disco</dt><dd className="num">{bytes(d.disco?.usado_bytes)} de {bytes(d.disco?.total_bytes)}</dd>
        <dt>Activo desde</dt><dd>{duracion(d.uptime_s)}</dd>
        <dt>Última lectura</dt><dd>{fechaHora(d.ultima_lectura_utc)}</dd>
      </dl>
      <h3 style={{ fontSize: 14, margin: '18px 0 8px' }}>Interfaces</h3>
      <table className="tabla"><thead><tr><th>Interfaz</th><th>Estado</th><th>Recibido</th><th>Enviado</th></tr></thead><tbody>
        {Object.entries(d.interfaces ?? {}).map(([n, i]: [string, any]) => i && (
          <tr key={n}><td className="mono">{n}</td><td>{i.estado}</td><td className="num">{bytes(i.rx_bytes)} · {num(i.rx_packets)} paq</td><td className="num">{bytes(i.tx_bytes)} · {num(i.tx_packets)} paq</td></tr>))}
      </tbody></table>
      <h3 style={{ fontSize: 14, margin: '18px 0 8px' }}>Servicios</h3>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>{Object.entries(d.servicios).map(([n, st]: [string, any]) =>
        <Insignia key={n} tipo={st === 'active' ? 'ok' : 'peligro'}><span className="mono">{n}</span> · {st === 'active' ? 'activo' : st}</Insignia>)}</div>
      <h3 style={{ fontSize: 14, margin: '18px 0 8px' }}>CPU y RAM · últimos 15 min</h3>
      <SerieTemporal unidad="%" alto={180} series={[
        { clave: 'cpu', nombre: 'CPU', datos: s[`h.${d.nombre}.cpu`] ?? [], color: '#D96028' },
        { clave: 'mem', nombre: 'RAM', datos: s[`h.${d.nombre}.mem`] ?? [], color: '#27815B' }]} />
    </Cajon>
  )
}
