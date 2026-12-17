import { useEffect, useState } from 'react'
import { CheckCircle2, ExternalLink, Maximize2, Minimize2, Play, ShieldCheck, SkipForward, Square, XCircle } from 'lucide-react'
import { api, type Demo, type DemoPaso, type Sesion } from '../api'
import { fechaHora, ms } from '../format'
import { restante, useTic, useVivo } from '../live'
import { CuentaCircular, Insignia, Panel, useAvisar, Vacio } from '../components/ui'

// Etapas visuales de la exposición → pasos confirmados por el backend
const ETAPAS: { titulo: string; ids: string[]; texto: string }[] = [
  { titulo: 'Estado del laboratorio', ids: ['estado', 'portal'], texto: 'Servicios, switch, agentes y portal comprobados' },
  { titulo: 'Eventos informativo y de advertencia', ids: ['info', 'advertencia'], texto: 'Se registran sin cortar la conectividad' },
  { titulo: 'Evento generado', ids: ['marcador'], texto: 'Lab-Cliente envía el marcador benigno autorizado' },
  { titulo: 'Detección de Suricata', ids: ['deteccion'], texto: 'El sensor analiza la copia del tráfico (mon0)' },
  { titulo: 'Evaluación de política', ids: ['politica'], texto: 'El procesador decide según la regla' },
  { titulo: 'Aplicación de cuarentena', ids: ['aplicacion', 'aislamiento'], texto: 'OpenFlow aísla a Lab-Cliente; la administración sigue disponible' },
  { titulo: 'Cuenta regresiva', ids: ['cuenta'], texto: 'La política expira sola en el switch' },
  { titulo: 'Recuperación automática', ids: ['recuperacion'], texto: 'El portal vuelve a responder sin intervención' },
  { titulo: 'Resultado final', ids: ['resultado'], texto: 'Resumen de comprobaciones y tiempos medidos' },
]
const ESCENARIOS: { id: string; paso?: boolean; titulo: string; texto: string; primario?: boolean }[] = [
  { id: 'completa', titulo: 'Demostración completa', texto: 'Estado → eventos → cuarentena → recuperación', primario: true },
  { id: 'completa', paso: true, titulo: 'Completa paso a paso', texto: 'Se detiene antes de cada evento para explicarlo' },
  { id: 'cuarentena', titulo: 'Escenario de cuarentena', texto: 'Solo el marcador autorizado y la recuperación' },
  { id: 'info', titulo: 'Evento informativo', texto: 'Marcador SID 9100001 desde Lab-Cliente' },
  { id: 'advertencia', titulo: 'Advertencia benigna', texto: 'Marcador SID 9100002, marcado para revisión' },
  { id: 'estado', titulo: 'Comprobar estado inicial', texto: 'Servicios, switch y agentes' },
]
const TIEMPOS: [string, string, (v: any) => string][] = [
  ['deteccion_ms', 'Detección (paquete → alerta)', ms], ['procesamiento_ms', 'Procesamiento de la alerta', ms],
  ['evento_a_politica_ms', 'Detección → política aplicada', ms], ['aplicacion_openflow_ms', 'Aplicación OpenFlow (barrera)', ms],
  ['orden_a_politica_ms', 'Orden de demostración → aislamiento', ms], ['duracion_configurada_s', 'Duración configurada', v => `${v} s`],
  ['duracion_efectiva_politica_ms', 'Duración efectiva de la política', ms], ['interrupcion_efectiva_ms', 'Interrupción efectiva (monitor)', ms],
  ['recuperacion_efectiva_ms', 'Recuperación efectiva', ms],
]

function estadoEtapa(pasos: DemoPaso[]): string {
  if (!pasos.length) return 'ausente'
  if (pasos.some(p => p.estado === 'fallo')) return 'fallo'
  if (pasos.every(p => p.estado === 'ok')) return 'ok'
  if (pasos.some(p => p.estado === 'en_curso' || p.estado === 'ok')) return 'curso'
  if (pasos.every(p => p.estado === 'omitido')) return 'omitido'
  return 'pendiente'
}

