# API REST de CENTINELA (fase 9)

API versionada `/api/v1` (FastAPI 0.168 + Uvicorn) que **centraliza** el acceso a la
infraestructura real. No duplica el controlador, el procesador ni el motor de políticas: los
consulta mediante sus interfaces existentes.

```
Navegador ─SSH (red de gestión)→ Lab-Centinela 127.0.0.1:8090  centinela-api (usuario sin privilegios)
                                     ├─ controlador OS-Ken   127.0.0.1:8080 (GET; restauración con token interno)
                                     ├─ procesador de alertas  SQLite en modo SOLO LECTURA + estado.json
                                     ├─ agentes ligeros        192.168.150.20/30:9110 (token; solo desde Centinela)
                                     └─ métricas locales       psutil + systemctl
```

## Módulos (etiquetas OpenAPI)

| Módulo | Rutas | Fuente real |
|---|---|---|
| Autenticación | `POST /auth/login`, `GET /auth/sesion`, `POST /auth/logout` | usuarios con hash scrypt |
| Estado general | `GET /estado` | todas (indicadores principales) |
| Topología | `GET /topologia` | inventario + estado vivo + tasas de puertos |
| Dispositivos | `GET /dispositivos` | agentes y psutil |
| Controlador | `GET /controlador` | `/v1/status`, `/health` del controlador |
| Flujos OpenFlow | `GET /flujos` | `/v1/flows` (clasificados: table-miss, reenvío, cuarentena…) |
| Puertos | `GET /puertos` | `/v1/ports` + tasas calculadas |
| Tráfico | `GET /trafico?rango=` | histórico propio (muestras cada 5 s) |
| Alertas | `GET /alertas`, `GET /alertas/{id}` | BD del procesador (solo lectura) |
| Cuarentenas | `GET /cuarentenas`, `POST /cuarentenas/restaurar` | controlador (restauración autorizada) |
| Políticas | `GET /politicas` | `alerts.yaml` + controlador |
| Métricas | `GET /metricas?rango=` | histórico propio + BD de alertas |
| Historial | `GET /historial?tipo=eventos\|auditoria\|cuarentenas\|demostraciones` | controlador y BD propia |
| Demostraciones | `GET /demostraciones/actual`, `POST /demostraciones`, `POST …/continuar`, `POST …/cancelar` | motor de demostraciones |
| Reportes | `GET /reportes/{alertas\|cuarentenas\|metricas\|demostraciones\|estado}?formato=csv\|json` | todas |

Tiempo real: `WS /api/v1/ws` (mensaje `vivo` cada segundo con cuarentenas, marca de alertas,
demostración y **hora del servidor**; mensajes `demo` y `recuperacion` al instante).
Especificación: `GET /api/v1/openapi.json` (requiere sesión; copia en `evidence/phase9/openapi.json`).
No se usa Swagger UI porque depende de un CDN.

## Seguridad

| Control | Implementación |
|---|---|
| Autenticación | Usuarios `admin` y `observador` con hash scrypt en `/etc/centinela/dashboard-users.json`; contraseñas solo en `infrastructure/secrets/` del anfitrión |
| Sesiones | Token aleatorio en cookie `HttpOnly`, `SameSite=Strict`; en la BD solo su SHA-256; caducidad por inactividad (2 h) y absoluta (12 h) |
| Permisos | `observador`: solo lectura. `admin`: además demostraciones y restauración manual |
| CSRF | Toda escritura exige `X-CSRF-Token` ligado a la sesión |
| Orígenes | Solo `http://127.0.0.1:8090` y `http://localhost:8090` (login, escrituras y WebSocket) |
| Fuerza bruta | 5 fallos por usuario e IP en 5 min → 429 |
| Validación | Pydantic y `Literal`: escenarios cerrados, objetivo de restauración fijo (`lab-cliente`), orden por lista blanca, filtros parametrizados (nunca SQL concatenado), paginación ≤ 200 |
| Sin ejecución arbitraria | La API no ejecuta órdenes. Los marcadores los envía el agente de Lab-Cliente con destinos y peticiones **fijos en su código** |
| Secretos | Tokens internos (controlador, agentes) nunca llegan al navegador (verificado: 0 apariciones) |
| Auditoría | Inicio y cierre de sesión, intentos fallidos, demostraciones, restauraciones y exportaciones con usuario e IP |
| Exposición | Escucha en 127.0.0.1; inaccesible desde Cliente, Víctima o anfitrión sin el túnel administrativo |
| Cabeceras | CSP `default-src 'self'`, `X-Frame-Options DENY`, `nosniff`, `no-referrer`, `Cache-Control: no-store` en la API |
| Servicio | systemd endurecido: sin capacidades, `ProtectSystem=strict`, solo escribe en `/var/lib/centinela/api` |

Errores uniformes: `{"error": "mensaje", "codigo": 4xx}`; validación: `{"error": "Datos no válidos", "campos": […]}`.

## Paginación, filtros y orden (alertas)

`/alertas?q=&severidad=alta,media&desde=ISO&hasta=ISO&dispositivo=lab-cliente&tipo=demostracion|otros`
`&estado=&ordenar=fecha|severidad|sid|estado|origen&dir=asc|desc&pagina=1&por_pagina=25`
→ `{items, total, pagina, por_pagina, paginas, filtros, orden}`.

## Despliegue y uso

```bash
scripts/deploy_agents.sh     # agentes en Víctima y Cliente
scripts/build_frontend.sh    # compila el dashboard (offline)
scripts/deploy_api.sh        # API + dashboard en Lab-Centinela
scripts/dashboard.sh start   # túnel → http://127.0.0.1:8090/
.venv-api/bin/python scripts/api_cli.py GET /estado   # cliente de línea de órdenes
```
