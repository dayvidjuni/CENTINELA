# Topología interactiva

Implementada con Cytoscape.js (`frontend/src/topology/Topologia.tsx`) a partir de `GET /api/v1/topologia`.

## Qué representa (y qué no)

- **Tres máquinas virtuales** reales como contenedores: Lab-Centinela, Lab-Victima, Lab-Cliente.
- **Servicios agrupados dentro de su VM** (no son máquinas): Open vSwitch `br-exp`, controlador
  OS-Ken, Suricata y procesador de alertas en Lab-Centinela; Portal Académico y MySQL en Lab-Victima.
- El **anfitrión KVM** como estación de administración.
- El estado de cada servicio procede de `systemctl` (local o vía agente).

## Capas de enlaces (se pueden ocultar)

| Capa | Estilo | Enlaces |
|---|---|---|
| Experimental | naranja continuo | Lab-Cliente ↔ OVS (puerto 2), Lab-Victima ↔ OVS (puerto 1) |
| Control | gris punteado con flecha | OS-Ken → OVS (OpenFlow 1.3), procesador → OS-Ken (API de cuarentena) |
| Monitorización | ámbar discontinuo | OVS → Suricata (espejo `mon-exp` → `mon0`), Suricata → procesador (`eve.json`) |
| Administración | gris fino | anfitrión → cada VM (rodean Lab-Centinela para no confundirse con el tráfico) |

## Animación basada en datos reales

Un enlace experimental solo se anima cuando la **variación de los contadores OpenFlow** de su
puerto (consultados cada 5 s) da una tasa > 0,05 paquetes/s. La velocidad del trazo es
proporcional al logaritmo de la tasa y la etiqueta muestra el valor (p. ej. «29 paq/s»). Sin
tráfico, el enlace queda quieto. Con `prefers-reduced-motion` no hay animaciones.

## Cuarentena

Durante una cuarentena real, Lab-Cliente cambia a borde rojo con **candado**, su etiqueta muestra
**«EN CUARENTENA · N s»** (cuenta calculada con la hora del servidor) y su enlace experimental pasa
a rojo discontinuo con la etiqueta **«BLOQUEADO»**. La administración sigue visible y operativa.
Al recuperarse: transición breve en verde, evento en el panel y notificación.

## Interacción

Zoom (rueda o botones) · desplazamiento · centrar · pantalla completa · clic en nodo o enlace para
ver detalles (IPs, MAC, CPU/RAM, tráfico, contadores, descartes) · leyenda en el panel lateral.
Accesible desde Resumen (vista compacta) y Topología (vista completa).

## Vista isométrica 2.5D (por defecto)

Dibujos vectoriales originales (sin imágenes externas): estación del anfitrión KVM, puesto de estudiante
(Lab-Cliente), rack universitario + cilindro MySQL (Lab-Victima), servidor central con módulos OS-Ken,
procesador de alertas y Suricata, y switch OVS con 8 puertos y LED (Lab-Centinela). Cada VM es una plataforma
con borde verde (disponible), rojo (cuarentena) o gris discontinuo (sin conexión).

- **Partículas**: solo en enlaces con tráfico real; sentido según `rx_pps`/`tx_pps` del puerto OpenFlow;
  frecuencia `min(7, 0,7 + 2,4·log10(1+pps))` partículas/s. Sin tráfico (≤ 0,05 paq/s) el enlace queda quieto.
  LEDs de puerto con 3 niveles de actividad.
- **Cuarentena**: equipo rojo, candado con temporizador circular (hora de expiración del backend), enlace
  experimental cortado (✕) y rótulo «tráfico experimental bloqueado · gestión activa»; la red de gestión
  sigue dibujada. Al expirar: transición verde «✓ Conectividad restaurada».
- Zoom (rueda/botones), desplazamiento (arrastrar), capas, pantalla completa y detalle al hacer clic.
- `prefers-reduced-motion` desactiva las animaciones.
