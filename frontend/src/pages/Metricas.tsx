import { useState } from 'react'
import { api } from '../api'
import { bytes, hora, ms, num, SEV_TXT, tasaBytes } from '../format'
import { useDatos } from '../live'
import { Barras, SerieTemporal } from '../components/Graficas'
import { Cargando, ErrorCaja, Insignia, Panel, Vacio } from '../components/ui'
import { suma } from './Resumen'

const RANGOS: [string, string][] = [['5m', '5 min'], ['15m', '15 min'], ['1h', '1 hora'], ['24h', '24 horas']]
const EQUIPOS: [string, string, string][] = [['lab-centinela', 'Lab-Centinela', '#3E6E8E'], ['lab-victima', 'Lab-Victima', '#27815B'], ['lab-cliente', 'Lab-Cliente', '#D96028']]

export function Metricas() {
  const [rango, setRango] = useState('15m')
  const { datos, error } = useDatos(() => api(`/metricas?rango=${rango}`), [rango], 10000)
  if (error && !datos) return <ErrorCaja mensaje={error} />
  const s = datos?.series.series ?? {}
  const ser = (k: string) => s[k] ?? []
  const periodo = datos?.alertas_por_periodo
  const porPeriodo = (() => {
    const m = new Map<number, any>()
    for (const r of periodo?.datos ?? []) { const f = m.get(r.t) ?? { t: r.t, alta: 0, media: 0, baja: 0 }; f[r.severidad] = r.n; m.set(r.t, f) }
    return [...m.values()].sort((a, b) => a.t - b.t)
  })()
  const resp = (datos?.tiempos_respuesta_ms ?? []) as { t: string; v: number }[]
  const rec = (datos?.tiempos_recuperacion_ms ?? []) as { t: string; v: number; motivo_fin: string }[]
  const disp = (datos?.disponibilidad ?? []) as { serie: string; pct: number; n: number }[]
  const pct = (a: number[]) => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null

  return (<>
    <div className="resumen-cab">
      <div className="segmentado" role="group" aria-label="Intervalo">{RANGOS.map(([k, t]) =>
        <button key={k} className={rango === k ? 'activo' : ''} aria-pressed={rango === k} onClick={() => setRango(k)}>Últimos {t}</button>)}</div>
      <span className="tenue" style={{ fontSize: 13 }}>Muestras reales cada 5 s · retención 48 h · contadores reiniciados se descartan (sin tasas negativas)</span>
    </div>
    {!datos ? <Cargando /> : (<div className="pila">
      <div className="rejilla-2">
        <Panel titulo="Paquetes por segundo · puertos OpenFlow">
          <SerieTemporal unidad="paq/s" series={[
            { clave: 'c_rx', nombre: 'Cliente → switch', datos: ser('p2.rx_pps'), color: '#D96028' }, { clave: 'c_tx', nombre: 'Switch → Cliente', datos: ser('p2.tx_pps'), color: '#E9A27F' },
            { clave: 'v_rx', nombre: 'Víctima → switch', datos: ser('p1.rx_pps'), color: '#27815B' }, { clave: 'v_tx', nombre: 'Switch → Víctima', datos: ser('p1.tx_pps'), color: '#86BFA4' }]} />
        </Panel>
        <Panel titulo="Bytes por segundo · puertos OpenFlow">
          <SerieTemporal unidad="" formato={v => tasaBytes(v)} area series={[
            { clave: 'c', nombre: 'Lab-Cliente (puerto 2)', datos: suma(ser('p2.rx_Bps'), ser('p2.tx_Bps')), color: '#D96028' },
            { clave: 'v', nombre: 'Lab-Victima (puerto 1)', datos: suma(ser('p1.rx_Bps'), ser('p1.tx_Bps')), color: '#27815B' }]} />
        </Panel>
      </div>
      <div className="rejilla-2">
        <Panel titulo="Tráfico de entrada y salida por equipo (interfaz exp0)">
          <SerieTemporal unidad="" formato={v => tasaBytes(v)} series={EQUIPOS.filter(([id]) => id !== 'lab-centinela').flatMap(([id, t, c]) => [
            { clave: `${id}rx`, nombre: `${t} entrada`, datos: ser(`h.${id}.exp_rx_Bps`), color: c },
            { clave: `${id}tx`, nombre: `${t} salida`, datos: ser(`h.${id}.exp_tx_Bps`), color: c === '#D96028' ? '#E9A27F' : '#86BFA4' }])} />
        </Panel>
        <Panel titulo="Paquetes analizados por Suricata (mon0)">
          <SerieTemporal unidad="paq/s" area series={[{ clave: 's', nombre: 'Captura del sensor', datos: ser('suricata.pps'), color: '#D69A27' }]}
            vacio="Suricata publica estadísticas cada 30 s; se necesitan al menos dos para calcular la tasa." />
        </Panel>
      </div>
      <div className="rejilla-3">
        <Panel titulo="Alertas por periodo">
          <Barras apiladas ejeX="t" formatoX={(t: number) => hora(t).slice(0, 5)} datos={porPeriodo}
            claves={[{ clave: 'alta', nombre: 'Alta', color: '#C73E3E' }, { clave: 'media', nombre: 'Media', color: '#D69A27' }, { clave: 'baja', nombre: 'Baja', color: '#9EA39A' }]} />
        </Panel>
        <Panel titulo="Alertas por severidad">
          <Barras datos={['alta', 'media', 'baja'].map(k => ({ nombre: SEV_TXT[k], n: datos.alertas_por_severidad[k] ?? 0 }))} claves={[{ clave: 'n', nombre: 'Alertas', color: '#D96028' }]} />
        </Panel>
        <Panel titulo="Cuarentenas en el periodo">
          {datos.cuarentenas_periodo.total === 0 ? <Vacio titulo="Sin cuarentenas en el periodo" /> : (<>
            <div className="kpi" style={{ padding: 0 }}><div className="valor num">{datos.cuarentenas_periodo.total}<small>realizadas</small></div></div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 10 }}>{Object.entries(datos.cuarentenas_periodo.por_fin).map(([k, v]) =>
              <Insignia key={k} tipo={k === 'manual' ? 'aviso' : 'ok'}>{k}: {v as number}</Insignia>)}</div></>)}
        </Panel>
      </div>
      <div className="rejilla-2">
        <Panel titulo="Tiempo de respuesta (detección → política aplicada)" acciones={resp.length ? <span className="tenue" style={{ fontSize: 12.5 }}>media {ms(pct(resp.map(r => r.v)))} · n = {resp.length}</span> : undefined}>
          {resp.length === 0 ? <Vacio titulo="Sin cuarentenas en el periodo">El tiempo de respuesta se mide en cada cuarentena real.</Vacio>
            : <Barras ejeX="t" formatoX={(t: string) => hora(t)} datos={resp.map(r => ({ t: r.t, v: Math.round(r.v) }))} claves={[{ clave: 'v', nombre: 'ms', color: '#D96028' }]} />}
        </Panel>
        <Panel titulo="Tiempo de recuperación (fin de la política → portal accesible)" acciones={rec.length ? <span className="tenue" style={{ fontSize: 12.5 }}>media {ms(pct(rec.map(r => r.v)))} · n = {rec.length}</span> : undefined}>
          {rec.length === 0 ? <Vacio titulo="Sin recuperaciones medidas en el periodo">El monitor de la API sondea el portal desde Lab-Cliente al terminar cada cuarentena, independientemente del navegador.</Vacio>
            : <Barras ejeX="t" formatoX={(t: string) => hora(t)} datos={rec.map(r => ({ t: r.t, v: Math.round(r.v) }))} claves={[{ clave: 'v', nombre: 'ms', color: '#27815B' }]} />}
        </Panel>
      </div>
      <div className="rejilla-2">
        <Panel titulo="Uso de CPU por equipo">
          <SerieTemporal unidad="%" series={EQUIPOS.map(([id, t, c]) => ({ clave: id, nombre: t, datos: ser(`h.${id}.cpu`), color: c }))} />
        </Panel>
        <Panel titulo="Uso de RAM por equipo">
          <SerieTemporal unidad="%" series={EQUIPOS.map(([id, t, c]) => ({ clave: id, nombre: t, datos: ser(`h.${id}.mem`), color: c }))} />
        </Panel>
      </div>
      <div className="rejilla-2">
        <Panel titulo="Disponibilidad de servicios en el periodo" cuerpo={false}>
          {disp.length === 0 ? <Vacio titulo="Sin muestras todavía" /> : (
            <table className="tabla"><thead><tr><th>Servicio / equipo</th><th>Disponibilidad</th><th>Muestras</th></tr></thead><tbody>
              {disp.sort((a, b) => a.serie.localeCompare(b.serie)).map(d => {
                const nombre = d.serie.startsWith('h.') ? `Agente / alcance · ${d.serie.split('.')[1]}` : d.serie.slice(2, -3).replace('@', ' · ')
                return <tr key={d.serie}><td className="mono" style={{ fontSize: 12.5 }}>{nombre}</td>
                  <td><Insignia tipo={d.pct >= 99.9 ? 'ok' : d.pct >= 95 ? 'aviso' : 'peligro'}>{num(d.pct, 1)} %</Insignia></td><td className="num">{d.n}</td></tr>
              })}</tbody></table>)}
        </Panel>
        <Panel titulo="Recursos de los componentes de seguridad (Lab-Centinela)" cuerpo={false}>
          {!datos.recursos ? <Vacio titulo="No disponible" /> : (
            <table className="tabla"><thead><tr><th>Componente</th><th>RAM</th><th>CPU media</th></tr></thead><tbody>
              {['suricata', 'controlador', 'procesador_alertas'].map(k => { const r = datos.recursos[k]; return (
                <tr key={k}><td>{k.replace('_', ' ')}</td><td className="num">{typeof r === 'object' ? `${num(r.rss_mb, 1)} MB` : 'no disponible'}</td>
                  <td className="num">{typeof r === 'object' ? `${num(r.cpu_medio_pct, 2)} %` : '—'}</td></tr>) })}
              <tr><td>Sistema (VM)</td><td className="num">{num(datos.recursos.sistema?.ram_usada_mb)} / {num(datos.recursos.sistema?.ram_total_mb)} MB</td><td className="num">carga {num(datos.recursos.sistema?.carga_1m, 2)}</td></tr>
              {datos.sensor && <tr><td>Sensor: paquetes capturados</td><td className="num" colSpan={2}>{num(datos.sensor.paquetes_capturados)} · {bytes(datos.sensor.bytes_decodificados)} · descartados {num(datos.sensor.paquetes_descartados_kernel)}</td></tr>}
            </tbody></table>)}
        </Panel>
      </div>
    </div>)}
  </>)
}
