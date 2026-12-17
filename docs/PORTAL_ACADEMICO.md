# Portal Académico — Universidad de Pinoalto (ficticia)

Servicio universitario de demostración que CENTINELA debe **proteger y mantener disponible**.
Se ejecuta en Lab-Victima y solo es accesible por la red experimental (10.10.0.10).

## 1. Arquitectura

```
Lab-Cliente ──HTTP──► Nginx 10.10.0.10:80 ──/api/──► Uvicorn+FastAPI 127.0.0.1:8000 ──socket──► MySQL 127.0.0.1
                        └─ /static/ (HTML, CSS, JS, SVG locales)
```

| Capa | Tecnología | Detalle |
|---|---|---|
| Interfaz | HTML + CSS + JavaScript propios | Sin frameworks ni CDN; tipografías del sistema |
| Proxy | Nginx | Solo IP experimental, cabeceras de seguridad, `allow 10.10.0.0/24` |
| API | FastAPI 0.168 + Uvicorn (1 proceso) | systemd `portal-academico`, usuario `portal` sin privilegios |
| Datos | MySQL 8.0 + SQLAlchemy 2.1 + PyMySQL | Conexión por socket Unix, `bind-address=127.0.0.1` |

## 2. Funcionalidades

Inicio de sesión · panel del estudiante (cursos, créditos, promedio ponderado, próxima clase,
notas recientes) · mis cursos · calificaciones (escala vigesimal 0–20, aprobatoria 10.5) ·
horario semanal · perfil · cierre de sesión · indicador de disponibilidad (consulta `/api/health`
cada 5 s y muestra la latencia de la base de datos).

Capturas reales: `evidence/phase5/capturas/` (escritorio y móvil).

## 3. Base de datos `portal_academico`

| Tabla | Contenido | Filas demo |
|---|---|---|
| `usuarios` | usuario, hash scrypt, rol, estudiante, último acceso | 5 |
| `estudiantes` | código, nombres, programa, ciclo, asesor | 4 |
| `cursos` | código, nombre, créditos, docente, color | 8 |
| `matriculas` | estudiante × curso × periodo (2026-II) | 18 |
| `calificaciones` | evaluación, peso, nota (CHECK 0–20) | 90 |
| `horarios` | día, hora inicio/fin (CHECK), aula, tipo | 16 |
| `sesiones` | SHA-256 del token, caducidad | variable |

Datos **ficticios y reproducibles** (semilla fija en `portal/manage.py`), correos en el dominio
reservado `.example`. Regenerar: `scripts/init_portal_db.sh --reset`.

### Usuarios de demostración (credenciales ficticias)

`ana.quispe`, `luis.mamani`, `carla.rojas`, `diego.flores` — contraseña de demostración
`Pinoalto2026` (configurable con `PORTAL_DEMO_PASSWORD` antes de inicializar la BD).

## 4. Seguridad aplicada (y cómo defenderla)

| Práctica | Implementación |
|---|---|
| Hash seguro de contraseñas | `scrypt` (N=2¹⁴, r=8, p=1, sal aleatoria de 16 B) de la biblioteca estándar |
| Consultas parametrizadas | SQLAlchemy ORM: nunca se concatena SQL con datos del usuario |
| Validación de entradas | Pydantic (`usuario` solo `[a-z0-9._-]`, longitudes máximas); el error 422 no devuelve lo enviado |
| Sesiones | Token aleatorio de 256 bits en cookie `HttpOnly` + `SameSite=Strict`; en la BD solo su SHA-256; caducidad por inactividad (30 min) y absoluta (8 h) |
| CSRF | SameSite=Strict **y** cabecera obligatoria `X-Requested-With` en peticiones que cambian estado |
| Fuerza bruta | 5 fallos por usuario+IP en 5 min → HTTP 429 |
| Enumeración de usuarios | Mismo mensaje y mismo coste de cálculo (hash ficticio) exista o no el usuario |
| Privilegios mínimos MySQL | `portal_app`: solo SELECT, salvo `sesiones` (CRUD) y `usuarios.ultimo_acceso` (UPDATE); `portal_admin` solo para migraciones |
| Secretos | Generados dentro de la VM en `/etc/portal-academico/` (0640/0600); nunca en el repositorio |
| Registros | Se registra usuario e IP de cada intento, **nunca** contraseñas ni tokens (verificado: 0 apariciones) |
| Cabeceras HTTP | CSP `default-src 'self'`, `X-Frame-Options DENY`, `nosniff`, `Referrer-Policy` |
| Interfaz | Los datos se insertan con `textContent` (no `innerHTML`) → sin XSS por datos |
| Exposición de red | Nginx solo en 10.10.0.10; API y MySQL solo locales; servicio systemd endurecido |

Limitación consciente: el laboratorio usa HTTP sin TLS (red cerrada y sin Internet); por eso
la cookie no lleva `Secure` (`PORTAL_COOKIE_SECURE=true` lo activaría con HTTPS).

## 5. Operación

| Tarea | Comando (desde el anfitrión) |
|---|---|
| Desplegar / actualizar | `scripts/deploy_portal.sh` (`--reset-db` para regenerar datos) |
| Inicializar BD | `scripts/init_portal_db.sh [--reset]` |
| Pruebas | `scripts/test_fase5.sh [--reboot]` |
| Registros | `scripts/logs.sh portal|nginx|mysql` |
| Ver en el navegador | `scripts/portal_tunnel.sh start` → <http://127.0.0.1:8088/> |
| Capturas | `/usr/bin/python3.12 scripts/portal_capturas.py` |
