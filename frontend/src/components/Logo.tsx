// Símbolo de CENTINELA: una «C» abierta formada por un arco de red con tres nodos y un ojo central
// (vigilancia). Funciona desde 16 px (favicon) hasta la pantalla de acceso.
export function Logo({ size = 32, claro = false }: { size?: number; claro?: boolean }) {
  const naranja = '#D96028'
  const trazo = claro ? '#F5F5F2' : '#242622'
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" role="img" aria-label="CENTINELA">
      <path d="M36.7 11.3 A18 18 0 1 0 36.7 36.7" fill="none" stroke={naranja} strokeWidth="5" strokeLinecap="round" />
      <path d="M24 17.5 L36.7 11.3 M24 30.5 L36.7 36.7 M17.5 24 L6 24" stroke={trazo} strokeWidth="1.8" opacity=".55" />
      <circle cx="36.7" cy="11.3" r="3.6" fill={trazo} />
      <circle cx="36.7" cy="36.7" r="3.6" fill={trazo} />
      <circle cx="6" cy="24" r="3.6" fill={trazo} />
      <ellipse cx="24" cy="24" rx="8" ry="6.5" fill="none" stroke={trazo} strokeWidth="2.4" />
      <circle cx="24" cy="24" r="3" fill={naranja} />
    </svg>
  )
}
