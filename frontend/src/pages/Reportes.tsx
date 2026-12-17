import { useState } from 'react'
import { Download, FileText, Printer } from 'lucide-react'
import { api, exportUrl } from '../api'
import { fechaHora } from '../format'
import { useDatos } from '../live'
import { Cargando, ErrorCaja, Panel } from '../components/ui'
import { Logo } from '../components/Logo'

const REPORTES: { id: string; titulo: string; texto: string; rango?: boolean }[] = [
  { id: 'alertas', titulo: 'Alertas', texto: 'Todas las alertas con severidad, origen, regla, acción, estado y tiempos medidos.' },
  { id: 'cuarentenas', titulo: 'Historial de cuarentenas', texto: 'Inicio, duración configurada y efectiva, motivo del fin y recuperación medida.' },
  { id: 'metricas', titulo: 'Métricas', texto: 'Series históricas reales (tráfico, CPU, RAM, disponibilidad) del periodo elegido.', rango: true },
  { id: 'demostraciones', titulo: 'Resumen de demostraciones', texto: 'Escenarios ejecutados, pasos confirmados y tiempos del monitor independiente.' },
  { id: 'estado', titulo: 'Estado del laboratorio', texto: 'Indicadores principales y estado de las tres máquinas virtuales.' },
]

export function Reportes() {
  const [rango, setRango] = useState('1h')
  return (
    <div className="rejilla-2">
      {REPORTES.map(r => (
        <Panel key={r.id} titulo={r.titulo} icono={<FileText size={17} />}>
          <p className="tenue" style={{ marginTop: 0 }}>{r.texto}</p>
          {r.rango && <div className="segmentado" style={{ marginBottom: 12 }}>{['5m', '15m', '1h', '24h'].map(k =>
            <button key={k} className={rango === k ? 'activo' : ''} onClick={() => setRango(k)}>{k}</button>)}</div>}
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <a className="btn" href={exportUrl(r.id, 'csv', r.rango ? { rango } : {})}><Download size={15} />CSV</a>
            <a className="btn" href={exportUrl(r.id, 'json', r.rango ? { rango } : {})}><Download size={15} />JSON</a>
            <a className="btn" href={`#/imprimir/${r.id}${r.rango ? `?rango=${rango}` : ''}`}><Printer size={15} />Vista imprimible (PDF)</a>
          </div>
        </Panel>))}
      <Panel titulo="Qué contienen los reportes">
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, display: 'grid', gap: 6 }}>
          <li>Metadatos: fecha de generación (UTC), usuario, periodo, filtros aplicados y unidades.</li>
          <li>Solo datos reales del laboratorio. Nunca contraseñas, claves, tokens ni cookies.</li>
          <li>La vista imprimible usa el diálogo del navegador: elige «Guardar como PDF».</li>
        </ul>
      </Panel>
    </div>
  )
}

export function Imprimible() {
  const [tipo, query] = location.hash.replace(/^#\/imprimir\/?/, '').split('?')
  const params = Object.fromEntries(new URLSearchParams(query ?? ''))
  const { datos, error } = useDatos(() => api(`/reportes/${tipo}?${new URLSearchParams({ formato: 'json', ...params })}`), [tipo, query], 0)
  if (error) return <ErrorCaja mensaje={error} />
  if (!datos) return <Cargando />
  const filas: any[] = Array.isArray(datos.datos) ? datos.datos : []
  const columnas = filas.length ? Object.keys(filas[0]).filter(c => !['huella', 'extra'].includes(c)).slice(0, 12) : []
  const celda = (v: any) => v === null || v === undefined ? '—' : typeof v === 'object' ? JSON.stringify(v).slice(0, 120) : String(v).length > 90 ? String(v).slice(0, 90) + '…' : String(v)
  return (
    <div className="imprimible">
      <div className="no-imprimir" style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        <a className="btn" href="#/reportes">Volver</a><button className="btn primario" onClick={() => window.print()}><Printer size={15} />Imprimir / guardar como PDF</button></div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, borderBottom: '2px solid #242622', paddingBottom: 12, marginBottom: 14 }}>
        <Logo size={40} /><div><h1>CENTINELA · Reporte de {tipo}</h1><div className="tenue">Plataforma de seguridad y administración SDN</div></div></div>
      <dl className="definiciones" style={{ marginBottom: 16 }}>
        {Object.entries(datos.metadatos).map(([k, v]) => <><dt key={k}>{k.replace(/_/g, ' ')}</dt><dd>{k.endsWith('utc') ? `${v} (${fechaHora(v as string)} hora de Perú)` : String(v)}</dd></>)}
      </dl>
      {tipo === 'estado' ? <pre className="mono" style={{ fontSize: 11, whiteSpace: 'pre-wrap' }}>{JSON.stringify(filas, null, 1)}</pre> : filas.length === 0
        ? <p>Sin registros para los filtros indicados.</p> : (
        <table className="tabla"><thead><tr>{columnas.map(c => <th key={c}>{c.replace(/_/g, ' ')}</th>)}</tr></thead>
          <tbody>{filas.slice(0, 500).map((f, i) => <tr key={i}>{columnas.map(c => <td key={c} className={/ip|mac|id|sid/.test(c) ? 'mono' : ''}>{celda(f[c])}</td>)}</tr>)}</tbody></table>)}
      {filas.length > 500 && <p className="tenue">Se muestran 500 de {filas.length} registros; el CSV/JSON contiene todos.</p>}
    </div>
  )
}
