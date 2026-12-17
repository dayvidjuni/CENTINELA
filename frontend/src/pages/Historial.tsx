import { useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '../api'
import { fechaHora, FIN_CUAR, ms } from '../format'
import { useDatos } from '../live'
import { Cargando, ErrorCaja, Insignia, Panel, Vacio } from '../components/ui'

const TIPOS: [string, string][] = [['eventos', 'Eventos del controlador'], ['cuarentenas', 'Cuarentenas'], ['demostraciones', 'Demostraciones'], ['auditoria', 'Auditoría']]

export function Historial() {
  const [tipo, setTipo] = useState('eventos')
  const [pagina, setPagina] = useState(1)
  const { datos, error } = useDatos(() => api(`/historial?tipo=${tipo}&pagina=${pagina}&por_pagina=25`), [tipo, pagina], 10000)
  const paginas = datos ? Math.max(1, Math.ceil(datos.total / 25)) : 1
  return (
    <Panel titulo="Historial" cuerpo={false} acciones={<div className="segmentado" role="tablist">{TIPOS.map(([k, t]) =>
      <button key={k} role="tab" aria-selected={tipo === k} className={tipo === k ? 'activo' : ''} onClick={() => { setTipo(k); setPagina(1) }}>{t}</button>)}</div>}>
      {error && !datos ? <div className="panel-cuerpo"><ErrorCaja mensaje={error} /></div> : !datos || datos.tipo !== tipo ? <Cargando /> : datos.items.length === 0 ? <Vacio titulo="Sin registros" /> : (
        <div className="tabla-env">
          {tipo === 'eventos' && <table className="tabla"><thead><tr><th>Fecha y hora</th><th>Nivel</th><th>Tipo</th><th>Mensaje</th></tr></thead><tbody>
            {datos.items.map((e: any, i: number) => <tr key={i}><td className="num" style={{ whiteSpace: 'nowrap' }}>{fechaHora(e.ts)}</td>
              <td><Insignia tipo={e.level === 'warning' ? 'aviso' : 'neutro'}>{e.level === 'warning' ? 'aviso' : 'info'}</Insignia></td>
              <td className="mono" style={{ fontSize: 12.5 }}>{e.type}</td><td style={{ overflowWrap: 'anywhere' }}>{e.message}</td></tr>)}</tbody></table>}
          {tipo === 'cuarentenas' && <table className="tabla"><thead><tr><th>Inicio</th><th>Equipo</th><th>Configurada</th><th>Efectiva</th><th>Fin</th><th>Recuperación</th><th>Motivo</th></tr></thead><tbody>
            {datos.items.map((h: any) => <tr key={h.id}><td className="num">{fechaHora(h.started_utc)}</td><td>{h.target}</td><td>{h.duration_s} s</td>
              <td className="num">{ms(h.duracion_efectiva_ms)}</td><td>{FIN_CUAR[h.end_reason] ?? h.end_reason}</td>
              <td className="num">{h.recuperacion ? ms(h.recuperacion.recuperacion_ms) : 'no medida'}</td><td className="trunc">{h.reason}</td></tr>)}</tbody></table>}
          {tipo === 'demostraciones' && <table className="tabla"><thead><tr><th>Inicio</th><th>Escenario</th><th>Modo</th><th>Usuario</th><th>Estado</th><th>Pasos</th><th>Interrupción</th><th>Recuperación</th></tr></thead><tbody>
            {datos.items.map((d: any) => <tr key={d.id}><td className="num">{fechaHora(d.inicio_utc)}</td><td>{d.escenario}</td><td>{d.modo === 'paso_a_paso' ? 'paso a paso' : 'automático'}</td>
              <td>{d.usuario}</td><td><Insignia tipo={d.estado === 'completada' ? 'ok' : d.estado === 'en_curso' ? 'primario' : 'aviso'}>{d.estado}</Insignia></td>
              <td>{d.pasos.filter((p: any) => p.estado === 'ok').length}/{d.pasos.length}</td>
              <td className="num">{ms(d.tiempos?.interrupcion_efectiva_ms)}</td><td className="num">{ms(d.tiempos?.recuperacion_efectiva_ms)}</td></tr>)}</tbody></table>}
          {tipo === 'auditoria' && <table className="tabla"><thead><tr><th>Fecha y hora</th><th>Usuario</th><th>Acción</th><th>Objeto</th><th>Resultado</th><th>IP</th></tr></thead><tbody>
            {datos.items.map((a: any) => <tr key={a.id}><td className="num">{fechaHora(a.ts_utc)}</td><td>{a.usuario}</td><td className="mono" style={{ fontSize: 12.5 }}>{a.accion}</td>
              <td>{a.objeto}</td><td><Insignia tipo={a.resultado === 'ok' ? 'ok' : 'aviso'}>{a.resultado}</Insignia></td><td className="mono">{a.ip}</td></tr>)}</tbody></table>}
        </div>)}
      {datos && <div className="paginacion"><span>{datos.total} registros · página {pagina} de {paginas}</span>
        <div className="acciones"><button className="btn peq" disabled={pagina <= 1} onClick={() => setPagina(p => p - 1)}><ChevronLeft size={14} />Anterior</button>
          <button className="btn peq" disabled={pagina >= paginas} onClick={() => setPagina(p => p + 1)}>Siguiente<ChevronRight size={14} /></button></div></div>}
    </Panel>
  )
}
