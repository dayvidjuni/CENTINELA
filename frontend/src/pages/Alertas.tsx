import { useEffect, useState } from 'react'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, FlaskConical, Search } from 'lucide-react'
import { api, exportUrl, type Alerta } from '../api'
import { ESTADO_ALERTA, fechaHora, FIN_CUAR, limaAIso, ms, SEV_CLASE, SEV_TXT } from '../format'
import { useDatos } from '../live'
import { Cajon, Cargando, ErrorCaja, Insignia, Panel, Vacio } from '../components/ui'

const ACCION_CORTA: Record<string, string> = { 'registrar y marcar para revisión': 'registrar + revisión', cuarentena: 'cuarentena', registrar: 'registrar', observar: 'observar', ninguna: 'ninguna' }
const idDeHash = () => new URLSearchParams(location.hash.split('?')[1] ?? '').get('id')

export function Alertas() {
  const [q, setQ] = useState('')
  const [qDeb, setQDeb] = useState('')
  const [sev, setSev] = useState<string[]>([])
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [disp, setDisp] = useState('')
  const [tipo, setTipo] = useState('todas')
  const [orden, setOrden] = useState<[string, string]>(['fecha', 'desc'])
  const [pagina, setPagina] = useState(1)
  const [sel, setSel] = useState<string | null>(idDeHash())
  useEffect(() => { const t = setTimeout(() => { setQDeb(q); setPagina(1) }, 300); return () => clearTimeout(t) }, [q])
  const params: Record<string, string | undefined> = {
    q: qDeb || undefined, severidad: sev.join(',') || undefined, desde: limaAIso(desde), hasta: limaAIso(hasta),
    dispositivo: disp || undefined, tipo, ordenar: orden[0], dir: orden[1], pagina: String(pagina), por_pagina: '20',
  }
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]).toString()
  const { datos, error, cargando } = useDatos(() => api(`/alertas?${qs}`), [qs], 8000)
  const exp = { q: params.q, severidad: params.severidad, desde: params.desde, hasta: params.hasta, dispositivo: params.dispositivo, tipo_alerta: tipo }
  const col = (k: string, t: string) => (
    <th aria-sort={orden[0] === k ? (orden[1] === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button onClick={() => { setOrden(o => [k, o[0] === k && o[1] === 'desc' ? 'asc' : 'desc']); setPagina(1) }}>{t}
        {orden[0] === k && (orden[1] === 'desc' ? <ArrowDown size={12} /> : <ArrowUp size={12} />)}</button></th>)
  const togSev = (s: string) => { setSev(x => x.includes(s) ? x.filter(y => y !== s) : [...x, s]); setPagina(1) }

  return (<>
    <Panel titulo="Alertas e incidentes" cuerpo={false} acciones={<>
      <a className="btn peq" href={exportUrl('alertas', 'csv', exp)}><Download size={14} />CSV</a>
      <a className="btn peq" href={exportUrl('alertas', 'json', exp)}><Download size={14} />JSON</a></>}>
      <div className="filtros">
        <div style={{ position: 'relative' }}><Search size={15} style={{ position: 'absolute', left: 9, top: 10, color: 'var(--texto-2)' }} />
          <input className="campo" style={{ paddingLeft: 30, width: 260 }} placeholder="Buscar descripción, IP, SID o ID" value={q} onChange={e => setQ(e.target.value)} aria-label="Buscar" /></div>
        <div className="segmentado" role="group" aria-label="Severidad">
          {['alta', 'media', 'baja'].map(s => <button key={s} className={sev.includes(s) ? 'activo' : ''} aria-pressed={sev.includes(s)} onClick={() => togSev(s)}>{SEV_TXT[s]}</button>)}</div>
        <label className="tenue" style={{ fontSize: 12.5 }}>Desde <input type="datetime-local" className="campo" value={desde} onChange={e => { setDesde(e.target.value); setPagina(1) }} /></label>
        <label className="tenue" style={{ fontSize: 12.5 }}>Hasta <input type="datetime-local" className="campo" value={hasta} onChange={e => { setHasta(e.target.value); setPagina(1) }} /></label>
        <select className="campo" value={disp} onChange={e => { setDisp(e.target.value); setPagina(1) }} aria-label="Dispositivo">
          <option value="">Todos los dispositivos</option><option value="lab-cliente">Lab-Cliente</option><option value="lab-victima">Lab-Victima</option><option value="lab-centinela">Lab-Centinela</option></select>
        <select className="campo" value={tipo} onChange={e => { setTipo(e.target.value); setPagina(1) }} aria-label="Tipo">
          <option value="todas">Todos los eventos</option><option value="demostracion">Solo demostración</option><option value="otros">Excluir demostración</option></select>
        <span className="tenue" style={{ fontSize: 12 }}>Fechas en hora de Perú</span>
      </div>
      {error && !datos ? <div className="panel-cuerpo"><ErrorCaja mensaje={error} /></div> : !datos ? <Cargando /> : datos.items.length === 0
        ? <Vacio titulo="No hay alertas con estos filtros">Prueba a ampliar el intervalo de fechas o a quitar filtros.</Vacio> : (
        <div className="tabla-env" style={{ opacity: cargando ? .7 : 1 }}>
          <table className="tabla">
            <thead><tr><th>ID</th>{col('fecha', 'Fecha y hora')}{col('severidad', 'Severidad')}<th className="col-opc">Dispositivo</th>{col('origen', 'Origen')}<th className="col-opc">Destino</th>
              {col('sid', 'Regla')}<th>Descripción</th><th>Acción</th>{col('estado', 'Estado')}</tr></thead>
            <tbody>{datos.items.map((a: Alerta) => (
              <tr key={a.id} className={`clic ${sel === a.id ? 'sel' : ''}`} onClick={() => setSel(a.id)} tabIndex={0} onKeyDown={e => e.key === 'Enter' && setSel(a.id)}>
                <td className="mono" title={a.id}>{a.id.slice(0, 8)}</td>
                <td className="num" style={{ whiteSpace: 'nowrap' }}>{fechaHora(a.fecha_evento_utc)}</td>
                <td><Insignia tipo={SEV_CLASE[a.severidad]}>{SEV_TXT[a.severidad]}</Insignia></td>
                <td className="col-opc">{a.dispositivo_origen ?? '—'}</td>
                <td className="mono">{a.ip_origen}{a.puerto_origen ? `:${a.puerto_origen}` : ''}</td>
                <td className="mono col-opc">{a.ip_destino}{a.puerto_destino ? `:${a.puerto_destino}` : ''}</td>
                <td className="mono">{a.sid}</td>
                <td className="trunc" title={a.descripcion}>{a.demostracion && <span title="Evento de demostración (marcador benigno)"><FlaskConical size={13} style={{ verticalAlign: -2, color: 'var(--primario)', marginRight: 5 }} /></span>}{a.descripcion}</td>
                <td className="nw" title={a.accion ?? undefined}>{ACCION_CORTA[a.accion ?? ''] ?? a.accion ?? '—'}</td>
                <td><Insignia tipo={ESTADO_ALERTA[a.estado]?.[1] ?? 'neutro'}>{ESTADO_ALERTA[a.estado]?.[0] ?? a.estado}</Insignia></td>
              </tr>))}</tbody>
          </table>
        </div>)}
      {datos && <div className="paginacion">
        <span>{datos.total} alertas · página {datos.pagina} de {datos.paginas}</span>
        <span><FlaskConical size={13} style={{ verticalAlign: -2, color: 'var(--primario)' }} /> = evento de demostración</span>
        <div className="acciones">
          <button className="btn peq" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)}><ChevronLeft size={14} />Anterior</button>
          <button className="btn peq" disabled={pagina >= datos.paginas} onClick={() => setPagina(p => p + 1)}>Siguiente<ChevronRight size={14} /></button></div>
      </div>}
    </Panel>
    {sel && <DetalleAlerta id={sel} onCerrar={() => { setSel(null); if (location.hash.includes('?')) history.replaceState(null, '', '#/alertas') }} />}
  </>)
}

