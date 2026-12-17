# Dashboard de CENTINELA (fase 10)

Aplicación web React 19 + TypeScript + Vite, servida por la API desde Lab-Centinela y **100 %
offline**: tipografías Inter y JetBrains Mono locales (@fontsource), iconos lucide-react, gráficas
Recharts y topología Cytoscape.js, todo desde `offline/npm/cache`.

## Abrirlo

```bash
cd ~/Escritorio/"FINAL ADMIN"
scripts/dashboard.sh start          # → http://127.0.0.1:8090/
scripts/dashboard.sh credenciales   # usuario y contraseña de demostración (solo en tu terminal)
scripts/dashboard.sh stop
```

El túnel va del anfitrión a Lab-Centinela por la red de **administración**: no pasa por
Lab-Cliente, así que el panel sigue funcionando durante una cuarentena (verificado).

## Identidad visual

- Nombre **CENTINELA** · subtítulo *Plataforma de seguridad y administración SDN*.
- Logotipo SVG propio (`frontend/src/components/Logo.tsx`, `public/favicon.svg`): una «C» abierta
  formada por un arco de red con tres nodos y un ojo central (vigilancia). Sin escudos ni candados genéricos.
- Paleta: fondo `#F5F5F2`, superficies blancas, menú `#202321`, primario `#D96028` (oscurecido a
  `#C9541F` en textos y botones para contraste AA), verde `#27815B`, ámbar `#D69A27` (texto
  `#A8761A`), rojo `#C73E3E`, bordes `#E2E4DE`. Texto secundario ajustado a `#62675F` (AA).
- Estados siempre con **icono + texto** además del color (accesible y legible en proyector).

## Estructura

Menú lateral plegable (Alt+0) · navegación con Alt+1…9 · barra superior con hora de Perú
sincronizada con el servidor, indicador de conexión (*En vivo* / *Sondeo HTTP* / *Reconectando*),
rol de la sesión, aviso de cuarentena y centro de notificaciones.

| Vista | Contenido |
|---|---|
| Resumen | estado general, 4 indicadores (valor, unidad, contexto, variación solo con historial suficiente), topología, eventos recientes, tráfico, servicios, distribución de alertas |
| Topología | ver `docs/TOPOLOGIA_INTERACTIVA.md` |
| Dispositivos | las 3 VMs: IPs, MAC, estado (disponible / sin conexión / en cuarentena / desconocido), CPU, RAM, tráfico, actividad, servicios; panel lateral con interfaces y gráficas |
| Alertas | búsqueda, severidad, fechas (hora de Perú), dispositivo, tipo, orden, paginación, CSV/JSON; detalle con línea temporal Detección → Procesamiento → Decisión → Aplicación → Recuperación |
| Cuarentenas | cuenta regresiva circular SVG con tiempo del servidor, estado real de los flujos, restauración manual con confirmación (solo admin), historial con duración efectiva y recuperación medida |
| Métricas | ver `docs/METRICAS.md` |
| Historial | eventos del controlador, cuarentenas, demostraciones y auditoría |
| Demostración | ver `docs/MODO_DEMOSTRACION.md` |
| Reportes | CSV, JSON y vista imprimible (guardar como PDF) |

## Tiempo real

WebSocket con reconexión exponencial (1 → 15 s) y latido cada 20 s. Mientras se reconecta, la
interfaz cambia a **sondeo HTTP cada 3 s**, de modo que los datos nunca se congelan. Medido:
tras reiniciar la API, la interfaz se recuperó en 0,9 s sin volver a iniciar sesión.

## Calidad verificada

Capturas reales con Firefox sin ventana (protocolo Marionette, sin descargas) en 1366×768,
1600×900 y 1920×1080 (`evidence/phase10/screenshots/`). Problemas visuales detectados en las
capturas y corregidos: topología demasiado pequeña, bucle del puerto LOCAL, enlaces de
administración que atravesaban Lab-Centinela, etiqueta del cliente en cuarentena sobre el candado,
controles de capas solapados con el grafo, leyenda sobre un nodo, tasas «—» al arrancar
(ahora «calculando…»), columna de acciones demasiado alta, eje Y partido y columnas cortadas a 1366 px.

## Mejoras visuales (rama `mejoras-visuales`)

- **Topología isométrica 2.5D** (SVG/React propio, `frontend/src/topology/Isometrica.tsx`): vista por
  defecto en *Resumen* y *Topología*; la clásica (Cytoscape) sigue disponible con el selector
  *Isométrica / Clásica* (se guarda en `localStorage` `centinela.vista`). Detalle en
  `docs/TOPOLOGIA_INTERACTIVA.md`.
- **Modo exposición** (`#/exposicion`, `frontend/src/pages/Exposicion.tsx`): pantalla completa sin menú,
  indicadores grandes, topología isométrica protagonista, 8 etapas (Red operativa → Resultados) que se marcan
  solo cuando el servidor confirma cada paso, componente responsable resaltado, cronología con horas reales.
  «Explicar» reproduce la última demostración registrada (señalizada como REPRODUCCIÓN EXPLICATIVA; no
  actúa sobre el sistema). Al terminar una demostración real, pantalla de resultados con los tiempos medidos
  (`demo.tiempos`): detección, procesamiento, aplicación OpenFlow, respuesta total, duración efectiva,
  recuperación, administración disponible, portal recuperado, comprobaciones superadas.
- Capturas revisadas a 1366×768 y 1920×1080 en `evidence/visual_final/` (`scripts/exposicion_capturas.py`
  lanza una demostración real y captura cuarentena, recuperación y resultados).
