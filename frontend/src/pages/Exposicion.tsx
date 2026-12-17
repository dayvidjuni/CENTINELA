// Modo exposición: pantalla completa para proyectar. Topología isométrica protagonista,
// narrativa de 8 etapas, cronología e indicadores. EN VIVO sigue la demostración real (cada etapa
// se marca cuando el backend la confirma). La REPRODUCCIÓN EXPLICATIVA recorre una demostración ya
// registrada a ritmo de clase, claramente señalizada: nunca retrasa ni altera el sistema real.
import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, ChevronLeft, ChevronRight, Clock, History, LogOut, Maximize2, Minimize2, Monitor, Pause, Play,
  PlayCircle, RotateCcw, ShieldAlert, Timer, Lock, XCircle, LayoutDashboard } from 'lucide-react'
import { api, type Demo, type Sesion } from '../api'
import { hora, fechaLarga, ms } from '../format'
import { restante, useDatos, useTic, useVivo } from '../live'
import { Logo } from '../components/Logo'
import { useAvisar } from '../components/ui'
import { Isometrica } from '../topology/Isometrica'

interface Etapa { n: number; t: string; d: string; pasos: string[]; foco: string[]; responsable: string }
const ETAPAS: Etapa[] = [
  { n: 1, t: 'Red operativa', d: 'El cliente accede normalmente al portal académico a través del switch SDN.', pasos: ['estado', 'portal', 'info', 'advertencia'],
    foco: ['lab-cliente', 'exp-lab-cliente', 'ovs', 'exp-lab-victima', 'portal'], responsable: 'Open vSwitch y Portal Académico' },
  { n: 2, t: 'Evento de prueba', d: 'Lab-Cliente genera un marcador HTTP autorizado de laboratorio (inocuo).', pasos: ['marcador'],
    foco: ['lab-cliente', 'exp-lab-cliente'], responsable: 'Lab-Cliente' },
  { n: 3, t: 'Detección', d: 'Suricata analiza la copia del tráfico (espejo mon0) e identifica el evento con sus reglas.', pasos: ['deteccion'],
    foco: ['suricata', 'mon', 'ovs'], responsable: 'Suricata' },
  { n: 4, t: 'Análisis', d: 'El procesador de alertas valida identidad y evalúa la política correspondiente.', pasos: ['politica'],
    foco: ['alertas', 'eve'], responsable: 'Procesador de alertas' },
  { n: 5, t: 'Respuesta SDN', d: 'OS-Ken instala reglas DROP de prioridad 200 en el switch mediante OpenFlow 1.3.', pasos: ['aplicacion'],
    foco: ['osken', 'ctl', 'api-q', 'ovs'], responsable: 'Controlador OS-Ken' },
  { n: 6, t: 'Cuarentena', d: 'El switch bloquea temporalmente el tráfico experimental del cliente; la administración sigue disponible.', pasos: ['aislamiento', 'cuenta'],
    foco: ['lab-cliente', 'exp-lab-cliente', 'ovs'], responsable: 'Open vSwitch (hard_timeout)' },
  { n: 7, t: 'Recuperación', d: 'La política expira sola en el switch y el portal vuelve a responder sin intervención.', pasos: ['recuperacion'],
    foco: ['lab-cliente', 'exp-lab-cliente', 'ovs', 'exp-lab-victima', 'portal'], responsable: 'Open vSwitch y controlador' },
  { n: 8, t: 'Resultados', d: 'Tiempos reales medidos y comprobaciones superadas.', pasos: ['resultado'], foco: [], responsable: 'CENTINELA' },
]

function estadoEtapa(demo: Demo | null, e: Etapa): 'pendiente' | 'curso' | 'ok' | 'fallo' | 'ausente' {
  const ps = (demo?.pasos ?? []).filter(p => e.pasos.includes(p.id))
  if (!ps.length) return 'ausente'
  if (ps.some(p => p.estado === 'fallo')) return 'fallo'
  if (ps.every(p => p.estado === 'ok')) return 'ok'
  if (ps.some(p => p.estado === 'en_curso' || p.estado === 'ok')) return 'curso'
  return 'pendiente'
}

