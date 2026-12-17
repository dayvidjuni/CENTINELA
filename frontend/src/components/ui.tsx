import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, CircleHelp, Info, Lock, ShieldAlert, WifiOff, X, XCircle } from 'lucide-react'

export function Panel({ titulo, acciones, children, className = '', cuerpo = true, icono, style }:
  { titulo?: ReactNode; acciones?: ReactNode; children: ReactNode; className?: string; cuerpo?: boolean; icono?: ReactNode; style?: React.CSSProperties }) {
  return (
    <section className={`panel ${className}`} style={style}>
      {titulo !== undefined && (
        <header className="panel-cab">{icono}<h2>{titulo}</h2>{acciones && <div className="acciones">{acciones}</div>}</header>
      )}
      {cuerpo ? <div className="panel-cuerpo">{children}</div> : children}
    </section>
  )
}

const ICONOS: Record<string, ReactNode> = {
  ok: <CheckCircle2 size={13} />, aviso: <AlertTriangle size={13} />, peligro: <ShieldAlert size={13} />,
  neutro: <CircleHelp size={13} />, primario: <Info size={13} />, cuarentena: <Lock size={13} />, sin: <WifiOff size={13} />,
}
// Insignia con icono + texto: el estado nunca depende solo del color
export function Insignia({ tipo = 'neutro', icono, children, title }: { tipo?: string; icono?: string; children: ReactNode; title?: string }) {
  return <span className={`insignia ${tipo}`} title={title}>{ICONOS[icono ?? tipo]}{children}</span>
}

export function Vacio({ icono, titulo, children }: { icono?: ReactNode; titulo: string; children?: ReactNode }) {
  return <div className="vacio">{icono ?? <Info size={26} />}<strong>{titulo}</strong>{children && <span>{children}</span>}</div>
}
export const Cargando = ({ texto = 'Cargando datos del laboratorio…' }: { texto?: string }) =>
  <div className="cargando" role="status"><span className="giro" />{texto}</div>
export const ErrorCaja = ({ mensaje }: { mensaje: string }) =>
  <div className="error-caja" role="alert"><XCircle size={18} /><div><strong>No se pudo cargar la información.</strong><br />{mensaje}</div></div>

export function Modal({ titulo, children, onCerrar, pie }: { titulo: string; children: ReactNode; onCerrar: () => void; pie: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onCerrar()
    window.addEventListener('keydown', k)
    ref.current?.querySelector<HTMLElement>('button.primario, button.peligro')?.focus()
    return () => window.removeEventListener('keydown', k)
  }, [onCerrar])
  return (<>
    <div className="velo" onClick={onCerrar} />
    <div className="modal" role="dialog" aria-modal="true" aria-label={titulo} ref={ref}>
      <div className="panel-cab"><h2>{titulo}</h2><div className="acciones"><button className="btn fantasma icono-btn" onClick={onCerrar} aria-label="Cerrar"><X size={16} /></button></div></div>
      <div className="cuerpo">{children}</div>
      <div className="pie">{pie}</div>
    </div>
  </>)
}

export function Cajon({ titulo, children, onCerrar, acciones }: { titulo: ReactNode; children: ReactNode; onCerrar: () => void; acciones?: ReactNode }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onCerrar()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onCerrar])
  return (<>
    <div className="velo" onClick={onCerrar} />
    <aside className="cajon" role="dialog" aria-modal="true">
      <div className="panel-cab"><h2>{titulo}</h2><div className="acciones">{acciones}<button className="btn fantasma icono-btn" onClick={onCerrar} aria-label="Cerrar panel"><X size={16} /></button></div></div>
      <div className="cajon-cuerpo">{children}</div>
    </aside>
  </>)
}

// ------------------------------------------------------------ notificaciones
export interface Aviso { id: number; tipo: 'ok' | 'aviso' | 'peligro' | 'info'; texto: string }
const AvisosCtx = createContext<(tipo: Aviso['tipo'], texto: string) => void>(() => {})
export const useAvisar = () => useContext(AvisosCtx)
export function Avisos({ children }: { children: ReactNode }) {
  const [lista, setLista] = useState<Aviso[]>([])
  const avisar = useCallback((tipo: Aviso['tipo'], texto: string) => {
    const id = Date.now() + Math.random()
    setLista(l => [...l.slice(-3), { id, tipo, texto }])
    window.setTimeout(() => setLista(l => l.filter(a => a.id !== id)), 5500)
  }, [])
  return (
    <AvisosCtx.Provider value={avisar}>
      {children}
      <div className="toasts" aria-live="polite">
        {lista.map(a => (
          <div key={a.id} className={`toast ${a.tipo}`}>
            {a.tipo === 'ok' ? <CheckCircle2 size={18} /> : a.tipo === 'peligro' ? <ShieldAlert size={18} /> : a.tipo === 'aviso' ? <AlertTriangle size={18} /> : <Info size={18} />}
            <span>{a.texto}</span>
          </div>))}
      </div>
    </AvisosCtx.Provider>
  )
}

// ------------------------------------------------- cuenta regresiva circular
export function CuentaCircular({ restante, total, size = 120, grosor = 9 }: { restante: number; total: number; size?: number; grosor?: number }) {
  const r = (size - grosor) / 2, c = 2 * Math.PI * r
  const frac = total > 0 ? Math.min(1, Math.max(0, restante / total)) : 0
  return (
    <div className="cuenta" style={{ width: size, height: size }} role="timer" aria-label={`Quedan ${Math.ceil(restante)} segundos`}>
      <svg width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#f1d6d6" strokeWidth={grosor} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#C73E3E" strokeWidth={grosor} strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - frac)} style={{ transition: 'stroke-dashoffset 1s linear' }} />
      </svg>
      <div className="cifra"><strong style={{ fontSize: size > 150 ? 44 : undefined }}>{Math.ceil(restante)}</strong><span className="tenue" style={{ fontSize: 12 }}>segundos</span></div>
    </div>
  )
}
