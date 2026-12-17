// Topología ISOMÉTRICA 2.5D de CENTINELA: ilustraciones vectoriales originales (SVG + React).
// Proyección: pantalla = ((x − y)·cos30°, (x + y)·sen30° − z). Las 3 VMs son plataformas que
// contienen sus servicios. Las partículas dependen EXCLUSIVAMENTE de las tasas reales de los
// contadores OpenFlow (dirección: rx = hacia el switch, tx = desde el switch); sin tráfico, quietas.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Expand, Focus, Minus, Plus } from 'lucide-react'
import { restante, useTic, useVivo } from '../live'
import { tasaPaq } from '../format'
import { CAPAS, type Seleccion } from './Topologia'

const C = 0.866, S = 0.5
type P3 = [number, number, number]
const iso = ([x, y, z]: P3): [number, number] => [(x - y) * C, (x + y) * S - z]
const pts = (ps: P3[]) => ps.map(p => iso(p).map(v => v.toFixed(1)).join(',')).join(' ')

// Paletas de caras (superior, izquierda = cara y+d, derecha = cara x+w)
const BLANCO = ['#FFFFFF', '#ECEDE8', '#DADCD5']
const GRAFITO = ['#454A46', '#2E322F', '#232624']
const NARANJA = ['#E57A45', '#C9541F', '#A9461A']
const ROJO = ['#E46B6B', '#C73E3E', '#A63232']

function Caja({ x, y, z = 0, w, d, h, c = BLANCO, borde = 'rgba(36,38,34,.18)', children }:
  { x: number; y: number; z?: number; w: number; d: number; h: number; c?: string[]; borde?: string; children?: ReactNode }) {
  const t = z + h
  return (
    <g>
      <polygon points={pts([[x, y + d, z], [x + w, y + d, z], [x + w, y + d, t], [x, y + d, t]])} fill={c[1]} stroke={borde} strokeWidth={0.6} />
      <polygon points={pts([[x + w, y, z], [x + w, y + d, z], [x + w, y + d, t], [x + w, y, t]])} fill={c[2]} stroke={borde} strokeWidth={0.6} />
      <polygon points={pts([[x, y, t], [x + w, y, t], [x + w, y + d, t], [x, y + d, t]])} fill={c[0]} stroke={borde} strokeWidth={0.6} />
      {children}
    </g>
  )
}
// Punto (LED) sobre una cara
const Led = ({ p, color, r = 2.6, vivo = false, clase = '' }: { p: P3; color: string; r?: number; vivo?: boolean; clase?: string }) => {
  const [sx, sy] = iso(p)
  return <circle cx={sx} cy={sy} r={r} fill={color} className={`iso-led ${vivo ? 'iso-led-vivo' : ''} ${clase}`} />
}
// Sombra suave proyectada en el suelo
const Sombra = ({ x, y, w, d }: { x: number; y: number; w: number; d: number }) =>
  <polygon points={pts([[x + 8, y + 10, 0], [x + w + 14, y + 10, 0], [x + w + 14, y + d + 16, 0], [x + 8, y + d + 16, 0]])} fill="#242622" opacity={0.1} filter="url(#iso-desenfoque)" />

