// Cliente HTTP de la API de CENTINELA. Mismo origen; cookie HttpOnly; CSRF en operaciones de escritura.
export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

let csrf = ''
export const setCsrf = (t: string) => { csrf = t }

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = opts.method ?? 'GET'
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') {
    headers['X-CSRF-Token'] = csrf
    if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  }
  let res: Response
  try {
    res = await fetch(`/api/v1${path}`, { method, headers, credentials: 'same-origin', cache: 'no-store',
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined })
  } catch {
    throw new ApiError(0, 'No hay conexión con CENTINELA (¿túnel administrativo cerrado?)')
  }
  let data: any = null
  try { data = await res.json() } catch { /* sin cuerpo */ }
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new CustomEvent('centinela:sin-sesion'))
    throw new ApiError(res.status, data?.error ?? `Error ${res.status}`)
  }
  return data as T
}

export const exportUrl = (tipo: string, formato: 'csv' | 'json', params: Record<string, string | undefined> = {}) => {
  const q = new URLSearchParams({ formato })
  for (const [k, v] of Object.entries(params)) if (v) q.set(k, v)
  return `/api/v1/reportes/${tipo}?${q}`
}

// ---- Tipos principales (respuestas reales de la API)
export interface Sesion { usuario: string; rol: 'admin' | 'observador'; csrf: string }
export interface Cuarentena {
  id: string; target: string; ip: string; mac: string; port: number; duration_s: number; started_utc: string;
  expires_utc: string; reason: string; alert_id: string | null; requested_by: string; ended_utc: string | null;
  end_reason: string | null; apply_ms: number | null; remaining_s?: number;
  extra?: { applied_utc?: string; barrier_confirmed?: boolean };
  recuperacion?: { recuperacion_ms: number; recuperado_utc: string } | null; duracion_efectiva_ms?: number | null
}
export interface Alerta {
  id: string; fecha_evento_utc: string; fecha_ingesta_utc: string; ip_origen: string; puerto_origen: number | null;
  ip_destino: string; puerto_destino: number | null; protocolo: string; mac_origen: string | null; sid: number;
  descripcion: string; categoria: string; severidad: 'alta' | 'media' | 'baja'; politica: string; estado: string;
  accion: string | null; accion_duracion_s: number | null; resultado: string | null; cuarentena_id: string | null;
  revision: number; tiempo_procesamiento_ms: number | null; latencia_deteccion_ms: number | null;
  latencia_politica_ms: number | null; http_ruta: string | null; dispositivo_origen: string | null;
  dispositivo_destino: string | null; demostracion: boolean
}
export interface DemoPaso { id: string; titulo: string; estado: 'pendiente' | 'en_curso' | 'ok' | 'fallo' | 'omitido'; detalle: string; datos: any; inicio_utc: string | null; fin_utc: string | null }
export interface Demo {
  id: string; escenario: string; modo: string; usuario: string; inicio_utc: string; fin_utc: string | null;
  estado: string; esperando: boolean; paso_actual: string | null; pasos: DemoPaso[]; tiempos: Record<string, any>; resultado: string | null
}
