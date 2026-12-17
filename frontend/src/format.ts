// Formatos de presentación (hora de Perú; almacenamiento en UTC en el backend)
export const TZ = 'America/Lima'

const fHora = new Intl.DateTimeFormat('es-PE', { timeZone: TZ, hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
const fFecha = new Intl.DateTimeFormat('es-PE', { timeZone: TZ, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
const fLarga = new Intl.DateTimeFormat('es-PE', { timeZone: TZ, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })

const asDate = (v: string | number | Date) => v instanceof Date ? v : new Date(typeof v === 'number' ? v * 1000 : v)
export const hora = (v?: string | number | Date | null) => (v ? fHora.format(asDate(v)) : '—')
export const fechaHora = (v?: string | number | Date | null) => (v ? fFecha.format(asDate(v)).replace('.', '') : '—')
export const fechaLarga = (v: Date) => fLarga.format(v)

export function num(v: number | null | undefined, dec = 0) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return v.toLocaleString('es-PE', { minimumFractionDigits: dec, maximumFractionDigits: dec })
}
export function bytes(v: number | null | undefined) {
  if (v === null || v === undefined) return '—'
  const u = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0, x = v
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++ }
  return `${num(x, x < 10 && i > 0 ? 1 : 0)} ${u[i]}`
}
export const tasaBytes = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${bytes(v)}/s`)
export function tasaPaq(v: number | null | undefined) {
  if (v === null || v === undefined) return '—'
  return `${num(v, v < 10 ? 1 : 0)} paq/s`
}
export function ms(v: number | null | undefined) {
  if (v === null || v === undefined) return '—'
  return v >= 10000 ? `${num(v / 1000, 1)} s` : `${num(v, v < 10 ? 2 : 0)} ms`
}
export function duracion(s: number | null | undefined) {
  if (s === null || s === undefined) return '—'
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60)
  if (d) return `${d} d ${h} h`
  if (h) return `${h} h ${m} min`
  if (m) return `${m} min ${Math.floor(s % 60)} s`
  return `${Math.floor(s)} s`
}
export function hace(v: string | number | null | undefined, ahora = Date.now()) {
  if (!v) return '—'
  const s = Math.max(0, (ahora - asDate(v).getTime()) / 1000)
  if (s < 60) return `hace ${Math.floor(s)} s`
  if (s < 3600) return `hace ${Math.floor(s / 60)} min`
  if (s < 86400) return `hace ${Math.floor(s / 3600)} h`
  return fechaHora(v)
}
// Convierte un valor de <input type="datetime-local"> interpretado como hora de Perú (UTC−5) a ISO UTC
export const limaAIso = (local: string) => (local ? new Date(`${local}:00-05:00`).toISOString() : undefined)

export const SEV_TXT: Record<string, string> = { alta: 'Alta', media: 'Media', baja: 'Baja' }
export const SEV_CLASE: Record<string, string> = { alta: 'peligro', media: 'aviso', baja: 'neutro' }
export const ESTADO_DISP: Record<string, [string, string]> = {
  disponible: ['Disponible', 'ok'], sin_conexion: ['Sin conexión', 'neutro'],
  cuarentena: ['En cuarentena', 'peligro'], desconocido: ['Estado desconocido', 'neutro'],
}
export const ESTADO_ALERTA: Record<string, [string, string]> = {
  registrada: ['Registrada', 'neutro'], en_revision: ['En revisión', 'aviso'], mitigada: ['Mitigada', 'peligro'],
  agrupada: ['Agrupada', 'neutro'], rechazada: ['Rechazada', 'neutro'], omitida: ['Omitida', 'neutro'],
  observada: ['Observada', 'neutro'], error: ['Error', 'peligro'], pendiente: ['Pendiente', 'aviso'],
}
export const FIN_CUAR: Record<string, string> = {
  expirada: 'Expiración automática', manual: 'Restauración manual', expirada_durante_reinicio: 'Expiró durante un reinicio',
}