// ------------------------------------------------------------ dispositivos
function Torre({ x, y, estado }: { x: number; y: number; estado: string }) {   // Lab-Centinela: servidor central
  const ok = estado === 'active' || estado === 'disponible'
  return (<g>
    <Sombra x={x} y={y} w={62} d={62} />
    <Caja x={x} y={y} z={8} w={62} d={62} h={138} c={GRAFITO} />
    {[0, 1, 2, 3, 4, 5].map(i => (
      <polygon key={i} points={pts([[x + 6, y + 62, 30 + i * 18], [x + 56, y + 62, 30 + i * 18], [x + 56, y + 62, 42 + i * 18], [x + 6, y + 62, 42 + i * 18]])} fill="#3A3F3B" stroke="#1D201E" strokeWidth={0.5} />))}
    {[0, 1, 2, 3, 4, 5].map(i => <Led key={i} p={[x + 50, y + 62, 36 + i * 18]} color={ok ? (i % 2 ? '#D96028' : '#4FC08D') : '#6B706A'} r={1.9} vivo={ok && i % 2 === 0} />)}
    <polygon points={pts([[x + 62, y + 10, 128], [x + 62, y + 52, 128], [x + 62, y + 52, 136], [x + 62, y + 10, 136]])} fill="#D96028" opacity={0.9} />
  </g>)
}
function Rack({ x, y, estado, bloqueado }: { x: number; y: number; estado: string; bloqueado?: boolean }) {      // Lab-Victima
  const ok = estado === 'active' || estado === 'disponible'
  return (<g>
    <Sombra x={x} y={y} w={76} d={70} />
    <Caja x={x} y={y} z={8} w={76} d={70} h={160} c={GRAFITO} />
    {Array.from({ length: 8 }, (_, i) => {
      const z = 20 + i * 18
      return (<g key={i}>
        <polygon points={pts([[x + 5, y + 70, z], [x + 71, y + 70, z], [x + 71, y + 70, z + 14], [x + 5, y + 70, z + 14]])} fill={i === 5 || i === 6 ? '#F1F1EC' : '#3A3F3B'} stroke="#1D201E" strokeWidth={0.5} />
        <Led p={[x + 64, y + 70, z + 7]} color={ok ? '#4FC08D' : '#6B706A'} r={1.7} vivo={ok && !bloqueado && i % 3 === 0} />
        <Led p={[x + 58, y + 70, z + 7]} color={ok ? '#D96028' : '#6B706A'} r={1.4} vivo={ok && i % 4 === 1} />
      </g>)
    })}
  </g>)
}
function Cilindro({ x, y, r = 30, h = 62, estado }: { x: number; y: number; r?: number; h?: number; estado: string }) {  // MySQL
  const ok = estado === 'active'
  const [cx, cy] = iso([x, y, 8])
  const rx = r * 1.22, ry = r * 0.7
  return (<g>
    <ellipse cx={cx + 10} cy={cy + 8} rx={rx + 8} ry={ry + 4} fill="#242622" opacity={0.1} filter="url(#iso-desenfoque)" />
    <path d={`M${cx - rx},${cy} L${cx - rx},${cy - h} A${rx},${ry} 0 0 1 ${cx + rx},${cy - h} L${cx + rx},${cy} A${rx},${ry} 0 0 1 ${cx - rx},${cy} Z`} fill="url(#iso-cilindro)" stroke="rgba(36,38,34,.25)" strokeWidth={0.7} />
    {[0.33, 0.66].map(f => <path key={f} d={`M${cx - rx},${cy - h * f} A${rx},${ry} 0 0 0 ${cx + rx},${cy - h * f}`} fill="none" stroke="#C9CCC4" strokeWidth={1.2} />)}
    <ellipse cx={cx} cy={cy - h} rx={rx} ry={ry} fill="#FFFFFF" stroke="rgba(36,38,34,.25)" strokeWidth={0.7} />
    <ellipse cx={cx} cy={cy - h} rx={rx * 0.55} ry={ry * 0.55} fill="none" stroke="#D96028" strokeWidth={1.4} opacity={0.7} />
    <circle cx={cx + rx * 0.55} cy={cy - h * 0.2} r={2.3} fill={ok ? '#4FC08D' : '#6B706A'} className={ok ? 'iso-led iso-led-vivo' : 'iso-led'} />
  </g>)
}
function Switch({ x, y, puertos }: { x: number; y: number; puertos: { activo: boolean; bloqueado: boolean; vel: number }[] }) {  // Open vSwitch
  return (<g>
    <Sombra x={x} y={y} w={150} d={44} />
    <Caja x={x} y={y} z={8} w={150} d={44} h={24} c={BLANCO}>
      {Array.from({ length: 8 }, (_, i) => {
        const px = x + 12 + i * 16
        const p = puertos[i]
        return (<g key={i}>
          <polygon points={pts([[px, y + 44, 13], [px + 11, y + 44, 13], [px + 11, y + 44, 22], [px, y + 44, 22]])} fill="#2E322F" />
          <Led p={[px + 5.5, y + 44, 27]} r={1.8} color={p?.bloqueado ? '#C73E3E' : p?.activo ? '#4FC08D' : p ? '#3E8C67' : '#B9BDB4'}
            vivo={!!p?.activo && !p?.bloqueado} clase={p?.activo ? `iso-led-${Math.min(3, Math.max(1, Math.round(p.vel)))}` : ''} />
        </g>)
      })}
      <polygon points={pts([[x + 6, y + 6, 32], [x + 60, y + 6, 32], [x + 60, y + 18, 32], [x + 6, y + 18, 32]])} fill="#D96028" opacity={0.85} />
    </Caja>
  </g>)
}
function Modulo({ x, y, w = 56, d = 52, h = 46, icono, estado }: { x: number; y: number; w?: number; d?: number; h?: number; icono: 'control' | 'sensor' | 'procesador'; estado: string }) {
  const ok = estado === 'active'
  const [cx, cy] = iso([x + w / 2, y + d / 2, 8 + h])
  return (<g>
    <Sombra x={x} y={y} w={w} d={d} />
    <Caja x={x} y={y} z={8} w={w} d={d} h={h} c={BLANCO} />
    <g transform={`translate(${cx},${cy}) scale(1,0.58) rotate(45)`}>
      {icono === 'control' && <g stroke="#2E322F" strokeWidth={2.4} fill="none"><circle r={8} /><path d="M0 -15V-10M0 10V15M-15 0H-10M10 0H15M-11 -11L-7 -7M7 7L11 11M11 -11L7 -7M-7 7L-11 11" /></g>}
      {icono === 'sensor' && <g fill="none" stroke="#2E322F" strokeWidth={2.4}><path d="M-15 0C-9 -9 9 -9 15 0C9 9 -9 9 -15 0Z" /><circle r={4.5} fill="#D96028" stroke="none" /></g>}
      {icono === 'procesador' && <g stroke="#2E322F" strokeWidth={2.4} fill="none"><path d="M-12 -8H12M-12 0H5M-12 8H0" /><path d="M6 4L11 8L6 12" /></g>}
    </g>
    <Led p={[x + w - 8, y + d, 8 + h - 9]} color={ok ? '#4FC08D' : '#C73E3E'} vivo={ok} />
  </g>)
}
function Puesto({ x, y, cuarentena, estado }: { x: number; y: number; cuarentena: boolean; estado: string }) {   // Lab-Cliente
  const ok = estado === 'disponible' || estado === 'cuarentena'
  const pantalla = cuarentena ? '#F3C9C9' : ok ? '#2F3833' : '#6B706A'
  return (<g>
    <Sombra x={x} y={y} w={120} d={64} />
    <Caja x={x} y={y} z={8} w={120} d={64} h={36} c={BLANCO} />{/* escritorio */}
    <Caja x={x + 96} y={y + 8} z={44} w={18} d={42} h={70} c={GRAFITO}>
      <Led p={[x + 105, y + 50, 102]} color={cuarentena ? '#C73E3E' : '#4FC08D'} vivo={ok && !cuarentena} />
    </Caja>
    <Caja x={x + 30} y={y + 16} z={44} w={10} d={10} h={16} c={GRAFITO} />{/* pie del monitor */}
    <Caja x={x + 20} y={y + 4} z={60} w={8} d={64} h={46} c={GRAFITO}>
      <polygon points={pts([[x + 28, y + 9, 65], [x + 28, y + 63, 65], [x + 28, y + 63, 101], [x + 28, y + 9, 101]])} fill={pantalla} />
      {!cuarentena && ok && [0, 1, 2].map(i => (
        <polygon key={i} points={pts([[x + 28.5, y + 15, 92 - i * 9], [x + 28.5, y + 44 - i * 6, 92 - i * 9], [x + 28.5, y + 44 - i * 6, 95 - i * 9], [x + 28.5, y + 15, 95 - i * 9]])} fill={i === 0 ? '#D96028' : '#8FA197'} />))}
    </Caja>
    <Caja x={x + 44} y={y + 22} z={44} w={34} d={20} h={2.5} c={['#F1F1EC', '#D6D8D1', '#C7CAC2']} />{/* teclado */}
  </g>)
}
function Estacion({ x, y }: { x: number; y: number }) {       // anfitrión KVM: estación de trabajo
  return (<g>
    <Sombra x={x} y={y} w={140} d={70} />
    <Caja x={x} y={y} z={0} w={140} d={70} h={34} c={['#E7E8E3', '#D3D5CE', '#C3C6BE']} />
    <Caja x={x + 12} y={y + 8} z={34} w={30} d={54} h={60} c={GRAFITO}>
      <Led p={[x + 27, y + 62, 84]} color="#4FC08D" vivo />
    </Caja>
    <Caja x={x + 60} y={y + 4} z={34} w={8} d={62} h={44} c={GRAFITO}>
      <polygon points={pts([[x + 68, y + 9, 39], [x + 68, y + 61, 39], [x + 68, y + 61, 74], [x + 68, y + 9, 74]])} fill="#2F3833" />
      <polygon points={pts([[x + 68.5, y + 14, 66], [x + 68.5, y + 40, 66], [x + 68.5, y + 40, 69], [x + 68.5, y + 14, 69]])} fill="#D96028" />
    </Caja>
  </g>)
}
function Plataforma({ x, y, w, d, estado, sel }: { x: number; y: number; w: number; d: number; estado: string; sel: boolean }) {
  const col = estado === 'cuarentena' ? '#C73E3E' : estado === 'disponible' ? '#27815B' : '#A3A7A0'
  return (<g>
    <polygon points={pts([[x + 10, y + 12, 0], [x + w + 18, y + 12, 0], [x + w + 18, y + d + 20, 0], [x + 10, y + d + 20, 0]])} fill="#242622" opacity={0.07} filter="url(#iso-desenfoque)" />
    <Caja x={x} y={y} z={0} w={w} d={d} h={8} c={estado === 'cuarentena' ? ['#FCEDED', '#F0D2D2', '#E5BFBF'] : ['#FBFBF8', '#E4E6E0', '#D4D7CF']} />
    <polygon points={pts([[x, y, 8], [x + w, y, 8], [x + w, y + d, 8], [x, y + d, 8]])} fill="none" stroke={col} strokeWidth={sel ? 3 : 2}
      strokeDasharray={estado === 'sin_conexion' || estado === 'desconocido' ? '6 5' : undefined} />
  </g>)
}

