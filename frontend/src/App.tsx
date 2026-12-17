import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Activity, BarChart3, Bell, ClipboardList, FileDown, LayoutDashboard, Lock, LogOut, Network, PanelLeftClose,
  PanelLeftOpen, PlayCircle, Presentation, Server, ShieldAlert, Wifi, WifiOff } from 'lucide-react'
import { api, ApiError, setCsrf, type Sesion } from './api'
import { fechaLarga, hace, hora, ms } from './format'
import { useConexionVivo, useTic, VivoCtx, type Vivo } from './live'
import { Logo } from './components/Logo'
import { Avisos, Panel, useAvisar } from './components/ui'
import { Resumen } from './pages/Resumen'
import { TopologiaPagina } from './pages/TopologiaPagina'
import { Dispositivos } from './pages/Dispositivos'
import { Alertas } from './pages/Alertas'
import { Cuarentenas } from './pages/Cuarentenas'
import { Metricas } from './pages/Metricas'
import { Historial } from './pages/Historial'
import { Demostracion } from './pages/Demostracion'
import { Reportes, Imprimible } from './pages/Reportes'
import { Exposicion } from './pages/Exposicion'

export const RUTAS: { id: string; titulo: string; icono: ReactNode; contexto: string }[] = [
  { id: 'resumen', titulo: 'Resumen', icono: <LayoutDashboard size={18} />, contexto: 'Estado general del laboratorio' },
  { id: 'topologia', titulo: 'Topología', icono: <Network size={18} />, contexto: 'Red SDN en tiempo real' },
  { id: 'dispositivos', titulo: 'Dispositivos', icono: <Server size={18} />, contexto: 'Máquinas virtuales del laboratorio' },
  { id: 'alertas', titulo: 'Alertas', icono: <ShieldAlert size={18} />, contexto: 'Eventos detectados por Suricata' },
  { id: 'cuarentenas', titulo: 'Cuarentenas', icono: <Lock size={18} />, contexto: 'Aislamiento temporal OpenFlow' },
  { id: 'metricas', titulo: 'Métricas', icono: <BarChart3 size={18} />, contexto: 'Rendimiento y disponibilidad' },
  { id: 'historial', titulo: 'Historial', icono: <ClipboardList size={18} />, contexto: 'Eventos, auditoría y demostraciones' },
  { id: 'demo', titulo: 'Demostración', icono: <PlayCircle size={18} />, contexto: 'Escenarios paso a paso' },
  { id: 'exposicion', titulo: 'Modo exposición', icono: <Presentation size={18} />, contexto: 'Pantalla completa para proyectar' },
  { id: 'reportes', titulo: 'Reportes', icono: <FileDown size={18} />, contexto: 'Exportación de datos' },
]

