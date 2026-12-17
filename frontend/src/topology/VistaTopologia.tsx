// Selector entre la vista isométrica (por defecto) y la clásica (respaldo, Cytoscape).
import { useState } from 'react'
import { Box, Network } from 'lucide-react'
import { Topologia, type Seleccion } from './Topologia'
import { Isometrica } from './Isometrica'

export type Vista = 'isometrica' | 'clasica'
export function useVistaTopologia(): [Vista, (v: Vista) => void] {
  const [v, set] = useState<Vista>((localStorage.getItem('centinela.vista') as Vista) || 'isometrica')
  return [v, (x: Vista) => { localStorage.setItem('centinela.vista', x); set(x) }]
}
export function SelectorVista({ vista, onCambio }: { vista: Vista; onCambio: (v: Vista) => void }) {
  return (
    <div className="segmentado vista-toggle" role="group" aria-label="Tipo de vista">
      <button className={vista === 'isometrica' ? 'activo' : ''} aria-pressed={vista === 'isometrica'} onClick={() => onCambio('isometrica')} title="Vista isométrica 2.5D">
        <Box size={14} style={{ verticalAlign: -2, marginRight: 4 }} />Isométrica</button>
      <button className={vista === 'clasica' ? 'activo' : ''} aria-pressed={vista === 'clasica'} onClick={() => onCambio('clasica')} title="Vista clásica (respaldo)">
        <Network size={14} style={{ verticalAlign: -2, marginRight: 4 }} />Clásica</button>
    </div>
  )
}
export function VistaTopologia({ vista, datos, onSeleccion, compacto }: { vista: Vista; datos: any; onSeleccion?: (s: Seleccion | null) => void; compacto?: boolean }) {
  return vista === 'clasica' ? <Topologia datos={datos} onSeleccion={onSeleccion} compacto={compacto} />
    : <Isometrica datos={datos} onSeleccion={onSeleccion} compacto={compacto} />
}
