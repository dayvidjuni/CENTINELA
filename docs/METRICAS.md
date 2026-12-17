# Métricas y rendimiento (fase 11)

## Recolección

El recolector de la API (`backend/centinela_api/core.py`) toma una muestra **cada 5 s** y la guarda
en su propia base SQLite (`/var/lib/centinela/api/centinela-api.db`, tabla `metricas(ts, serie, valor)`).

| Serie | Fuente | Unidad |
|---|---|---|
| `p{1,2,LOCAL,10}.{rx,tx}_pps` / `_Bps` | contadores OpenFlow de los puertos (controlador) | paquetes/s, bytes/s |
| `h.{vm}.cpu`, `h.{vm}.mem` | agentes (/proc) y psutil | % |
| `h.{vm}.exp_{rx,tx}_Bps` | contadores de la interfaz experimental | bytes/s |
| `h.{vm}.up`, `s.{servicio}@{vm}.up` | alcance del agente / `systemctl is-active` | 1 = activo |
| `suricata.pps` | estadísticas de captura de Suricata (cada 30 s) | paquetes/s |
| `ctl.packet_in_ps`, `ctl.flujos` | contadores del controlador | eventos/s, flujos |

**Tasas correctas**: se calculan con el tiempo real entre muestras. Si un contador retrocede (reinicio
del switch, de Suricata o de una VM) la muestra se descarta: **nunca hay tasas negativas** (verificado
reiniciando Suricata: 8 158 tasas en 24 h, 0 negativas).

**Retención**: 48 h de métricas (≈ 17 600 muestras, 1,6 MB) y 90 días de auditoría; limpieza
automática cada hora.

## Tiempos de seguridad

| Medida | Definición | Fuente |
|---|---|---|
| Tiempo de respuesta | detección del paquete por Suricata → política aplicada en el switch | procesador + controlador |
| Duración configurada | 15/30/60/120 s | configuración |
| Duración efectiva de la política | aplicada → finalizada (controlador) | controlador |
| Recuperación efectiva | fin de la política → el portal vuelve a responder **desde Lab-Cliente** | monitor de recuperación de la API |
| Interrupción efectiva | primer sondeo fallido → primer sondeo correcto (solo demostraciones) | monitor de la demostración |

El **monitor de recuperación** se activa en la API cuando a una cuarentena le quedan ≤ 6 s (o al
restaurar manualmente) y sondea el portal a través del agente de Lab-Cliente. No depende del
navegador ni de la persona que presenta. Las cuarentenas anteriores a su despliegue se muestran
como «no medida»: no se inventan valores.

## Revisión: modo paso a paso (observación del usuario)

En `scripts/demo_seguridad.sh --paso-a-paso` el tiempo de espera del expositor contaminaba dos
medidas (24,9 s de «recuperación» y 55,9 s de «aislamiento»). Confirmado con pausas simuladas y
corregido con un monitor independiente dentro de Lab-Cliente; las verificaciones posteriores al
marcador ya no esperan a la pausa. Resultado (`evidence/phase11/00_revision_mediciones_paso_a_paso.md`):

| Modo | Interrupción efectiva | Recuperación efectiva | Comprobación manual (informativa) |
|---|---|---|---|
| Automático | 31,0 s | 0,35 s | 1,4 s después del fin |
| Paso a paso, pausas de 8 s | 31,0 s | 0,06 s | 7,3 s |
| Paso a paso, pausas de 20 s | 30,7 s | 0,20 s | 55,9 s |

El dashboard aplica el mismo principio (prueba 4 de la fase 10: paso a paso con pausas de 8 s →
recuperación 93 ms).

## Vista Métricas

Intervalos 5 min, 15 min, 1 h y 24 h. Gráficas de paquetes y bytes por segundo, entrada y salida por
equipo, paquetes analizados por Suricata, alertas por periodo (apiladas por severidad) y por
severidad, cuarentenas del periodo, tiempos de respuesta y de recuperación, CPU y RAM por VM,
disponibilidad de servicios (% de muestras activas) y recursos de los componentes de seguridad.
Sin datos suficientes se muestra un estado vacío que explica por qué.

## Rendimiento medido

Latencia de la API vía túnel: mediana 1,5-52 ms, p95 máximo 55 ms. API: ≈ 130 MB de RAM.