const rutaActual = () => location.hash.replace(/^#\/?/, '').split('?')[0] || 'resumen'
export const irA = (r: string) => { location.hash = `#/${r}` }

export default function App() {
  const [sesion, setSesion] = useState<Sesion | null | undefined>(undefined)
  useEffect(() => {
    api<Sesion>('/auth/sesion').then(s => { setCsrf(s.csrf); setSesion(s) }).catch(() => setSesion(null))
    const f = () => setSesion(null)
    window.addEventListener('centinela:sin-sesion', f)
    return () => window.removeEventListener('centinela:sin-sesion', f)
  }, [])
  if (sesion === undefined) return <div className="cargando" style={{ height: '100%' }}><span className="giro" />Iniciando CENTINELA…</div>
  return <Avisos>{sesion ? <Aplicacion sesion={sesion} onSalir={() => setSesion(null)} /> : <Acceso onEntrar={s => { setCsrf(s.csrf); setSesion(s) }} />}</Avisos>
}

// ---------------------------------------------------------------- acceso
function Acceso({ onEntrar }: { onEntrar: (s: Sesion) => void }) {
  const [usuario, setUsuario] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const enviar = async (e: React.FormEvent) => {
    e.preventDefault(); setEnviando(true); setError('')
    try { onEntrar(await api<Sesion>('/auth/login', { method: 'POST', body: { usuario: usuario.trim(), password } })) }
    catch (err: any) { setError(err instanceof ApiError && err.status === 422 ? 'Revisa el usuario y la contraseña.' : err.message) }
    finally { setEnviando(false) }
  }
  return (
    <div className="acceso">
      <div className="acceso-marca">
        <div>
          <Logo size={64} claro />
          <h1>CENTINELA</h1>
          <p>Plataforma de seguridad y administración SDN. Supervisa la red experimental, las alertas de Suricata y las
            políticas OpenFlow del laboratorio en tiempo real.</p>
        </div>
        <svg className="acceso-red" width="100%" height="120" viewBox="0 0 400 120" aria-hidden="true">
          <g stroke="currentColor" strokeWidth="1.5" fill="none">
            <path d="M40 90 L200 30 L360 90 M200 30 L200 100" /><circle cx="40" cy="90" r="7" /><circle cx="360" cy="90" r="7" />
            <circle cx="200" cy="100" r="7" /><circle cx="200" cy="30" r="10" stroke="#D96028" strokeWidth="2.5" />
          </g>
        </svg>
        <small style={{ color: '#7d8379' }}>Laboratorio aislado · sin conexión a Internet · acceso local 127.0.0.1:8090</small>
      </div>
      <div className="acceso-form">
        <form onSubmit={enviar} noValidate>
          <div><h2 style={{ fontSize: 24 }}>Iniciar sesión</h2><p className="tenue" style={{ margin: '4px 0 0' }}>Acceso administrativo del laboratorio.</p></div>
          <label>Usuario<input className="campo" value={usuario} onChange={e => setUsuario(e.target.value)} autoComplete="username" autoFocus required /></label>
          <label>Contraseña<input className="campo" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required /></label>
          {error && <div className="error-caja" role="alert">{error}</div>}
          <button className="btn primario grande" disabled={enviando || !usuario || !password}>{enviando ? 'Verificando…' : 'Entrar'}</button>
          <p className="tenue" style={{ fontSize: 12.5, margin: 0 }}>Credenciales de demostración: <span className="mono">scripts/dashboard.sh credenciales</span> en el anfitrión.</p>
        </form>
      </div>
    </div>
  )
}

// ------------------------------------------------------------- aplicación
interface Notif { id: string; tipo: 'ok' | 'aviso' | 'peligro' | 'neutro'; texto: string; ts: number }

function Aplicacion({ sesion, onSalir }: { sesion: Sesion; onSalir: () => void }) {
  const [ruta, setRuta] = useState(rutaActual())
  const [plegado, setPlegado] = useState(localStorage.getItem('centinela.plegado') === '1')
  const vivo = useConexionVivo(true)
  const notifs = useNotificaciones(vivo)
  useEffect(() => {
    const f = () => setRuta(rutaActual())
    window.addEventListener('hashchange', f)
    const k = (e: KeyboardEvent) => {
      if (!e.altKey) return
      const i = Number(e.key)
      if (i >= 1 && i <= RUTAS.length) { e.preventDefault(); irA(RUTAS[i - 1].id) }
      if (e.key === '0') { e.preventDefault(); setPlegado(p => !p) }
    }
    window.addEventListener('keydown', k)
    return () => { window.removeEventListener('hashchange', f); window.removeEventListener('keydown', k) }
  }, [])
  useEffect(() => { localStorage.setItem('centinela.plegado', plegado ? '1' : '0') }, [plegado])
  const salir = async () => { try { await api('/auth/logout', { method: 'POST' }) } finally { onSalir() } }
  const imprimir = ruta.startsWith('imprimir')
  if (ruta === 'exposicion') return <VivoCtx.Provider value={vivo}><Exposicion sesion={sesion} /></VivoCtx.Provider>
  const info = RUTAS.find(r => r.id === ruta) ?? RUTAS[0]

  return (
    <VivoCtx.Provider value={vivo}>
      <div className={`app ${plegado ? 'plegado' : ''}`}>
        <aside className="lateral" aria-label="Menú principal">
          <div className="marca"><Logo size={30} claro />
            <div className="marca-texto"><strong>CENTINELA</strong><small>Plataforma de seguridad y administración SDN</small></div></div>
          <nav className="nav">
            {RUTAS.map((r, i) => (
              <a key={r.id} href={`#/${r.id}`} className={ruta === r.id ? 'activa' : ''} aria-current={ruta === r.id ? 'page' : undefined}
                title={`${r.titulo} (Alt+${i + 1})`}>
                {r.icono}<span className="nav-texto">{r.titulo}</span>
                {r.id === 'cuarentenas' && vivo.cuarentenas.length > 0 && <span className="contador nav-texto">{vivo.cuarentenas.length}</span>}
              </a>))}
          </nav>
          <div className="lateral-pie">
            <button className="btn-lateral" onClick={() => setPlegado(p => !p)} title="Plegar menú (Alt+0)">
              {plegado ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}<span className="lateral-pie-texto">Plegar menú</span></button>
            <button className="btn-lateral" onClick={salir} title="Cerrar sesión"><LogOut size={18} />
              <span className="lateral-pie-texto">{sesion.usuario} · salir</span></button>
          </div>
        </aside>
        <div className="principal">
          {!imprimir && <Superior titulo={info.titulo} contexto={info.contexto} vivo={vivo} notifs={notifs} sesion={sesion} />}
          <main className="contenido" id="contenido">
            {ruta === 'resumen' && <Resumen sesion={sesion} />}
            {ruta === 'topologia' && <TopologiaPagina />}
            {ruta === 'dispositivos' && <Dispositivos />}
            {ruta === 'alertas' && <Alertas />}
            {ruta === 'cuarentenas' && <Cuarentenas sesion={sesion} />}
            {ruta === 'metricas' && <Metricas />}
            {ruta === 'historial' && <Historial />}
            {ruta === 'demo' && <Demostracion sesion={sesion} />}
            {ruta === 'reportes' && <Reportes />}
            {imprimir && <Imprimible />}
          </main>
        </div>
      </div>
    </VivoCtx.Provider>
  )
}

function Superior({ titulo, contexto, vivo, notifs, sesion }: { titulo: string; contexto: string; vivo: Vivo; notifs: ReturnType<typeof useNotificaciones>; sesion: Sesion }) {
  useTic(1000)
  const [abierto, setAbierto] = useState(false)
  const ahora = new Date(Date.now() + vivo.desfaseMs)
  const con = vivo.conexion
  return (
    <header className="superior">
      <div><h1>{titulo}</h1><div className="contexto">{contexto}</div></div>
      <div className="derecha">
        {vivo.cuarentenas.length > 0 && <a href="#/cuarentenas" className="insignia peligro" style={{ textDecoration: 'none' }}><Lock size={13} />Cuarentena activa</a>}
        <span className="tenue num" style={{ fontSize: 13, textAlign: 'right', lineHeight: 1.25 }} title="Hora de Perú (UTC−5), sincronizada con el servidor">
          <strong style={{ color: 'var(--texto)', fontSize: 14 }}>{hora(ahora)}</strong><br />{fechaLarga(ahora)}</span>
        <span className="conexion" title={con === 'conectado' ? 'Actualización en tiempo real por WebSocket' : con === 'sondeo' ? 'WebSocket no disponible: consulta HTTP cada 3 s mientras se reconecta' : 'Reconectando…'}>
          {con === 'conectado' ? <><span className="punto ok" /><Wifi size={13} />En vivo</> : con === 'sondeo' ? <><span className="punto aviso" /><Activity size={13} />Sondeo HTTP</> : <><span className="punto neutro" /><WifiOff size={13} />Reconectando</>}
        </span>
        <span className="insignia neutro" title="Rol de la sesión">{sesion.rol === 'admin' ? 'Administrador' : 'Observador'}</span>
        <div className="campana">
          <button className="btn fantasma icono-btn" onClick={() => { setAbierto(a => !a); notifs.leer() }} aria-label="Centro de notificaciones" aria-expanded={abierto}>
            <Bell size={18} /></button>
          {notifs.noLeidas > 0 && <span className="marca-n">{notifs.noLeidas}</span>}
          {abierto && (
            <Panel titulo="Notificaciones" className="notificaciones" cuerpo={false} acciones={<button className="btn peq fantasma" onClick={() => setAbierto(false)}>Cerrar</button>}>
              {notifs.lista.length === 0 ? <div className="vacio">Sin notificaciones en esta sesión.</div> :
                <ul className="eventos">{notifs.lista.map(n => (
                  <li key={n.id}><span className={`ev-ico ${n.tipo}`}><Bell size={12} /></span>
                    <div className="ev-txt">{n.texto}<div className="ev-hora">{hora(n.ts)} · {hace(n.ts)}</div></div></li>))}</ul>}
            </Panel>)}
        </div>
      </div>
    </header>
  )
}

// Notificaciones derivadas de cambios REALES recibidos en vivo
function useNotificaciones(vivo: Vivo) {
  const [lista, setLista] = useState<Notif[]>([])
  const [noLeidas, setNoLeidas] = useState(0)
  const avisar = useAvisar()
  const prev = useRef<{ alertas: number | null; cuar: Set<string>; recup: string | null; demo: string | null }>({ alertas: null, cuar: new Set(), recup: null, demo: null })
  const push = useCallback((n: Omit<Notif, 'id' | 'ts'>, toast = true) => {
    setLista(l => [{ ...n, id: `${Date.now()}${Math.random()}`, ts: Date.now() }, ...l].slice(0, 40))
    setNoLeidas(x => x + 1)
    if (toast) avisar(n.tipo === 'neutro' ? 'info' : n.tipo, n.texto)
  }, [avisar])
  useEffect(() => {
    const p = prev.current
    if (vivo.alertasN !== null && p.alertas !== null && vivo.alertasN > p.alertas)
      push({ tipo: 'aviso', texto: `${vivo.alertasN - p.alertas} alerta(s) nueva(s) de Suricata procesadas` }, false)
    if (vivo.alertasN !== null) p.alertas = vivo.alertasN
    const ahora = new Set(vivo.cuarentenas.map(q => q.id))
    for (const q of vivo.cuarentenas) if (!p.cuar.has(q.id) && p.alertas !== null)
      push({ tipo: 'peligro', texto: `Cuarentena aplicada a ${q.target} durante ${q.duration_s} s` })
    for (const id of p.cuar) if (!ahora.has(id)) {
      const h = vivo.historial.find(x => x.id === id)
      push({ tipo: 'ok', texto: `Fin de la cuarentena de ${h?.target ?? 'lab-cliente'} (${h?.end_reason === 'manual' ? 'restauración manual' : 'expiración automática'})` })
    }
    p.cuar = ahora
    const r = vivo.ultimaRecuperacion
    if (r && r.cuarentena_id !== p.recup) { p.recup = r.cuarentena_id; push({ tipo: 'ok', texto: `Conectividad de ${r.objetivo} verificada ${ms(r.recuperacion_ms)} después del fin de la política` }) }
    const d = vivo.demo
    const firma = d ? `${d.id}:${d.estado}` : null
    if (d && firma !== p.demo && p.demo !== null && d.estado !== 'en_curso')
      push({ tipo: d.estado === 'completada' ? 'ok' : 'aviso', texto: `Demostración «${d.escenario}» ${d.estado}: ${d.resultado}` })
    p.demo = firma ?? p.demo ?? ''
  }, [vivo, push])
  return { lista, noLeidas, leer: () => setNoLeidas(0) }
}