export function Exposicion({ sesion }: { sesion: Sesion }) {
  useTic(500)
  const vivo = useVivo()
  const avisar = useAvisar()
  const est = useDatos(() => api('/estado'), [], 5000)
  const topo = useDatos(() => api('/topologia'), [], 2500)
  const hist = useDatos(() => api('/historial?tipo=demostraciones&por_pagina=10'), [vivo.demo?.estado], 0)
  const [completa, setCompleta] = useState(!!document.fullscreenElement)
  const [verResultados, setVerResultados] = useState(false)
  const [rep, setRep] = useState<{ demo: Demo; i: number; auto: boolean } | null>(null)
  const demo = vivo.demo
  const enCurso = demo?.estado === 'en_curso'
  const admin = sesion.rol === 'admin'

  useEffect(() => { const f = () => setCompleta(!!document.fullscreenElement); document.addEventListener('fullscreenchange', f); return () => document.removeEventListener('fullscreenchange', f) }, [])
  // Al terminar una demostración real se muestran los resultados medidos
  // (solo si se vio en curso en esta pantalla: al abrirla no reaparecen resultados antiguos)
  const firma = demo ? `${demo.id}:${demo.estado}` : ''
  useEffect(() => {
    if (!demo) return
    const K = 'centinela.demoEnCurso'
    if (demo.estado === 'en_curso') { sessionStorage.setItem(K, demo.id); return }
    if (sessionStorage.getItem(K) === demo.id && demo.escenario !== 'estado') { sessionStorage.removeItem(K); setVerResultados(true) }
  }, [firma]) // eslint-disable-line
  // Reproducción explicativa: avance automático cada 6 s
  useEffect(() => {
    if (!rep?.auto) return
    const t = window.setTimeout(() => setRep(r => r && (r.i < ETAPAS.length - 1 ? { ...r, i: r.i + 1 } : { ...r, auto: false })), 6000)
    return () => clearTimeout(t)
  }, [rep])

  const ultimaRegistrada: Demo | null = useMemo(() => {
    const items = (hist.datos?.items ?? []) as any[]
    const d = items.find(x => x.estado === 'completada' && ['completa', 'cuarentena'].includes(x.escenario))
    return d ?? null
  }, [hist.datos])

  const iniciar = async (escenario: string) => {
    setRep(null); setVerResultados(false)
    try { await api('/demostraciones', { method: 'POST', body: { escenario, paso_a_paso: false } }) }
    catch (e: any) { avisar('aviso', e.message) }
  }
  const pantalla = () => { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.().catch(() => {}) }
  const salir = () => { if (document.fullscreenElement) document.exitFullscreen(); location.hash = '#/resumen' }

  // Etapa actual y foco de la topología
  const fuente: Demo | null = rep ? rep.demo : demo
  let actual = -1
  if (rep) actual = rep.i
  else if (fuente) {
    ETAPAS.forEach((e, i) => { const s = estadoEtapa(fuente, e); if (s === 'curso' || s === 'ok' || s === 'fallo') actual = i })
    if (fuente.estado !== 'en_curso' && actual >= 0) actual = ETAPAS.length - 1
  }
  const foco = actual >= 0 && (rep || enCurso) ? ETAPAS[actual].foco : []
  const q = vivo.cuarentenas.find(x => x.target === 'lab-cliente')
  const k = est.datos?.indicadores

  // Cronología: pasos confirmados (con hora real) o, sin demostración, últimos eventos reales
  const crono = (fuente?.pasos ?? []).filter(p => p.fin_utc && p.estado !== 'omitido')
    .map(p => ({ t: p.fin_utc!, txt: p.titulo, ok: p.estado === 'ok' }))
  const cronoAlt = [...vivo.historial.slice(0, 3).flatMap(h => [{ t: h.started_utc, txt: `Cuarentena de ${h.target}`, ok: false },
    ...(h.ended_utc ? [{ t: h.ended_utc, txt: 'Conectividad restaurada', ok: true }] : [])])].sort((a, b) => b.t.localeCompare(a.t)).slice(0, 6).reverse()

  return (
    <div className="expo">
      <header className="expo-cab">
        <Logo size={38} claro />
        <div><strong>CENTINELA</strong><span>Modo exposición · Plataforma de seguridad y administración SDN</span></div>
        <div className="expo-modo">
          {rep ? <span className="expo-chip aviso"><History size={16} />REPRODUCCIÓN EXPLICATIVA · demostración real de las {hora(rep.demo.inicio_utc)}</span>
            : <span className={`expo-chip ${vivo.conexion === 'conectado' ? 'ok' : 'aviso'}`}><span className="expo-punto" />EN VIVO{vivo.conexion !== 'conectado' && ' · reconectando'}</span>}
        </div>
        <div className="expo-hora"><strong>{hora(new Date(Date.now() + vivo.desfaseMs))}</strong><span>{fechaLarga(new Date(Date.now() + vivo.desfaseMs))}</span></div>
        <div className="expo-ctrl">
          <button className="btn" disabled={!admin || enCurso || !!q} onClick={() => iniciar('completa')} title="Demostración completa real"><PlayCircle size={17} />Demostración</button>
          <button className="btn" disabled={!admin || enCurso} onClick={() => iniciar('info')} title="Evento informativo benigno">Informativo</button>
          <button className="btn" disabled={!admin || enCurso} onClick={() => iniciar('advertencia')} title="Advertencia benigna">Advertencia</button>
          <button className="btn" disabled={!ultimaRegistrada || enCurso} onClick={() => { setVerResultados(false); setRep({ demo: ultimaRegistrada!, i: 0, auto: true }) }}
            title="Recorre una demostración ya registrada a ritmo de clase"><History size={16} />Explicar</button>
          <button className="btn icono-btn" onClick={pantalla} title="Pantalla completa">{completa ? <Minimize2 size={17} /> : <Maximize2 size={17} />}</button>
          <button className="btn icono-btn" onClick={salir} title="Salir del modo exposición"><LogOut size={17} /></button>
        </div>
      </header>

      <section className="expo-kpis">
        <div className="expo-kpi"><Monitor size={20} /><div><strong>{k ? `${k.dispositivos.valor}/${k.dispositivos.total}` : '—'}</strong><span>equipos disponibles</span></div></div>
        <div className="expo-kpi"><ShieldAlert size={20} /><div><strong>{k?.alertas.valor ?? '—'}</strong><span>alertas · última hora</span></div></div>
        <div className={`expo-kpi ${q ? 'peligro' : ''}`}><Lock size={20} /><div><strong>{vivo.cuarentenas.length}</strong>
          <span>{q ? `cuarentena activa · ${Math.ceil(restante(q, vivo))} s` : 'cuarentenas activas'}</span></div></div>
        <div className="expo-kpi"><Timer size={20} /><div><strong>{k?.respuesta.valor != null ? `${Math.round(k.respuesta.valor)} ms` : '—'}</strong><span title="tiempo medio entre la detección y la aplicación de la política">respuesta media detección→política</span></div></div>
      </section>

      <main className="expo-main">
        <div className="expo-topo"><Isometrica datos={topo.datos} resaltar={foco} reproduccion={!!rep} compacto={false} grande /></div>
        <aside className="expo-lateral">
          <h2>{rep ? 'Explicación paso a paso' : enCurso ? 'Demostración en curso' : 'Cómo responde CENTINELA'}</h2>
          <ol className="expo-etapas">
            {ETAPAS.map((e, i) => {
              const s = rep ? (i < rep.i ? 'ok' : i === rep.i ? 'curso' : 'pendiente') : estadoEtapa(fuente, e)
              const det = rep || fuente ? [...(fuente?.pasos ?? [])].reverse().find(p => e.pasos.includes(p.id) && p.detalle)?.detalle : undefined
              return (
                <li key={e.n} className={`expo-etapa ${s} ${i === actual ? 'actual' : ''}`}>
                  <span className="n">{s === 'ok' ? <CheckCircle2 size={20} /> : s === 'fallo' ? <XCircle size={20} /> : e.n}</span>
                  <div><h3>{e.t}</h3>{i === actual ? <><p>{e.d}</p>{det && <p className="expo-det">{det}</p>}<p className="expo-resp">Responsable: {e.responsable}</p></> : null}</div>
                </li>)
            })}
          </ol>
          {rep && (
            <div className="expo-rep">
              <button className="btn" onClick={() => setRep(r => r && { ...r, i: Math.max(0, r.i - 1), auto: false })}><ChevronLeft size={16} />Anterior</button>
              <button className="btn" onClick={() => setRep(r => r && { ...r, auto: !r.auto })}>{rep.auto ? <><Pause size={15} />Pausa</> : <><Play size={15} />Auto</>}</button>
              <button className="btn" onClick={() => setRep(r => r && { ...r, i: Math.min(ETAPAS.length - 1, r.i + 1), auto: false })}>Siguiente<ChevronRight size={16} /></button>
              <button className="btn primario" onClick={() => setRep(null)}>Volver a EN VIVO</button>
            </div>)}
        </aside>
      </main>

      <footer className="expo-crono">
        <span className="expo-crono-tit"><Clock size={16} />Cronología</span>
        {(crono.length ? crono : cronoAlt).length === 0 ? <span className="tenue">Sin acontecimientos todavía: pulse «Demostración».</span>
          : (crono.length ? crono : cronoAlt).map((c, i) => (
            <span key={i} className={`expo-hito ${c.ok ? 'ok' : 'peligro'}`}><b>{hora(c.t)}</b>{c.txt}</span>))}
      </footer>

      {verResultados && demo && !rep && demo.estado !== 'en_curso' && <Resultados demo={demo} onCerrar={() => setVerResultados(false)}
        onRepetir={() => iniciar(demo.escenario)} onExplicar={() => { setVerResultados(false); setRep({ demo, i: 0, auto: true }) }} admin={admin} />}
    </div>
  )
}

