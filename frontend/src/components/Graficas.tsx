// Gráficas (Recharts, offline). Solo datos reales; sin datos → estado vacío explicativo.
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BarChart3 } from 'lucide-react'
import { hora, num } from '../format'
import { Vacio } from './ui'

export const COLORES = ['#D96028', '#27815B', '#3E6E8E', '#D69A27', '#7A5C8E', '#62675F']
type Serie = { clave: string; nombre: string; datos: [number, number][]; color?: string }

function fusionar(series: Serie[]) {
  const m = new Map<number, any>()
  for (const s of series) for (const [t, v] of s.datos) {
    const f = m.get(t) ?? { t }
    f[s.clave] = v
    m.set(t, f)
  }
  return [...m.values()].sort((a, b) => a.t - b.t)
}

const ttEstilo = { fontSize: 12.5, borderRadius: 8, border: '1px solid #E2E4DE', boxShadow: '0 4px 14px rgba(0,0,0,.08)' }

export function SerieTemporal({ series, unidad, alto = 220, area = false, formato, vacio }:
  { series: Serie[]; unidad: string; alto?: number; area?: boolean; formato?: (v: number) => string; vacio?: string }) {
  const datos = fusionar(series)
  if (datos.length < 2) return <Vacio icono={<BarChart3 size={26} />} titulo="Aún no hay datos suficientes">{vacio ?? 'Las muestras se guardan cada 5 s; en unos segundos aparecerá la gráfica.'}</Vacio>
  const fmt = formato ?? ((v: number) => num(v, v < 10 ? 1 : 0))
  const Chart: any = area ? AreaChart : LineChart
  return (
    <ResponsiveContainer width="100%" height={alto}>
      <Chart data={datos} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid stroke="#ECEDE8" vertical={false} />
        <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} tickFormatter={(t: number) => hora(t).slice(0, 5)} tick={{ fontSize: 11.5, fill: '#62675F' }} stroke="#D3D6CF" minTickGap={40} />
        <YAxis tickFormatter={fmt} tick={{ fontSize: 11.5, fill: '#62675F' }} stroke="#D3D6CF" width={76} />
        <Tooltip contentStyle={ttEstilo} labelFormatter={(t: any) => `Hora de Perú ${hora(t)}`} formatter={(v: any, n: any) => [`${fmt(v)} ${unidad}`, n]} />
        <Legend iconType="plainline" wrapperStyle={{ fontSize: 12.5 }} />
        {series.map((s, i) => area
          ? <Area key={s.clave} type="monotone" dataKey={s.clave} name={s.nombre} stroke={s.color ?? COLORES[i]} fill={s.color ?? COLORES[i]} fillOpacity={.12} strokeWidth={2} isAnimationActive={false} connectNulls dot={false} />
          : <Line key={s.clave} type="monotone" dataKey={s.clave} name={s.nombre} stroke={s.color ?? COLORES[i]} strokeWidth={2} isAnimationActive={false} connectNulls dot={false} />)}
      </Chart>
    </ResponsiveContainer>
  )
}

export function Barras({ datos, claves, alto = 200, apiladas = false, ejeX = 'nombre', formatoX }:
  { datos: any[]; claves: { clave: string; nombre: string; color: string }[]; alto?: number; apiladas?: boolean; ejeX?: string; formatoX?: (v: any) => string }) {
  if (!datos.length || datos.every(d => claves.every(c => !d[c.clave]))) return <Vacio icono={<BarChart3 size={26} />} titulo="Sin alertas en el periodo">No se registraron eventos en el intervalo seleccionado.</Vacio>
  return (
    <ResponsiveContainer width="100%" height={alto}>
      <BarChart data={datos} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid stroke="#ECEDE8" vertical={false} />
        <XAxis dataKey={ejeX} tickFormatter={formatoX} tick={{ fontSize: 11.5, fill: '#62675F' }} stroke="#D3D6CF" minTickGap={20} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11.5, fill: '#62675F' }} stroke="#D3D6CF" width={40} />
        <Tooltip contentStyle={ttEstilo} labelFormatter={formatoX} cursor={{ fill: '#F5F5F2' }} />
        {claves.length > 1 && <Legend wrapperStyle={{ fontSize: 12.5 }} />}
        {claves.map(c => <Bar key={c.clave} dataKey={c.clave} name={c.nombre} fill={c.color} stackId={apiladas ? 'a' : undefined} radius={apiladas ? 0 : [4, 4, 0, 0]} isAnimationActive={false} maxBarSize={48} />)}
      </BarChart>
    </ResponsiveContainer>
  )
}