export function Demostracion({ sesion }: { sesion: Sesion }) {
  useTic(500)
  const vivo = useVivo()
  const avisar = useAvisar()
  const [demo, setDemo] = useState<Demo | null>(null)
  const [pantalla, setPantalla] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  useEffect(() => { api('/demostraciones/actual').then(r => setDemo(r.demo)).catch(() => {}) }, [])
  useEffect(() => { if (vivo.demo) setDemo(vivo.demo) }, [vivo.demo])
  useEffect(() => {
    const f = () => { if (!document.fullscreenElement) setPantalla(false) }
    document.addEventListener('fullscreenchange', f)
    return () => document.removeEventListener('fullscreenchange', f)
  }, [])
  const enCurso = demo?.estado === 'en_curso'
  const admin = sesion.rol === 'admin'
  const iniciar = async (escenario: string, paso = false) => {
    setOcupado(true)
    try { const r = await api('/demostraciones', { method: 'POST', body: { escenario, paso_a_paso: paso } }); setDemo(r.demo) }
    catch (e: any) { avisar('aviso', e.message) } finally { setOcupado(false) }
  }
  const accion = async (p: string) => { try { await api(`/demostraciones/actual/${p}`, { method: 'POST' }) } catch (e: any) { avisar('aviso', e.message) } }
  const togglePantalla = () => {
    if (!pantalla) { document.documentElement.requestFullscreen?.().catch(() => {}); setPantalla(true) }
    else { if (document.fullscreenElement) document.exitFullscreen(); setPantalla(false) }
  }
  const q = vivo.cuarentenas.find(x => x.target === 'lab-cliente')
  const etapas = ETAPAS.map(e => ({ ...e, pasos: (demo?.pasos ?? []).filter(p => e.ids.includes(p.id)) })).filter(e => !demo || e.pasos.length)

  return (
    <div className={`demo ${pantalla ? 'completa-pantalla' : ''}`}>
      <div className="pila">
        <Panel titulo="Escenarios predefinidos" acciones={<button className="btn peq" onClick={togglePantalla} title="Pantalla completa para la exposición">
          {pantalla ? <Minimize2 size={14} /> : <Maximize2 size={14} />}{pantalla ? 'Salir' : 'Pantalla completa'}</button>}>
          <div className="escenarios">
            {ESCENARIOS.map(e => (
              <button key={e.id + (e.paso ? 'p' : '')} className={`btn ${e.primario ? 'primario' : ''}`} disabled={!admin || enCurso || ocupado}
                onClick={() => iniciar(e.id, e.paso)} title={!admin ? 'Solo el rol administrador puede iniciar demostraciones' : undefined}>
                <Play size={16} /><span>{e.titulo}<small>{e.texto}</small></span></button>))}
          </div>
          <p className="tenue" style={{ fontSize: 12.5, marginBottom: 0 }}>Solo escenarios del laboratorio: los marcadores son peticiones HTTP inocuas que envía Lab-Cliente por la red experimental. Cerrar el navegador no interrumpe la demostración ni la recuperación.</p>
        </Panel>
        <Panel titulo="Portal académico">
          <a className="btn" href="http://127.0.0.1:8088/" target="_blank" rel="noopener noreferrer"><ExternalLink size={15} />Abrir el portal en otra pestaña</a>
          <p className="tenue" style={{ fontSize: 12.5, marginBottom: 0 }}>Requiere el túnel del portal (<span className="mono">scripts/portal_tunnel.sh start</span>), que entra por Lab-Cliente: durante la cuarentena verás su indicador en rojo.</p>
        </Panel>
        {demo && (
          <Panel titulo="Sesión de demostración">
            <dl className="definiciones" style={{ gridTemplateColumns: '110px 1fr' }}>
              <dt>Escenario</dt><dd>{demo.escenario} · {demo.modo === 'paso_a_paso' ? 'paso a paso' : 'automático'}</dd>
              <dt>Inicio</dt><dd>{fechaHora(demo.inicio_utc)}</dd><dt>Operador</dt><dd>{demo.usuario}</dd>
              <dt>Estado</dt><dd><Insignia tipo={demo.estado === 'completada' ? 'ok' : demo.estado === 'en_curso' ? 'primario' : 'aviso'}>{demo.estado.replace('_', ' ')}</Insignia></dd>
            </dl>
            {enCurso && admin && <button className="btn peq" style={{ marginTop: 12 }} onClick={() => accion('cancelar')}><Square size={13} />Cancelar y restaurar al cliente</button>}
          </Panel>)}
      </div>

      <div className="pila">
        {!demo ? <Panel><Vacio icono={<ShieldCheck size={34} />} titulo="Listo para la demostración">Elige un escenario. Cada paso se marcará solo cuando el sistema lo confirme con datos reales.</Vacio></Panel> : (<>
          {demo.esperando && (
            <Panel className="no-imprimir"><div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
              <div style={{ flex: 1 }}><h2 style={{ fontSize: 19 }}>Siguiente: {demo.pasos.find(p => p.id === demo.paso_actual)?.titulo}</h2>
                <p className="tenue" style={{ margin: '4px 0 0' }}>Las mediciones no dependen de esta pausa: se toman con un monitor independiente.</p></div>
              <button className="btn primario grande" onClick={() => accion('continuar')} autoFocus disabled={!admin}><SkipForward size={18} />Continuar</button></div></Panel>)}
          <ol className="etapas">
            {etapas.map((e, i) => {
              const st = estadoEtapa(e.pasos)
              const det = [...e.pasos].reverse().find(p => p.detalle)?.detalle
              const cuenta = e.ids.includes('cuenta') && q && st === 'curso'
              return (
                <li key={e.titulo} className={`etapa ${st === 'curso' ? 'curso' : st}`} aria-current={st === 'curso' ? 'step' : undefined}>
                  <span className="n">{st === 'ok' ? <CheckCircle2 size={20} /> : st === 'fallo' ? <XCircle size={20} /> : i + 1}</span>
                  <div><h3>{e.titulo}</h3><p>{det ?? e.texto}</p></div>
                  {cuenta ? <CuentaCircular restante={restante(q, vivo)} total={q.duration_s} size={pantalla ? 130 : 96} grosor={8} />
                    : <Insignia tipo={st === 'ok' ? 'ok' : st === 'fallo' ? 'peligro' : st === 'curso' ? 'primario' : 'neutro'}>
                      {st === 'ok' ? 'confirmado' : st === 'fallo' ? 'fallido' : st === 'curso' ? 'en curso' : st === 'omitido' ? 'omitido' : 'pendiente'}</Insignia>}
                </li>)
            })}
          </ol>
          {demo.estado !== 'en_curso' && (
            <Panel titulo={demo.estado === 'completada' ? 'Resultado: demostración completada' : `Resultado: ${demo.estado}`}
              acciones={<Insignia tipo={demo.estado === 'completada' ? 'ok' : 'aviso'}>{demo.resultado}</Insignia>}>
              {Object.keys(demo.tiempos ?? {}).length > 0 ? (<>
                <div className="tiempos">{TIEMPOS.filter(([k]) => demo.tiempos[k] !== undefined && demo.tiempos[k] !== null).map(([k, t, f]) =>
                  <div className="tiempo" key={k}><span>{t}</span><strong>{f(demo.tiempos[k])}</strong></div>)}</div>
                <p className="tenue" style={{ fontSize: 12.5, marginBottom: 0 }}>{demo.tiempos.nota} · {demo.tiempos.sondeos_monitor} sondeos del monitor.</p></>)
                : <p className="tenue" style={{ margin: 0 }}>Este escenario no aplica cuarentena; no hay tiempos de respuesta que medir.</p>}
            </Panel>)}
        </>)}
      </div>
    </div>
  )
}