function Resultados({ demo, onCerrar, onRepetir, onExplicar, admin }: { demo: Demo; onCerrar: () => void; onRepetir: () => void; onExplicar: () => void; admin: boolean }) {
  const t = demo.tiempos ?? {}
  const paso = (id: string) => demo.pasos.find(p => p.id === id)
  const okN = demo.pasos.filter(p => p.estado === 'ok').length
  const adminOk = paso('aislamiento')?.datos?.admin
  const portalOk = paso('recuperacion')?.estado === 'ok'
  const tarjetas: [string, string, string?][] = t.deteccion_ms !== undefined ? [
    ['Detección', ms(t.deteccion_ms), 'paquete → alerta registrada'],
    ['Procesamiento', ms(t.procesamiento_ms), 'decisión de la política'],
    ['Aplicación OpenFlow', ms(t.aplicacion_openflow_ms), 'confirmada por barrera'],
    ['Respuesta total', ms(t.orden_a_politica_ms), 'orden → cliente aislado'],
    ['Duración efectiva', ms(t.duracion_efectiva_politica_ms), `configurada ${t.duracion_configurada_s} s`],
    ['Recuperación', ms(t.recuperacion_efectiva_ms), 'fin → portal accesible'],
  ] : []
  return (<>
    <div className="velo" onClick={onCerrar} />
    <div className="expo-resultados" role="dialog" aria-label="Resultados de la demostración">
      <div className="expo-res-cab">
        {demo.estado === 'completada' ? <CheckCircle2 size={34} color="#27815B" /> : <XCircle size={34} color="#C73E3E" />}
        <div><h2>{demo.estado === 'completada' ? 'Demostración completada' : `Demostración ${demo.estado}`}</h2>
          <p>{demo.resultado} · {hora(demo.inicio_utc)}–{hora(demo.fin_utc)} · valores medidos en el laboratorio</p></div>
      </div>
      {tarjetas.length > 0 && <div className="expo-res-grid">{tarjetas.map(([a, b, c]) => <div key={a} className="expo-res-dato"><span>{a}</span><strong>{b}</strong><small>{c}</small></div>)}</div>}
      <div className="expo-res-estados">
        {adminOk !== undefined && <span className={`insignia ${adminOk ? 'ok' : 'peligro'}`}>Administración {adminOk ? 'disponible durante toda la cuarentena' : 'no disponible'}</span>}
        {paso('recuperacion') && <span className={`insignia ${portalOk ? 'ok' : 'peligro'}`}>Portal académico {portalOk ? 'disponible al finalizar' : 'sin recuperar'}</span>}
        <span className={`insignia ${okN === demo.pasos.length ? 'ok' : 'aviso'}`}>{okN}/{demo.pasos.length} comprobaciones superadas</span>
        {t.sondeos_monitor && <span className="insignia neutro">{t.sondeos_monitor} sondeos del monitor independiente</span>}
      </div>
      <div className="expo-res-pie">
        <button className="btn grande" onClick={onExplicar}><History size={18} />Explicar paso a paso</button>
        <button className="btn grande" disabled={!admin} onClick={onRepetir}><RotateCcw size={18} />Repetir demostración</button>
        <a className="btn grande" href="#/resumen"><LayoutDashboard size={18} />Volver al dashboard</a>
        <button className="btn grande primario" onClick={onCerrar}>Cerrar</button>
      </div>
    </div>
  </>)
}
