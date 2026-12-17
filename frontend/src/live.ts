// Conexión en tiempo real: WebSocket con reconexión exponencial + sondeo HTTP de respaldo.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api, type Cuarentena, type Demo } from './api'

export type EstadoConexion = 'conectado' | 'reconectando' | 'sondeo'
export interface Vivo {
  conexion: EstadoConexion
  cuarentenas: Cuarentena[]
  historial: Cuarentena[]
  contadores: Record<string, number>
  alertasN: number | null
  ultimaAlerta: string | null
  demo: Demo | null
  desfaseMs: number            // hora del servidor − hora local (cuentas regresivas con tiempo del backend)
  version: number              // cambia cuando hay datos nuevos relevantes
  ultimaRecuperacion: { cuarentena_id: string; objetivo: string; recuperacion_ms: number } | null
}
export const vivoInicial: Vivo = {
  conexion: 'reconectando', cuarentenas: [], historial: [], contadores: {}, alertasN: null, ultimaAlerta: null,
  demo: null, desfaseMs: 0, version: 0, ultimaRecuperacion: null,
}
export const VivoCtx = createContext<Vivo>(vivoInicial)
export const useVivo = () => useContext(VivoCtx)
export const ahoraServidor = (v: Vivo) => Date.now() + v.desfaseMs
export const restante = (q: Cuarentena, v: Vivo) => Math.max(0, (new Date(q.expires_utc).getTime() - ahoraServidor(v)) / 1000)

export function useConexionVivo(activa: boolean): Vivo {
  const [vivo, setVivo] = useState<Vivo>(vivoInicial)
  const intento = useRef(0)
  const ws = useRef<WebSocket | null>(null)

  const aplicar = useCallback((m: any) => {
    setVivo(prev => {
      const next = { ...prev }
      if (m.tipo === 'vivo') {
        if (m.hora_servidor) next.desfaseMs = new Date(m.hora_servidor).getTime() - Date.now()
        const q = m.cuarentenas
        if (q) { next.cuarentenas = q.active ?? []; next.historial = q.history ?? []; next.contadores = q.counters ?? {} }
        if (m.alertas) { next.alertasN = m.alertas.n; next.ultimaAlerta = m.alertas.ultima }
        next.demo = m.demo ?? prev.demo
        const firma = `${next.alertasN}|${next.ultimaAlerta}|${next.cuarentenas.map(x => x.id).join()}|${next.historial[0]?.id}|${next.demo?.estado}|${next.demo?.paso_actual}`
        const firmaPrev = `${prev.alertasN}|${prev.ultimaAlerta}|${prev.cuarentenas.map(x => x.id).join()}|${prev.historial[0]?.id}|${prev.demo?.estado}|${prev.demo?.paso_actual}`
        if (firma !== firmaPrev) next.version = prev.version + 1
      } else if (m.tipo === 'demo') {
        next.demo = m.demo; next.version = prev.version + 1
      } else if (m.tipo === 'recuperacion') {
        next.ultimaRecuperacion = m; next.version = prev.version + 1
      }
      return next
    })
  }, [])

  useEffect(() => {
    if (!activa) return
    let cerrado = false
    let ping: number | undefined
    let sondeo: number | undefined
    let espera: number | undefined
    const iniciarSondeo = () => {
      if (sondeo) return
      setVivo(v => ({ ...v, conexion: 'sondeo' }))
      const tick = async () => {
        try {
          const [q, d] = await Promise.all([api('/cuarentenas'), api('/demostraciones/actual')])
          aplicar({ tipo: 'vivo', hora_servidor: q.hora_servidor, cuarentenas: q, demo: d.demo })
        } catch { /* se reintenta */ }
      }
      tick()
      sondeo = window.setInterval(tick, 3000)
    }
    const conectar = () => {
      if (cerrado) return
      const s = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/v1/ws`)
      ws.current = s
      s.onopen = () => {
        intento.current = 0
        if (sondeo) { clearInterval(sondeo); sondeo = undefined }
        setVivo(v => ({ ...v, conexion: 'conectado' }))
        ping = window.setInterval(() => s.readyState === 1 && s.send('ping'), 20000)
      }
      s.onmessage = e => { try { aplicar(JSON.parse(e.data)) } catch { /* ignorar */ } }
      s.onclose = () => {
        clearInterval(ping)
        if (cerrado) return
        setVivo(v => ({ ...v, conexion: 'reconectando' }))
        iniciarSondeo()                                   // respaldo mientras se reconecta
        const t = Math.min(15000, 1000 * 2 ** intento.current++)
        espera = window.setTimeout(conectar, t)
      }
    }
    conectar()
    return () => { cerrado = true; clearInterval(ping); clearInterval(sondeo); clearTimeout(espera); ws.current?.close() }
  }, [activa, aplicar])
  return vivo
}

// Carga de datos con refresco periódico y al cambiar la versión en vivo
export function useDatos<T>(cargar: () => Promise<T>, deps: unknown[], cadaMs = 5000) {
  const vivo = useVivo()
  const [datos, setDatos] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cargando, setCargando] = useState(true)
  const ref = useRef(cargar)
  ref.current = cargar
  const recargar = useCallback(async () => {
    try { setDatos(await ref.current()); setError(null) } catch (e: any) { setError(e.message) } finally { setCargando(false) }
  }, [])
  useEffect(() => { setCargando(true); recargar() }, deps) // eslint-disable-line
  useEffect(() => { if (vivo.version) recargar() }, [vivo.version, recargar])
  useEffect(() => {
    if (!cadaMs) return
    const t = window.setInterval(() => { if (document.visibilityState === 'visible') recargar() }, cadaMs)
    return () => clearInterval(t)
  }, [cadaMs, recargar])
  return { datos, error, cargando, recargar }
}

export function useTic(ms = 1000) {
  const [, set] = useState(0)
  useEffect(() => { const t = window.setInterval(() => set(x => x + 1), ms); return () => clearInterval(t) }, [ms])
}