function DetalleAlerta({ id, onCerrar }: { id: string; onCerrar: () => void }) {
  const { datos, error } = useDatos(() => api(`/alertas/${id}`), [id], 0)
  return (
    <Cajon titulo="Detalle del incidente" onCerrar={onCerrar}>
      {error ? <ErrorCaja mensaje={error} /> : !datos ? <Cargando /> : (() => {
        const a: Alerta = datos.alerta
        return (<>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
            <Insignia tipo={SEV_CLASE[a.severidad]}>Severidad {SEV_TXT[a.severidad].toLowerCase()}</Insignia>
            <Insignia tipo={ESTADO_ALERTA[a.estado]?.[1] ?? 'neutro'}>{ESTADO_ALERTA[a.estado]?.[0] ?? a.estado}</Insignia>
            {a.demostracion ? <Insignia tipo="primario">Evento de demostración</Insignia> : <Insignia tipo="neutro">Regla general</Insignia>}
          </div>
          <h3 style={{ fontSize: 16, marginBottom: 12 }}>{a.descripcion}</h3>
          <dl className="definiciones">
            <dt>Identificador</dt><dd className="mono">{a.id}</dd>
            <dt>Regla (SID)</dt><dd className="mono">{a.sid}</dd><dt>Categoría</dt><dd>{a.categoria}</dd>
            <dt>Origen</dt><dd className="mono">{a.ip_origen}:{a.puerto_origen} {a.mac_origen && `(${a.mac_origen})`}</dd>
            <dt>Destino</dt><dd className="mono">{a.ip_destino}:{a.puerto_destino}</dd>
            <dt>Protocolo</dt><dd>{a.protocolo}{a.http_ruta && <> · ruta <span className="mono">{a.http_ruta}</span></>}</dd>
            <dt>Política</dt><dd>{a.politica}</dd><dt>Acción</dt><dd>{a.accion ?? '—'}{a.accion_duracion_s ? ` (${a.accion_duracion_s} s)` : ''}</dd>
            <dt>Resultado</dt><dd>{a.resultado}</dd>
            <dt>Detección → ingesta</dt><dd className="num">{ms(a.latencia_deteccion_ms)}</dd>
            <dt>Procesamiento</dt><dd className="num">{ms(a.tiempo_procesamiento_ms)}</dd>
            {a.latencia_politica_ms !== null && <><dt>Detección → política</dt><dd className="num">{ms(a.latencia_politica_ms)}</dd></>}
          </dl>
          <h3 style={{ fontSize: 14, margin: '20px 0 12px' }}>Línea temporal</h3>
          <ol className="linea">
            {datos.etapas.map((e: any) => (
              <li key={e.etapa}><span className={`hito ${e.etapa === 'Aplicación' ? 'peligro' : 'ok'}`} />
                <strong>{e.etapa}</strong> <span className="tenue num" style={{ fontSize: 12.5 }}>· {fechaHora(e.utc)}</span>
                <div className="tenue" style={{ fontSize: 13 }}>{e.detalle}</div></li>))}
            {a.cuarentena_id && !datos.cuarentena?.ended_utc && <li><span className="hito curso" /><strong>Recuperación</strong><div className="tenue" style={{ fontSize: 13 }}>Pendiente: la cuarentena sigue activa.</div></li>}
          </ol>
          {datos.cuarentena && <p className="tenue" style={{ fontSize: 12.5 }}>Cuarentena <span className="mono">{datos.cuarentena.id}</span> · {FIN_CUAR[datos.cuarentena.end_reason] ?? 'en curso'}</p>}
        </>)
      })()}
    </Cajon>
  )
}