// ------------------------------------------------------------- escena
interface Enlace { id: string; capa: string; ruta: P3[]; color: string; datos?: any; dirA?: number; dirB?: number; bloqueado?: boolean; discont?: string }
const ESCENA = {
  anfitrion: { x: -270, y: -310 },
  centinela: { x: 0, y: 0, w: 380, d: 260 },
  victima: { x: 540, y: 30, w: 240, d: 210 },
  cliente: { x: -50, y: 350, w: 180, d: 130 },
}
const VB = { x: -480, y: -430, w: 1190, h: 1050 }

export function Isometrica({ datos, onSeleccion, resaltar = [], compacto = false, reproduccion = false, grande = false }:
  { datos: any; onSeleccion?: (s: Seleccion | null) => void; resaltar?: string[]; compacto?: boolean; reproduccion?: boolean; grande?: boolean }) {
  const fs = grande ? 1.32 : 1.12   // escala de rótulos y etiquetas (mayor en el modo exposición)
  const vivo = useVivo()
  useTic(1000)
  const marco = useRef<HTMLDivElement>(null)
  const capaPart = useRef<SVGGElement>(null)
  const rutas = useRef<Record<string, SVGPolylineElement | null>>({})
  const tasas = useRef<Record<string, { a: number; b: number; bloqueado: boolean }>>({})
  const [vista, setVista] = useState({ k: 1, tx: 0, ty: 0 })
  const [capas, setCapas] = useState<Record<string, boolean>>({ experimental: true, control: true, monitorizacion: true, administracion: !compacto })
  const [sel, setSel] = useState<string | null>(null)
  const [recupera, setRecupera] = useState(false)
  const reducido = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, [])
  const prevCuar = useRef(false)

  const nodo = (id: string) => datos?.nodos?.find((n: any) => n.id === id)
  const enlace = (id: string) => datos?.enlaces?.find((e: any) => e.id === id)
  const svc = (id: string) => nodo(id)?.estado ?? 'desconocido'
  const qCli = vivo.cuarentenas.find(q => q.target === 'lab-cliente')
  const estVM = (id: string) => (vivo.cuarentenas.some(q => q.target === id) ? 'cuarentena' : nodo(id)?.estado ?? 'desconocido')

  // Transición de recuperación al terminar una cuarentena
  useEffect(() => {
    const ahora = !!qCli
    if (prevCuar.current && !ahora) { setRecupera(true); window.setTimeout(() => setRecupera(false), 4000) }
    prevCuar.current = ahora
  }, [qCli])

  const eCli = enlace('exp-lab-cliente'), eVic = enlace('exp-lab-victima'), eMon = enlace('mon')
  const st = (e: any) => e?.stats ?? {}
  const E = ESCENA
  const enlaces: Enlace[] = [
    { id: 'exp-lab-cliente', capa: 'experimental', color: '#D96028', datos: eCli, bloqueado: !!qCli,
      ruta: [[E.cliente.x + 120, E.cliente.y + 40, 9], [E.cliente.x + 120, 300, 9], [120, 300, 9], [120, 224, 9]],
      dirA: st(eCli).rx_pps ?? 0, dirB: st(eCli).tx_pps ?? 0 },
    { id: 'exp-lab-victima', capa: 'experimental', color: '#D96028', datos: eVic,
      ruta: [[E.victima.x + 30, 150, 9], [330, 150, 9], [330, 202, 9], [230, 202, 9]],
      dirA: st(eVic).rx_pps ?? 0, dirB: st(eVic).tx_pps ?? 0 },
    { id: 'mon', capa: 'monitorizacion', color: '#D69A27', datos: eMon, ruta: [[230, 192, 22], [278, 192, 22], [278, 166, 22]], dirA: eMon?.pps ?? 0, dirB: 0, discont: '7 5' },
    { id: 'eve', capa: 'monitorizacion', color: '#D69A27', datos: enlace('eve'), ruta: [[278, 118, 26], [278, 72, 26]], discont: '7 5' },
    { id: 'api-q', capa: 'control', color: '#4F5B55', datos: enlace('api-q'), ruta: [[250, 52, 26], [196, 52, 26]], discont: '2 4' },
    { id: 'ctl', capa: 'control', color: '#4F5B55', datos: enlace('ctl'), ruta: [[168, 80, 22], [168, 180, 22]], discont: '2 4' },
    { id: 'mgmt-lab-centinela', capa: 'administracion', color: '#9EA39A', datos: enlace('mgmt-lab-centinela'), ruta: [[E.anfitrion.x + 140, E.anfitrion.y + 35, 2], [-30, -30, 2], [-30, 30, 2], [0, 30, 2]], discont: '3 5' },
    { id: 'mgmt-lab-victima', capa: 'administracion', color: '#9EA39A', datos: enlace('mgmt-lab-victima'), ruta: [[E.anfitrion.x + 140, E.anfitrion.y + 15, 2], [E.victima.x + 140, E.anfitrion.y + 15, 2], [E.victima.x + 140, E.victima.y, 2]], discont: '3 5' },
    { id: 'mgmt-lab-cliente', capa: 'administracion', color: '#9EA39A', datos: enlace('mgmt-lab-cliente'), ruta: [[E.anfitrion.x + 20, E.anfitrion.y + 70, 2], [E.anfitrion.x + 20, E.cliente.y + 60, 2], [E.cliente.x, E.cliente.y + 60, 2]], discont: '3 5' },
  ]
  for (const e of enlaces) tasas.current[e.id] = { a: e.dirA ?? 0, b: e.dirB ?? 0, bloqueado: !!e.bloqueado }

  // ------------------------------------------------- motor de partículas
  useEffect(() => {
    if (reducido) return
    const capa = capaPart.current!
    type Part = { el: SVGCircleElement; ruta: SVGPolylineElement; s: number; len: number; dir: 1 | -1 }
    let parts: Part[] = []
    const acum: Record<string, [number, number]> = {}
    let raf = 0, last = performance.now()
    const VEL = 95
    const tic = (t: number) => {
      const dt = Math.min(0.1, (t - last) / 1000); last = t
      for (const [id, r] of Object.entries(tasas.current)) {
        const ruta = rutas.current[id]
        if (!ruta || r.bloqueado || ruta.closest('[data-oculta="1"]')) continue
        const len = ruta.getTotalLength()
        acum[id] ??= [0, 0]
        ;([['a', 0, 1], ['b', 1, -1]] as const).forEach(([k, i, dir]) => {
          const pps = r[k]
          if (pps <= 0.05) return
          acum[id][i] += dt * Math.min(7, 0.7 + 2.4 * Math.log10(1 + pps))   // partículas/s ∝ log(tráfico)
          while (acum[id][i] >= 1) {
            acum[id][i] -= 1
            const el = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
            el.setAttribute('r', id.startsWith('exp') ? '4' : '3')
            el.setAttribute('class', `iso-particula ${id.startsWith('exp') ? (dir === 1 ? 'p-sube' : 'p-baja') : 'p-mon'}`)
            capa.appendChild(el)
            parts.push({ el, ruta, s: 0, len, dir })
          }
        })
      }
      parts = parts.filter(p => {
        p.s += VEL * dt
        if (p.s >= p.len) { p.el.remove(); return false }
        const q = p.ruta.getPointAtLength(p.dir === 1 ? p.s : p.len - p.s)
        p.el.setAttribute('cx', q.x.toFixed(1)); p.el.setAttribute('cy', q.y.toFixed(1))
        return true
      })
      raf = requestAnimationFrame(tic)
    }
    raf = requestAnimationFrame(tic)
    return () => { cancelAnimationFrame(raf); parts.forEach(p => p.el.remove()) }
  }, [reducido])

  // ------------------------------------------------- zoom y desplazamiento
  const arrastre = useRef<{ x: number; y: number; tx: number; ty: number } | null>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const escalaPx = () => { const r = svgRef.current!.getBoundingClientRect(); return Math.max(VB.w / r.width, VB.h / r.height) }
  const rueda = useCallback((e: WheelEvent) => {
    e.preventDefault()
    setVista(v => ({ ...v, k: Math.min(3, Math.max(0.6, v.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12))) }))
  }, [])
  useEffect(() => {
    const s = svgRef.current!
    s.addEventListener('wheel', rueda, { passive: false })
    return () => s.removeEventListener('wheel', rueda)
  }, [rueda])
  const pantalla = () => { document.fullscreenElement ? document.exitFullscreen() : marco.current?.requestFullscreen() }

  const elegir = (id: string, tipo: 'nodo' | 'enlace' = 'nodo') => {
    setSel(id)
    const d = tipo === 'nodo' ? nodo(id) : enlace(id)
    if (d) onSeleccion?.({ tipo, datos: tipo === 'nodo' ? { ...d, id } : d })
  }
  const foco = resaltar.length > 0
  const SERVIDORES = ['lab-centinela', 'lab-victima', 'portal', 'mysql']   // siguen bien visibles cuando no están en foco
  const cls = (id: string) => `iso-obj ${foco && resaltar.includes(id) ? 'resaltado' : ''} ${SERVIDORES.includes(id) ? 'servidor' : ''} ${sel === id ? 'sel' : ''}`
  const obj = (id: string, children: ReactNode, tipo: 'nodo' | 'enlace' = 'nodo') => (
    <g className={cls(id)} onClick={ev => { ev.stopPropagation(); elegir(id, tipo) }} role="button" tabIndex={0} aria-label={nodo(id)?.titulo ?? id}
      onKeyDown={ev => ev.key === 'Enter' && elegir(id, tipo)}>{children}</g>)

  // etiqueta plana legible (no deformada) anclada a un punto 3D
  const Etiqueta = ({ p, titulo, linea, estado, ancho: _a }: { p: P3; titulo: string; linea?: string; estado?: string; ancho?: number }) => {
    const [sx, sy] = iso(p)
    const ancho = Math.max(titulo.length * 8.6, (linea?.length ?? 0) * 7.3) + 30   // ancho según el texto real
    const est = estado ?? ''
    const col = est === 'cuarentena' ? '#C73E3E' : est === 'disponible' || est === 'active' ? '#27815B' : '#8A8F87'
    const txt = est === 'cuarentena' ? 'EN CUARENTENA' : est === 'disponible' ? 'Disponible' : est === 'active' ? 'activo' : est === 'sin_conexion' ? 'Sin conexión' : est ? est : ''
    return (
      <g transform={`translate(${sx},${sy}) scale(${fs})`} className="iso-etiqueta" pointerEvents="none">
        <rect x={-ancho / 2} y={-14} width={ancho} height={linea ? (txt ? 64 : 46) : 36} rx={7} fill="#FFFFFF" stroke="#E2E4DE" />
        <text y={3} textAnchor="middle" className="iso-et-titulo">{titulo}</text>
        {linea && <text y={20} textAnchor="middle" className="iso-et-linea">{linea}</text>}
        {txt && <g transform={`translate(0,${linea ? 39 : 19})`}>
          <text textAnchor="middle" className="iso-et-estado" fill={col}>● {txt}</text></g>}
      </g>)
  }

  // rótulo corto de una línea con punto de estado (verde activo, rojo caído)
  const Rotulo = ({ p, texto, estado }: { p: P3; texto: string; estado: string }) => {
    const [sx, sy] = iso(p)
    const w = texto.length * 7.4 + 30
    return (
      <g transform={`translate(${sx},${sy}) scale(${fs})`} pointerEvents="none" className="iso-rotulo">
        <rect x={-w / 2} y={-12} width={w} height={24} rx={12} fill="#FFFFFF" stroke="#E2E4DE" />
        <circle cx={-w / 2 + 12} cy={0} r={4} fill={estado === 'active' ? '#27815B' : '#C73E3E'} />
        <text x={-w / 2 + 22} y={4.5} className="iso-rot-texto">{texto}</text>
      </g>)
  }
  const portVel = (e: any, k: 'rx_pps' | 'tx_pps') => Math.log10(1 + ((st(e)[k] ?? 0) as number)) * 2
  const puertos = [
    { activo: (eVic?.pps ?? 0) > 0.05, bloqueado: false, vel: portVel(eVic, 'rx_pps') },
    { activo: (eCli?.pps ?? 0) > 0.05, bloqueado: !!qCli, vel: portVel(eCli, 'rx_pps') },
  ]
  const rq = qCli ? restante(qCli, vivo) : 0
  const [lx, ly] = iso([E.cliente.x + 95, E.cliente.y + 70, 190])
  const cortePt = iso([E.cliente.x + 120, 318, 9])

  return (
    <div className={`topo iso-marco ${foco ? 'con-foco' : ''}`} ref={marco}>
      {reproduccion && <div className="iso-modo"><span className="insignia aviso">REPRODUCCIÓN EXPLICATIVA · datos ya registrados</span></div>}
      <svg ref={svgRef} className="iso-svg" viewBox={`${VB.x} ${VB.y} ${VB.w} ${VB.h}`} preserveAspectRatio="xMidYMid meet"
        onPointerDown={e => { arrastre.current = { x: e.clientX, y: e.clientY, tx: vista.tx, ty: vista.ty }; (e.target as Element).setPointerCapture?.(e.pointerId) }}
        onPointerMove={e => { const a = arrastre.current; if (!a) return; const s = escalaPx(); setVista(v => ({ ...v, tx: a.tx + (e.clientX - a.x) * s, ty: a.ty + (e.clientY - a.y) * s })) }}
        onPointerUp={() => { arrastre.current = null }} onClick={() => { setSel(null); onSeleccion?.(null) }}
        role="img" aria-label="Topología isométrica del laboratorio CENTINELA">
        <defs>
          <filter id="iso-desenfoque" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6" /></filter>
          <filter id="iso-brillo" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="0" stdDeviation="7" floodColor="#D96028" floodOpacity="0.75" /></filter>
          <filter id="iso-brillo-ok" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="0" stdDeviation="9" floodColor="#27815B" floodOpacity="0.8" /></filter>
          <linearGradient id="iso-cilindro" x1="0" x2="1"><stop offset="0" stopColor="#E9EAE5" /><stop offset=".45" stopColor="#FFFFFF" /><stop offset="1" stopColor="#CFD2CA" /></linearGradient>
          <pattern id="iso-rejilla" width={2 * C * 40} height={40} patternUnits="userSpaceOnUse">
            <path d={`M0 20 L${C * 40} 0 L${2 * C * 40} 20 L${C * 40} 40 Z`} fill="none" stroke="#E3E4DF" strokeWidth="0.8" />
          </pattern>
        </defs>
        <g transform={`translate(${vista.tx},${vista.ty}) scale(${vista.k})`} style={{ transformOrigin: '115px 100px' }}>
          <rect x={VB.x - 400} y={VB.y - 400} width={VB.w + 800} height={VB.h + 800} fill="url(#iso-rejilla)" />

          {/* Enlaces (debajo de los equipos) */}
          {enlaces.map(e => (
            <g key={e.id} data-oculta={capas[e.capa] ? '0' : '1'} style={{ display: capas[e.capa] ? undefined : 'none' }}
              className={`iso-enlace capa-${e.capa} ${e.bloqueado ? 'bloqueado' : ''} ${cls(e.id)}`}
              onClick={ev => { ev.stopPropagation(); elegir(e.id, 'enlace') }}>
              <polyline points={pts(e.ruta)} fill="none" stroke="transparent" strokeWidth={16} />
              <polyline ref={el => { rutas.current[e.id] = el }} points={pts(e.ruta)} fill="none" strokeLinejoin="round" strokeLinecap="round"
                stroke={e.bloqueado ? '#C73E3E' : e.color} strokeWidth={e.capa === 'experimental' ? 5 : e.capa === 'administracion' ? 1.6 : 2.6}
                strokeDasharray={e.bloqueado ? '9 7' : e.discont} opacity={e.datos?.activo === false ? 0.35 : 1} />
            </g>))}
          {qCli && capas.experimental && (
            <g transform={`translate(${cortePt[0]},${cortePt[1]})`} className="iso-corte">
              <circle r={15} fill="#FFFFFF" stroke="#C73E3E" strokeWidth={3} />
              <path d="M-6 -6L6 6M6 -6L-6 6" stroke="#C73E3E" strokeWidth={3.4} strokeLinecap="round" />
            </g>)}

          {/* Anfitrión KVM */}
          {obj('anfitrion', <Estacion x={E.anfitrion.x} y={E.anfitrion.y} />)}

          {/* Lab-Centinela */}
          {obj('lab-centinela', <Plataforma {...E.centinela} estado={estVM('lab-centinela')} sel={sel === 'lab-centinela'} />)}
          {obj('lab-centinela', <Torre x={24} y={24} estado={estVM('lab-centinela')} />)}
          {obj('osken', <Modulo x={140} y={28} icono="control" estado={svc('osken')} />)}
          {obj('alertas', <Modulo x={250} y={28} w={56} d={44} h={34} icono="procesador" estado={svc('alertas')} />)}
          {obj('suricata', <Modulo x={250} y={118} w={56} d={48} h={40} icono="sensor" estado={svc('suricata')} />)}
          {obj('ovs', <Switch x={80} y={180} puertos={puertos} />)}

          {/* Lab-Victima */}
          {obj('lab-victima', <Plataforma {...E.victima} estado={estVM('lab-victima')} sel={sel === 'lab-victima'} />)}
          {obj('portal', <Rack x={E.victima.x + 30} y={E.victima.y + 60} estado={svc('portal')} />)}
          {obj('mysql', <Cilindro x={E.victima.x + 175} y={E.victima.y + 60} estado={svc('mysql')} />)}

          {/* Lab-Cliente */}
          <g className={recupera ? 'iso-recupera' : ''}>
            {obj('lab-cliente', <><Plataforma {...E.cliente} estado={estVM('lab-cliente')} sel={sel === 'lab-cliente'} />
              <Puesto x={E.cliente.x + 20} y={E.cliente.y + 30} cuarentena={!!qCli} estado={estVM('lab-cliente')} /></>)}
          </g>

          {/* Rótulos de servicios (encima de cada objeto) y etiquetas de VM (esquina frontal) */}
          <Rotulo p={[55, 55, 172]} texto="Servidor Centinela" estado={estVM('lab-centinela') === 'disponible' ? 'active' : 'x'} />
          <Rotulo p={[168, 54, 78]} texto="Controlador OS-Ken" estado={svc('osken')} />
          <Rotulo p={[278, 50, 66]} texto="Procesador" estado={svc('alertas')} />
          <Rotulo p={[278, 142, 72]} texto="Suricata" estado={svc('suricata')} />
          <Rotulo p={[230, 225, -6]} texto="Open vSwitch br-exp" estado={datos?.switch_conectado ? 'active' : 'x'} />
          <Rotulo p={[E.victima.x + 68, E.victima.y + 95, 194]} texto="Portal Académico" estado={svc('portal')} />
          <Rotulo p={[E.victima.x + 175, E.victima.y + 60, 96]} texto="MySQL" estado={svc('mysql')} />
          <Etiqueta p={[E.anfitrion.x + 70, E.anfitrion.y + 35, 128]} titulo="Anfitrión KVM" linea="192.168.150.1 · administración" ancho={206} />
          <Etiqueta p={[E.centinela.x + E.centinela.w, E.centinela.y + E.centinela.d, -40]} titulo="Lab-Centinela" linea="10.10.0.1 · controlador y sensor" estado={estVM('lab-centinela')} ancho={226} />
          <Etiqueta p={[E.victima.x + E.victima.w, E.victima.y + E.victima.d, -40]} titulo="Lab-Victima" linea="10.10.0.10 · servidor universitario" estado={estVM('lab-victima')} ancho={226} />
          {!qCli && <Etiqueta p={[E.cliente.x + E.cliente.w, E.cliente.y + E.cliente.d, -40]} titulo="Lab-Cliente" linea="10.10.0.20 · puesto de estudiante" estado={estVM('lab-cliente')} ancho={226} />}

          {/* Cuarentena: candado + temporizador circular sincronizado con el backend */}
          {qCli && (
            <g transform={`translate(${lx},${ly}) scale(${fs})`} className="iso-candado">
              <circle r={44} fill="#FFFFFF" stroke="#F1D6D6" strokeWidth={7} />
              <circle r={44} fill="none" stroke="#C73E3E" strokeWidth={7} strokeLinecap="round"
                strokeDasharray={2 * Math.PI * 44} strokeDashoffset={2 * Math.PI * 44 * (1 - rq / qCli.duration_s)}
                transform="rotate(-90)" style={{ transition: 'stroke-dashoffset 1s linear' }} />
              <rect x={-14} y={-8} width={28} height={22} rx={4} fill="#C73E3E" />
              <path d="M-9 -8V-15a9 9 0 0 1 18 0V-8" fill="none" stroke="#C73E3E" strokeWidth={4.5} />
              <text y={33} textAnchor="middle" className="iso-cuenta">{Math.ceil(rq)} s</text>
              <g transform="translate(-60,-92)">
                <rect x={-178} y={-16} width={356} height={50} rx={8} fill="#FFFFFF" stroke="#E8C1C1" />
                <text y={2} textAnchor="middle" className="iso-et-titulo" fill="#A83333">Lab-Cliente EN CUARENTENA</text>
                <text y={21} textAnchor="middle" className="iso-et-linea">tráfico experimental bloqueado · gestión activa</text>
              </g>
            </g>)}
          {recupera && (
            <g transform={`translate(${lx},${ly + 40})`} className="iso-recupera-tag">
              <rect x={-112} y={-18} width={224} height={36} rx={8} fill="#E5F2EC" stroke="#9FD0B6" />
              <text y={5} textAnchor="middle" className="iso-et-titulo" fill="#1F6B4B">✓ Conectividad restaurada</text>
            </g>)}
          {/* Tasas reales sobre los enlaces experimentales */}
          {capas.experimental && [[eCli, [E.cliente.x + 120, 300, 9]], [eVic, [400, 150, 9]]].map(([e, p], i) => {
            const v = (e as any)?.pps ?? 0
            if (v <= 0.05 || ((e as any)?.bloqueado)) return null
            const [sx, sy] = iso(p as P3)
            return <g key={i} transform={`translate(${sx + 10},${sy - 16}) scale(${fs})`} pointerEvents="none">
              <rect x={-4} y={-13} width={tasaPaq(v).length * 7.2 + 8} height={20} rx={5} fill="#FFFFFF" opacity={0.92} />
              <text className="iso-tasa">{tasaPaq(v)}</text></g>
          })}
          <g ref={capaPart} pointerEvents="none" />
        </g>
      </svg>
      <div className="topo-capas" role="group" aria-label="Capas visibles">
        {CAPAS.map(([k, t]) => (
          <button key={k} className="capa-chip" aria-pressed={capas[k]} onClick={() => setCapas(c => ({ ...c, [k]: !c[k] }))}>
            <i style={{ borderColor: k === 'experimental' ? '#D96028' : k === 'control' ? '#4F5B55' : k === 'monitorizacion' ? '#D69A27' : '#9EA39A', borderTopStyle: k === 'experimental' ? 'solid' : k === 'control' ? 'dotted' : 'dashed' }} />{t}
          </button>))}
      </div>
      <div className="topo-herr">
        <button className="btn icono-btn" onClick={() => setVista(v => ({ ...v, k: Math.min(3, v.k * 1.2) }))} aria-label="Acercar" title="Acercar"><Plus size={16} /></button>
        <button className="btn icono-btn" onClick={() => setVista(v => ({ ...v, k: Math.max(0.6, v.k / 1.2) }))} aria-label="Alejar" title="Alejar"><Minus size={16} /></button>
        <button className="btn icono-btn" onClick={() => setVista({ k: 1, tx: 0, ty: 0 })} aria-label="Centrar" title="Centrar"><Focus size={16} /></button>
        <button className="btn icono-btn" onClick={pantalla} aria-label="Pantalla completa" title="Pantalla completa"><Expand size={16} /></button>
      </div>
    </div>
  )
}
