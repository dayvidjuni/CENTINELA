# Errores encontrados y soluciones — phase5 (2026-12-16)

| Problema | Causa | Solución |
|---|---|---|
| Nginx seguía en `0.0.0.0:80` tras desplegar | `reload` no reabre sockets al cambiar `listen` | El instalador usa `restart` |
| Faltaban cabeceras de seguridad en `/` | En Nginx, un `add_header` en `location` anula los del `server` | `expires -1` en lugar de `add_header` |
| Prueba de límite de intentos con códigos "pegados" | Falta de salto de línea en la salida de curl | Corrección del script de prueba |
| Captura en blanco de la portada | Ambas vistas ocultas hasta que el JS comprobaba la sesión | El formulario de acceso es visible desde el inicio |
| Tras cerrar sesión aparecía "Tu sesión ha finalizado" en rojo | `location.hash=""` disparaba `hashchange` y una petición sin sesión | `history.replaceState` + no navegar sin sesión; mensaje informativo verde |
