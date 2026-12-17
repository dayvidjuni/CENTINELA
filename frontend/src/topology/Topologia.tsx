// Topología interactiva (Cytoscape.js, offline). Representa las 3 VMs reales como contenedores con
// sus servicios agrupados, el anfitrión de administración y cuatro capas de enlaces. La animación de
// un enlace depende EXCLUSIVAMENTE de la variación real de los contadores OpenFlow de su puerto.
import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape, { type Core } from 'cytoscape'
import { Expand, Focus, Minus, Plus } from 'lucide-react'
import { restante, useTic, useVivo } from '../live'
import { tasaPaq } from '../format'

const svg = (cuerpo: string, color = '#242622') =>
  'data:image/svg+xml;utf8,' + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${cuerpo}</svg>`)
const ICONOS: Record<string, string> = {
  servidor: svg('<rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01"/>'),
  equipo: svg('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'),
  bloqueo: svg('<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>', '#C73E3E'),
  switch: svg('<rect x="2" y="8" width="20" height="8" rx="2"/><path d="M6 12h.01M10 12h.01M14 12h.01M18 12h.01"/>', '#C9541F'),
  controlador: svg('<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M19 5l-3 3M8 16l-3 3"/>'),
  sensor: svg('<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'),
  procesador: svg('<path d="M4 6h16M4 12h10M4 18h7"/><path d="M17 15l3 3-3 3"/>'),
  aplicacion: svg('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'),
  base_datos: svg('<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>'),
  anfitrion: svg('<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>', '#F5F5F2'),
}
const POS: Record<string, { x: number; y: number }> = {
  anfitrion: { x: 0, y: -235 },
  osken: { x: -115, y: -70 }, alertas: { x: 115, y: -70 }, ovs: { x: -115, y: 40 }, suricata: { x: 115, y: 40 },
  portal: { x: 205, y: 225 }, mysql: { x: 395, y: 225 }, 'lab-cliente': { x: -330, y: 225 },
}
const COLOR_CAPA: Record<string, string> = { experimental: '#D96028', control: '#4F5B55', monitorizacion: '#D69A27', administracion: '#9EA39A' }
export const CAPAS: [string, string][] = [['experimental', 'Experimental'], ['control', 'Control'], ['monitorizacion', 'Monitorización'], ['administracion', 'Administración']]
const TXT_ESTADO: Record<string, string> = { disponible: 'Disponible', sin_conexion: 'Sin conexión', cuarentena: 'EN CUARENTENA', desconocido: 'Desconocido' }

export interface Seleccion { tipo: 'nodo' | 'enlace'; datos: any }

export function Topologia({ datos, onSeleccion, compacto = false }: { datos: any; onSeleccion?: (s: Seleccion | null) => void; compacto?: boolean }) {
  const cont = useRef<HTMLDivElement>(null)
  const marco = useRef<HTMLDivElement>(null)
  const cyRef = useRef<Core | null>(null)
  const [capas, setCapas] = useState<Record<string, boolean>>({ experimental: true, control: true, monitorizacion: true, administracion: !compacto })
  const vivo = useVivo()
  useTic(1000)
  const reducido = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, [])
  const prevCuar = useRef<Set<string>>(new Set())

  // ---------------------------------------------------------------- creación
  useEffect(() => {
    if (!cont.current) return
    const cy = cytoscape({
      container: cont.current, layout: { name: 'preset' }, minZoom: 0.35, maxZoom: 2.5, wheelSensitivity: 0.25,
      boxSelectionEnabled: false, autoungrabify: true,
      style: [
        { selector: 'node', style: { 'font-family': 'Inter Variable, sans-serif', 'font-size': 14, color: '#242622', 'text-wrap': 'wrap', 'text-max-width': '220px' } },
        { selector: 'node.vm', style: {
          shape: 'round-rectangle', 'background-color': '#FFFFFF', 'border-width': 2, 'border-color': '#27815B',
          label: 'data(etq)', 'text-valign': 'top', 'text-halign': 'center', 'text-margin-y': -8, 'font-weight': 650, 'font-size': 15, padding: '20px',
          'background-image': 'data(icono)', 'background-width': 20, 'background-height': 20, 'background-position-x': '12px', 'background-position-y': '12px', 'background-clip': 'none' } },
        { selector: 'node.vm:childless', style: { width: 196, height: 70, 'font-size': 14.5, 'text-valign': 'center', 'text-margin-y': 0, 'text-margin-x': 12, 'background-position-y': '50%', 'background-position-x': '14px' } },
        { selector: 'node.servicio', style: {
          shape: 'round-rectangle', width: 182, height: 52, 'background-color': '#F7F7F4', 'border-width': 1, 'border-color': '#D3D6CF',
          label: 'data(etq)', 'text-valign': 'center', 'text-halign': 'center', 'text-margin-x': 12, 'font-size': 13,
          'background-image': 'data(icono)', 'background-width': 18, 'background-height': 18, 'background-position-x': '12px', 'background-position-y': '50%' } },
        { selector: 'node.servicio.caido', style: { 'border-color': '#C73E3E', 'border-width': 2, 'background-color': '#FDF4F4' } },
        { selector: 'node.anfitrion', style: {
          shape: 'round-rectangle', width: 200, height: 52, 'background-color': '#202321', 'font-size': 13.5, color: '#F5F5F2', label: 'data(etq)',
          'text-valign': 'center', 'text-margin-x': 12, 'font-weight': 600, 'background-image': 'data(icono)', 'background-width': 18, 'background-height': 18, 'background-position-x': '14px' } },
        { selector: 'node.vm.cuarentena', style: { 'border-color': '#C73E3E', 'border-width': 3, 'background-color': '#FCEFEF', color: '#9B2F2F', 'font-weight': 650 } },
        { selector: 'node.vm.cuarentena:childless', style: { height: 86, width: 214, 'text-margin-x': 14 } },
        { selector: 'node.vm.sin_conexion, node.vm.desconocido', style: { 'border-color': '#A3A7A0', 'border-style': 'dashed', color: '#62675F' } },
        { selector: 'node.vm.recuperado', style: { 'border-color': '#27815B', 'border-width': 5, 'background-color': '#EEF7F2' } },
        { selector: 'node:selected', style: { 'overlay-color': '#D96028', 'overlay-opacity': 0.08, 'overlay-padding': 6 } },
        { selector: 'edge', style: { width: 2, 'curve-style': 'bezier', 'line-color': 'data(color)', 'target-arrow-shape': 'none', 'font-size': 13, 'font-weight': 600,
          'text-background-color': '#FFFFFF', 'text-background-opacity': 0.9, 'text-background-padding': '2px', color: '#62675F' } },
        { selector: 'edge.experimental', style: { width: 4, 'line-cap': 'round' } },
        { selector: 'edge.experimental.flujo', style: { 'line-style': 'dashed', 'line-dash-pattern': [10, 6], width: 5 } },
        { selector: 'edge.experimental.bloqueado', style: { 'line-color': '#C73E3E', 'line-style': 'dashed', 'line-dash-pattern': [4, 5], width: 3, label: 'BLOQUEADO', color: '#C73E3E', 'font-weight': 700 } },
        { selector: 'edge.control', style: { 'line-style': 'dotted', width: 2.5, 'target-arrow-shape': 'triangle', 'target-arrow-color': 'data(color)', 'arrow-scale': 0.8 } },
        { selector: 'edge.monitorizacion', style: { 'line-style': 'dashed', 'line-dash-pattern': [6, 4], width: 2.5, 'target-arrow-shape': 'triangle', 'target-arrow-color': 'data(color)', 'arrow-scale': 0.8 } },
        { selector: 'edge.administracion', style: { 'line-style': 'dashed', 'line-dash-pattern': [3, 5], width: 1.5,
          'curve-style': 'unbundled-bezier', 'control-point-distances': 'data(curva)', 'control-point-weights': 0.5 } },
        { selector: 'edge.inactivo', style: { opacity: 0.35 } },
        { selector: 'edge:selected', style: { width: 6, 'overlay-color': '#D96028', 'overlay-opacity': 0.1 } },
      ],
    })
    cy.on('tap', 'node', e => onSeleccion?.({ tipo: 'nodo', datos: e.target.data() }))
    cy.on('tap', 'edge', e => onSeleccion?.({ tipo: 'enlace', datos: e.target.data() }))
    cy.on('tap', e => { if (e.target === cy) onSeleccion?.(null) })
    cyRef.current = cy
    // Consulta de solo lectura para las pruebas automáticas de la interfaz (estado de cada nodo)
    ;(window as any).__centinelaTopologia = () => cy.nodes().map(n => ({ id: n.id(), clases: n.classes(), etiqueta: n.data('etq') }))
    // Animación: avance del trazo proporcional a la tasa real de paquetes del puerto
    let raf = 0, last = performance.now(), off = 0
    const anim = (t: number) => {
      const dt = (t - last) / 1000; last = t
      off += dt
      cy.edges('.flujo').forEach(e => { e.style('line-dash-offset', -off * (e.data('vel') as number)) })
      raf = requestAnimationFrame(anim)
    }
    if (!reducido) raf = requestAnimationFrame(anim)
    return () => { cancelAnimationFrame(raf); cy.destroy() }
  }, []) // eslint-disable-line

  // ---------------------------------------------------- datos y estado vivo
  const cuarentenaDe = (id: string) => vivo.cuarentenas.find(q => q.target === id)
  useEffect(() => {
    const cy = cyRef.current
    if (!cy || !datos) return
    const enCuar = new Set(vivo.cuarentenas.map(q => q.target))
    cy.batch(() => {
      for (const n of datos.nodos) {
        const q = n.tipo === 'vm' ? cuarentenaDe(n.id) : undefined
        let etq: string, icono: string, clases: string
        if (n.tipo === 'vm') {
          const est = q ? 'cuarentena' : n.estado
          etq = q ? `${n.titulo}\n${n.ip_exp}\nEN CUARENTENA · ${Math.ceil(restante(q, vivo))} s` : `${n.titulo}\n${n.ip_exp} · ${TXT_ESTADO[est] ?? est}`
          icono = q ? ICONOS.bloqueo : n.id === 'lab-cliente' ? ICONOS.equipo : ICONOS.servidor
          clases = `vm ${est}`
        } else if (n.tipo === 'servicio') {
          etq = `${n.titulo}\n${n.estado === 'active' ? 'activo' : n.estado}`
          icono = ICONOS[n.rol] ?? ICONOS.servidor
          clases = `servicio ${n.estado === 'active' ? '' : 'caido'}`
        } else { etq = `${n.titulo}\n${n.ip_mgmt}`; icono = ICONOS.anfitrion; clases = 'anfitrion' }
        const data = { ...n, id: n.id, parent: n.padre, etq, icono }
        const el = cy.getElementById(n.id)
        if (el.empty()) cy.add({ group: 'nodes', data, position: POS[n.id] ?? { x: 0, y: 0 }, classes: clases })
        else { el.data(data); el.classes(clases + (el.hasClass('recuperado') ? ' recuperado' : '')) }
      }
      for (const e of datos.enlaces) {
        const activo = (e.pps ?? 0) > 0.05
        const clases = [e.capa, e.bloqueado ? 'bloqueado' : activo && e.capa !== 'administracion' ? 'flujo' : '', e.activo === false ? 'inactivo' : ''].join(' ')
        const vel = Math.min(60, 8 + 14 * Math.log10(1 + (e.pps ?? 0)))
        // Los enlaces de administración rodean Lab-Centinela en lugar de atravesarlo
        const curva = e.destino === 'lab-cliente' ? 330 : e.destino === 'lab-victima' ? -330 : 0
        const data = { ...e, id: e.id, source: e.origen, target: e.destino, color: COLOR_CAPA[e.capa], vel, curva,
          label: e.capa === 'experimental' && activo && !e.bloqueado ? tasaPaq(e.pps) : '' }
        const el = cy.getElementById(e.id)
        if (el.empty()) cy.add({ group: 'edges', data, classes: clases })
        else { el.data(data); el.classes(clases) }
        cy.getElementById(e.id).style('label', data.label)
      }
    })
    // Transición breve al recuperar la conectividad
    for (const id of prevCuar.current) if (!enCuar.has(id)) {
      const n = cy.getElementById(id); n.addClass('recuperado'); window.setTimeout(() => n.removeClass('recuperado'), 3500)
    }
    prevCuar.current = enCuar
    if (!cy.data('ajustado')) { encuadrar(); cy.data('ajustado', true) }
  })

  useEffect(() => {
    const cy = cyRef.current
    if (!cy) return
    for (const [c, on] of Object.entries(capas)) cy.edges(`.${c}`).style('display', on ? 'element' : 'none')
    cy.nodes('.anfitrion').style('display', capas.administracion ? 'element' : 'none')
    encuadrar()
  }, [capas, datos === null]) // eslint-disable-line

  // Encuadra lo visible sin ampliar más de 1,1× (en pantallas grandes no se agiganta el grafo)
  function encuadrar() {
    const cy = cyRef.current
    if (!cy) return
    cy.fit(cy.elements(':visible'), compacto ? 14 : 26)
    if (cy.zoom() > 1.1) { cy.zoom(1.1); cy.center(cy.elements(':visible')) }
  }
  useEffect(() => {
    const ro = new ResizeObserver(() => { cyRef.current?.resize(); encuadrar() })
    if (cont.current) ro.observe(cont.current)
    return () => ro.disconnect()
  }, []) // eslint-disable-line
  const zoom = (f: number) => { const cy = cyRef.current!; cy.zoom({ level: cy.zoom() * f, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } }) }
  const pantalla = () => { document.fullscreenElement ? document.exitFullscreen() : marco.current?.requestFullscreen() }
  useEffect(() => {
    const f = () => window.setTimeout(() => { cyRef.current?.resize(); encuadrar() }, 80)
    document.addEventListener('fullscreenchange', f)
    return () => document.removeEventListener('fullscreenchange', f)
  }, [])

  return (
    <div className="topo" ref={marco}>
      <div className="topo-lienzo" ref={cont} aria-label="Topología de red del laboratorio" />
      <div className="topo-capas" role="group" aria-label="Capas visibles">
        {CAPAS.map(([k, t]) => (
          <button key={k} className="capa-chip" aria-pressed={capas[k]} onClick={() => setCapas(c => ({ ...c, [k]: !c[k] }))} title={`Mostrar u ocultar la capa ${t}`}>
            <i style={{ borderColor: COLOR_CAPA[k], borderTopStyle: k === 'experimental' ? 'solid' : k === 'control' ? 'dotted' : 'dashed' }} />{t}
          </button>))}
      </div>
      <div className="topo-herr">
        <button className="btn icono-btn" onClick={() => zoom(1.2)} title="Acercar" aria-label="Acercar"><Plus size={16} /></button>
        <button className="btn icono-btn" onClick={() => zoom(1 / 1.2)} title="Alejar" aria-label="Alejar"><Minus size={16} /></button>
        <button className="btn icono-btn" onClick={encuadrar} title="Centrar topología" aria-label="Centrar"><Focus size={16} /></button>
        <button className="btn icono-btn" onClick={pantalla} title="Pantalla completa" aria-label="Pantalla completa"><Expand size={16} /></button>
      </div>
      {!datos?.switch_conectado && datos && <div className="topo-aviso"><span className="insignia aviso">Switch desconectado del controlador</span></div>}
    </div>
  )
}
