# Modo demostración del dashboard

Pantalla pensada para la exposición: textos grandes, pantalla completa y cada paso confirmado por
el backend con datos reales. Equivale a `scripts/demo_seguridad.sh` y aplica sus mismas reglas.

## Cómo usarla

1. `scripts/dashboard.sh start` y abre <http://127.0.0.1:8090/> en Firefox (usuario `admin`;
   contraseña con `scripts/dashboard.sh credenciales`).
2. (Opcional) `scripts/portal_tunnel.sh start` para enseñar el portal en otra pestaña: su indicador
   se pondrá en rojo durante la cuarentena.
3. Menú **Demostración** → **Pantalla completa** → elige el escenario.

| Botón | Qué hace |
|---|---|
| Demostración completa | estado → evento informativo → advertencia → marcador de cuarentena → detección → política → aplicación → aislamiento → cuenta regresiva → recuperación → resultado |
| Completa paso a paso | igual, pero se detiene **antes de cada evento** para explicarlo (botón **Continuar**) |
| Escenario de cuarentena | solo el marcador autorizado y la recuperación |
| Evento informativo / Advertencia | un único marcador benigno |
| Comprobar estado inicial | servicios, switch y agentes |

## Etapas visibles

1 Estado del laboratorio · 2 Eventos informativo y de advertencia · 3 Evento generado ·
4 Detección de Suricata · 5 Evaluación de política · 6 Aplicación de cuarentena ·
7 Cuenta regresiva (círculo SVG) · 8 Recuperación automática · 9 Resultado final con tiempos.

Una etapa se marca **solo cuando el backend la confirma** (alerta en la base, cuarentena con
barrera OpenFlow, monitor que observa la caída y la vuelta del portal…).

## Garantías

- **Escenarios cerrados**: la API solo acepta `estado`, `info`, `advertencia`, `cuarentena` y
  `completa`. Los marcadores los envía el agente de Lab-Cliente por la red experimental con destinos
  fijos en su código. No hay direcciones ni órdenes suministradas por el navegador.
- **Una demostración a la vez** (HTTP 409 si se intenta otra) y nunca si ya hay una cuarentena activa.
- **Independiente del navegador**: se ejecuta en el servidor; cerrar la pestaña no la interrumpe y
  la cuarentena caduca sola en el switch. Cancelar restaura a Lab-Cliente de inmediato.
- **Mediciones independientes del ritmo del expositor**: monitor propio (sondeo ≈ cada 0,1 s
  desde Lab-Cliente) y verificaciones posteriores al marcador sin pausas.

## Resultado real (demostración completa desde el dashboard, cuarentena de 60 s)

Detección 126 ms · procesamiento 9,8 ms · detección → política 132 ms · OpenFlow 3,6 ms ·
orden → aislamiento 146 ms · duración efectiva 60,4 s · interrupción efectiva 60,9 s ·
**recuperación efectiva 0,70 s** · 160 sondeos del monitor (`evidence/phase10/demo_dashboard_completa.json`).
