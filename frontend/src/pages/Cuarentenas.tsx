import { useState } from 'react'
import { Lock, RotateCcw, ShieldCheck } from 'lucide-react'
import { api, type Cuarentena, type Sesion } from '../api'
import { fechaHora, FIN_CUAR, ms, num } from '../format'
import { restante, useDatos, useTic, useVivo } from '../live'
import { Cargando, CuentaCircular, ErrorCaja, Insignia, Modal, Panel, useAvisar, Vacio } from '../components/ui'

export function Cuarentenas({ sesion }: { sesion: Sesion }) {
  useTic(1000)
  const vivo = useVivo()
  const avisar = useAvisar()
  const { datos, error, recargar } = useDatos(() => api('/cuarentenas'), [], 4000)
  const flujos = useDatos(() => api('/flujos'), [], 5000)
  const [confirmar, setConfirmar] = useState<Cuarentena | null>(null)
  const [enviando, setEnviando] = useState(false)
  if (error && !datos) return <ErrorCaja mensaje={error} />
  if (!datos) return <Cargando />
  const activas = vivo.cuarentenas.length || vivo.conexion !== 'conectado' ? vivo.cuarentenas : datos.active
  const fl200 = (flujos.datos?.flujos ?? []).filter((f: any) => f.tipo === 'cuarentena')
  const restaurar = async () => {
    setEnviando(true)
    try {
      await api('/cuarentenas/restaurar', { method: 'POST', body: { objetivo: 'lab-cliente', confirmacion: true } })
      avisar('ok', 'Restauración manual aplicada y registrada en la auditoría')
      setConfirmar(null); recargar()
    } catch (e: any) { avisar('peligro', e.message) } finally { setEnviando(false) }
  }
  const c = datos.counters ?? {}
  return (<>
    <div className="pila">
      {activas.length === 0 ? (
        <Panel><Vacio icono={<ShieldCheck size={30} />} titulo="No hay cuarentenas activas">Todos los equipos tienen conectividad experimental normal.
          Las cuarentenas solo se aplican a Lab-Cliente ante el marcador de demostración autorizado.</Vacio></Panel>
      ) : activas.map((q: Cuarentena) => {
        const r = restante(q, vivo)
        return (
          <Panel key={q.id} className="tarjeta-cuar" cuerpo={false}>
            <CuentaCircular restante={r} total={q.duration_s} />
            <div>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 6 }}>
                <Insignia tipo="peligro" icono="cuarentena">En cuarentena</Insignia><h2 style={{ fontSize: 18 }}>{q.target}</h2>
                <span className="mono tenue">{q.ip} · {q.mac} · puerto {q.port}</span></div>
              <dl className="definiciones" style={{ gridTemplateColumns: '170px 1fr' }}>
                <dt>Motivo</dt><dd>{q.reason}</dd>
                <dt>Inicio</dt><dd className="num">{fechaHora(q.started_utc)}</dd>
                <dt>Duración configurada</dt><dd className="num">{q.duration_s} s · vence {fechaHora(q.expires_utc)}</dd>
                <dt>Estado de la política</dt><dd>{fl200.length >= 2
                  ? <Insignia tipo="peligro" icono="cuarentena">{fl200.length} flujos DROP (prioridad 200) en el switch</Insignia>
                  : <Insignia tipo="aviso">Comprobando flujos en el switch…</Insignia>} {q.extra?.barrier_confirmed && <span className="tenue" style={{ fontSize: 12.5 }}>· confirmada por barrera OpenFlow en {ms(q.apply_ms)}</span>}</dd>
                <dt>Solicitada por</dt><dd>{q.requested_by}</dd>
                <dt>Administración</dt><dd><Insignia tipo="ok">disponible por la red de gestión</Insignia></dd>
              </dl>
            </div>
            <div style={{ alignSelf: 'start' }}>
              <button className="btn peligro" disabled={sesion.rol !== 'admin'} onClick={() => setConfirmar(q)}
                title={sesion.rol !== 'admin' ? 'Solo el rol administrador puede restaurar' : 'Restaurar la conectividad ahora'}><RotateCcw size={15} />Restaurar ahora</button>
            </div>
          </Panel>)
      })}
      <div className="kpis">
        {[['Aplicadas', c.aplicadas], ['Restauradas automáticamente', c.restauradas_auto], ['Restauradas manualmente', c.restauradas_manual], ['Solicitudes rechazadas', c.rechazadas]].map(([t, v]) => (
          <Panel key={t as string} className="kpi" cuerpo={false}><div className="titulo">{t}</div><div className="valor num">{num(v as number)}</div>
            <div className="pie">desde el último arranque del controlador</div></Panel>))}
      </div>
      <Panel titulo="Historial de cuarentenas y recuperaciones" cuerpo={false}
        acciones={<span className="tenue" style={{ fontSize: 12.5 }}>Duración efectiva = aplicada → finalizada · Recuperación = fin → portal accesible (medido)</span>}>
        {datos.history.length === 0 ? <Vacio titulo="Sin historial todavía" /> : (
          <div className="tabla-env"><table className="tabla">
            <thead><tr><th>ID</th><th>Equipo</th><th>Inicio</th><th>Configurada</th><th>Duración efectiva</th><th>Fin</th><th>Motivo del fin</th><th>Recuperación medida</th><th>Origen</th></tr></thead>
            <tbody>{datos.history.map((h: Cuarentena) => (
              <tr key={h.id}>
                <td className="mono">{h.id}</td><td>{h.target}</td><td className="num">{fechaHora(h.started_utc)}</td>
                <td className="num">{h.duration_s} s</td><td className="num">{ms(h.duracion_efectiva_ms)}</td><td className="num">{fechaHora(h.ended_utc)}</td>
                <td>{h.end_reason === 'manual' ? <Insignia tipo="aviso">{FIN_CUAR.manual}</Insignia> : <Insignia tipo="ok">{FIN_CUAR[h.end_reason ?? ''] ?? h.end_reason}</Insignia>}</td>
                <td className="num">{h.recuperacion ? ms(h.recuperacion.recuperacion_ms) : <span className="tenue" title="Las cuarentenas anteriores al despliegue del monitor de recuperación no tienen esta medida">no medida</span>}</td>
                <td className="trunc" title={h.requested_by}>{h.requested_by}</td>
              </tr>))}</tbody>
          </table></div>)}
      </Panel>
    </div>
    {confirmar && (
      <Modal titulo="Confirmar restauración manual" onCerrar={() => setConfirmar(null)}
        pie={<><button className="btn" onClick={() => setConfirmar(null)}>Cancelar</button>
          <button className="btn peligro" onClick={restaurar} disabled={enviando}><Lock size={15} />{enviando ? 'Restaurando…' : 'Sí, restaurar conectividad'}</button></>}>
        <p style={{ marginTop: 0 }}>Se eliminarán los flujos de cuarentena de <strong>{confirmar.target}</strong> y recuperará su tráfico experimental de inmediato
          ({Math.ceil(restante(confirmar, vivo))} s antes de lo previsto).</p>
        <p className="tenue" style={{ marginBottom: 0 }}>La acción quedará registrada en la auditoría con tu usuario ({sesion.usuario}).</p>
      </Modal>)}
  </>)
}
