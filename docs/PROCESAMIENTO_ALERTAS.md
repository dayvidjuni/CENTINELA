# Fase 7 — Procesamiento de alertas

Componente Python independiente (`alerts/centinela_alerts/`, servicio `centinela-alerts` en
Lab-Centinela) que convierte las líneas de `eve.json` de Suricata en alertas de CENTINELA,
decide la política y la ejecuta.

```
eve.json ─► eve.py (lectura incremental) ─► normalize.py (validar + clasificar)
        ─► store.py (SQLite, deduplicado) ─► processor.py (política) ─► controller_client.py
                                                                     └► API del controlador (fase 8)
metrics.py ─► /var/lib/centinela/alerts/estado.json  (para la futura API REST / panel)
cli.py     ─► consultas en hora de Perú
```

## 1. Lectura robusta de `eve.json` (`eve.py`)

| Situación | Cómo se resuelve |
|---|---|
| Lectura incremental | Se guarda (inodo, desplazamiento) y se lee solo lo nuevo cada 0,25 s |
| Registro incompleto | Solo se procesan líneas terminadas en `\n`; si Suricata está escribiendo, se espera |
| Rotación (logrotate) | Si cambia el inodo de `eve.json`, se termina el fichero antiguo y se pasa al nuevo |
| Truncado (copytruncate) | Si el fichero es más corto que el desplazamiento, se vuelve al inicio |
| Reinicio del procesador | Se reanuda en la posición guardada; si el fichero rotó mientras estaba parado, se termina primero `eve.json.1` |

## 2. Duplicados, errores y validación

- **Duplicados**: cada línea se identifica por su SHA-256 (`huella`, columna `UNIQUE`). La alerta y
  la posición del lector se guardan **en la misma transacción**: tras una caída no se pierde ni se
  repite nada. Una relectura forzada de 4 000 bytes no creó ningún registro nuevo.
- **JSON inválido / eventos mal formados**: se cuentan, se guardan en la tabla `errores` y se
  continúa (nunca detienen el servicio).
- **Validación**: IPs válidas, puertos 0-65535, SID numérico, marca de tiempo válida, firma no vacía.
- **Privacidad**: se guarda la ruta HTTP **sin** parámetros (`?a=b` podría contener datos); nunca
  cookies, cabeceras, cuerpos ni payloads.
- **Relecturas peligrosas**: un evento de más de 120 s nunca provoca una cuarentena (por ejemplo,
  al arrancar por primera vez el procesador leyó un marcador de 8 minutos antes y lo **omitió**).
- **Recuperación**: si el servicio cae entre registrar una alerta y actuar, al arrancar procesa
  las alertas `pendiente`.

## 3. Modelo de datos (SQLite `/var/lib/centinela/alerts/centinela-seguridad.db`)

Separada de la base académica (MySQL en Lab-Victima). Tablas: `alertas`, `lector`,
`sensor_stats`, `errores`, `auditoria`. Fechas **siempre en UTC** (ISO 8601).

Campos de cada alerta: `id` (UUID), `fecha_evento_utc`, `fecha_ingesta_utc`, IP/puerto/MAC de
origen y destino, `protocolo`, `sid`/`gid`/`rev`, `descripcion`, `categoria`, `severidad`,
`politica`, `estado`, `accion`, `accion_duracion_s`, `resultado`, `cuarentena_id`, `revision`,
`tiempo_procesamiento_ms`, `latencia_deteccion_ms`, `latencia_politica_ms`, `http_host`, `http_ruta`.

## 4. Clasificación

| Origen | Política | Severidad | Estado resultante |
|---|---|---|---|
| SID 9100001 | informativa | baja | `registrada` |
| SID 9100002 | advertencia | media | `en_revision` (revisión = 1) |
| SID 9100003 | cuarentena | alta | `mitigada` / `agrupada` / `rechazada` / `omitida` |
| Resto (ET Open) | observacion | según Suricata (1 alta, 2 media, 3-4 baja) | `observada` |

Configuración: `/etc/centinela/alerts.yaml` (validada al arrancar: una regla con política
`cuarentena` debe estar en `quarantine_authorized_sids` o el servicio no arranca).

## 5. Métricas (`estado.json`, cada 5 s)

Solo valores **medidos**. Lo que aún no se mide se indica explícitamente como `no_disponible` o
con una explicación (por ejemplo, la recuperación efectiva se mide en la demostración).

- Eventos totales, por severidad, categoría, política y estado; marcados para revisión.
- Equipos del inventario e IPs observadas.
- Cuarentenas activas y finalizadas; aplicadas, restauraciones automáticas y manuales, rechazadas,
  duplicadas, reconciliaciones (desde el controlador).
- Tiempos: evento→ingesta, evento→política aplicada, procesamiento por alerta, aplicación OpenFlow.
- Sensor: paquetes capturados/descartados/decodificados, bytes, alertas del motor, flujos TCP.
- Estado del controlador; CPU y RAM de Suricata, controlador, procesador y sistema.

## 6. Hora de Perú

Se almacena en UTC y se presenta en `America/Lima` (UTC−5) en `scripts/alertas.sh` y
`scripts/cuarentena.sh`. Ejemplo verificado: UTC 15:55 → Perú 10:55.

## 7. Operación

`scripts/deploy_alerts.sh` · `scripts/alertas.sh [N] [--json]` · `scripts/security_status.sh [--json]`
· pruebas `scripts/test_fase7.sh` (23 unitarias en anfitrión y VM + integración).
