#!/usr/bin/env bash
# Pruebas de la fase 5 (Portal Académico) sobre la red REAL. Las peticiones HTTP salen de
# Lab-Cliente por la red experimental (atravesando br-exp/OpenFlow).
#   scripts/test_fase5.sh            → pruebas funcionales y de seguridad
#   scripts/test_fase5.sh --reboot   → además reinicia Lab-Victima y comprueba persistencia
# Evidencias: evidence/phase5/NN_*.txt y evidence/phase5/resumen_pruebas.txt
set -uo pipefail
source "$(dirname "$0")/lib.sh"
EV="$ROOT/evidence/phase5"; mkdir -p "$EV"
V=lab-victima; K=lab-cliente; C=lab-centinela
URL=http://10.10.0.10
DEMO_PW=${PORTAL_DEMO_PASSWORD:-Pinoalto2026}      # contraseña FICTICIA de demostración
REBOOT=0; [[ "${1:-}" == "--reboot" ]] && REBOOT=1
RES=(); ok=0; ko=0
res() { if [[ $2 == 0 ]]; then pass "$1 — $3"; RES+=("PASA  | $1 | $3"); ok=$((ok+1))
        else nopass "$1 — $3"; RES+=("FALLA | $1 | $3"); ko=$((ko+1)); fi; }
save() { sed 's/\x1b\[[0-9;]*m//g' > "$EV/$1"; }
# kc <args curl>  → curl ejecutado en Lab-Cliente; devuelve "CODE\nBODY"
kc() { vm $K "curl -s --max-time 8 -w '\n%{http_code}' $*"; }
code() { tail -1 <<<"$1"; }
body() { sed '$d' <<<"$1"; }
J='-H "Content-Type: application/json" -H "X-Requested-With: portal"'

log "1. Servicios y puertos en Lab-Victima"
{ echo "# $(date -Is)"; vm $V 'for s in mysql portal-academico nginx; do echo "$s: $(systemctl is-active $s) / $(systemctl is-enabled $s)"; done; sudo ss -ltnp | grep -E "nginx|mysqld|uvicorn"'; } | save 01_servicios_puertos.txt
f=$EV/01_servicios_puertos.txt
act=$(grep -c 'active / enabled' "$f")
nginx_ok=$(grep nginx "$f" | grep -v '10.10.0.10:80' | grep -c LISTEN)
db_ok=$(grep mysqld "$f" | grep -vc '127.0.0.1')
app_ok=$(grep uvicorn "$f" | grep -vc '127.0.0.1:8000')
res "1 Servicios y puertos" "$([[ $act == 3 && $nginx_ok == 0 && $db_ok == 0 && $app_ok == 0 ]]; echo $?)" "3 servicios activos y habilitados; Nginx solo en 10.10.0.10:80; API y MySQL solo en 127.0.0.1"

log "2. Disponibilidad desde Lab-Cliente (red experimental)"
r=$(kc "$URL/api/health"); h=$(body "$r")
p=$(kc "$URL/"); css=$(kc -o /dev/null "$URL/static/css/portal.css"); js=$(kc -o /dev/null "$URL/static/js/app.js")
hdr=$(vm $K "curl -sI $URL/")
{ echo "# $(date -Is)"; echo "## GET /api/health → $(code "$r")"; echo "$h" | jq .; echo "## GET / → $(code "$p")"; body "$p" | grep -o '<title>.*</title>'
  echo "## Recursos estáticos: css $(code "$css"), js $(code "$js")"; echo "## Cabeceras de seguridad"; echo "$hdr"; } | save 02_disponibilidad_http.txt
res "2 Portal accesible desde Lab-Cliente" "$([[ $(code "$r") == 200 && $(jq -r .base_datos <<<"$h") == ok && $(code "$p") == 200 && $(code "$css") == 200 && $(code "$js") == 200 ]]; echo $?)" "health 200 (BD ok), index/css/js 200"
nh=$(grep -ciE '^(content-security-policy|x-frame-options|x-content-type-options|referrer-policy):' <<<"$hdr")
res "3 Cabeceras de seguridad" "$([[ $nh == 4 ]]; echo $?)" "CSP, X-Frame-Options, nosniff, Referrer-Policy ($nh/4)"

log "4. Autenticación y sesión"
vm $K 'rm -f /tmp/cj'
bad=$(kc "$J -X POST -d '{\"usuario\":\"ana.quispe\",\"password\":\"incorrecta\"}' $URL/api/login")
sqli=$(kc "$J -X POST -d '{\"usuario\":\"x'\\'' OR 1=1 -- \",\"password\":\"a\"}' $URL/api/login")
nocsrf=$(kc "-H 'Content-Type: application/json' -X POST -d '{\"usuario\":\"ana.quispe\",\"password\":\"$DEMO_PW\"}' $URL/api/login")
noauth=$(kc "$URL/api/courses")
good=$(vm $K "curl -s -c /tmp/cj -D - -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -H 'X-Requested-With: portal' -X POST -d '{\"usuario\":\"ana.quispe\",\"password\":\"$DEMO_PW\"}' $URL/api/login")
cookie=$(grep -i '^set-cookie' <<<"$good")
{ echo "# $(date -Is)"
  echo "## Contraseña incorrecta → $(code "$bad")"; body "$bad"
  echo "## Entrada maliciosa (intento de inyección SQL en el usuario) → $(code "$sqli")"; body "$sqli"
  echo "## Sin cabecera anti-CSRF → $(code "$nocsrf")"; body "$nocsrf"
  echo "## Sin sesión GET /api/courses → $(code "$noauth")"; body "$noauth"
  echo "## Credenciales de demostración correctas → $(tail -1 <<<"$good")"
  echo "$cookie" | sed -E 's/portal_session=[^;]+/portal_session=<token omitido>/'; } | save 03_autenticacion.txt
res "4 Contraseña incorrecta rechazada" "$([[ $(code "$bad") == 401 ]]; echo $?)" "HTTP $(code "$bad"), mensaje genérico"
res "5 Validación de entradas" "$([[ $(code "$sqli") == 422 && $(body "$sqli") != *"OR 1=1"* ]]; echo $?)" "inyección rechazada con 422 sin reflejar la entrada"
res "6 Protección CSRF" "$([[ $(code "$nocsrf") == 403 ]]; echo $?)" "POST sin X-Requested-With → HTTP $(code "$nocsrf")"
res "7 Rutas protegidas sin sesión" "$([[ $(code "$noauth") == 401 ]]; echo $?)" "HTTP $(code "$noauth")"
res "8 Inicio de sesión y cookie segura" "$([[ $(tail -1 <<<"$good") == 200 && $cookie == *HttpOnly* && $cookie == *SameSite=strict* ]]; echo $?)" "HTTP 200, cookie HttpOnly + SameSite=Strict"

log "9. Funcionalidades del estudiante"
{ echo "# $(date -Is) — sesión de ana.quispe (datos ficticios)"
  for ep in me dashboard courses grades schedule; do
    r=$(kc "-b /tmp/cj $URL/api/$ep"); echo "## GET /api/$ep → $(code "$r")"; body "$r" | jq -c . | cut -c1-900; done; } | save 04_funcionalidades.txt
f=$EV/04_funcionalidades.txt
me=$(kc "-b /tmp/cj $URL/api/me" | sed '$d'); cs=$(kc "-b /tmp/cj $URL/api/courses" | sed '$d')
gr=$(kc "-b /tmp/cj $URL/api/grades" | sed '$d'); sc=$(kc "-b /tmp/cj $URL/api/schedule" | sed '$d')
db=$(kc "-b /tmp/cj $URL/api/dashboard" | sed '$d')
n200=$(grep -c '→ 200' "$f")
res "9 Perfil" "$([[ $(jq -r .estudiante.codigo <<<"$me") == 2023100142 ]]; echo $?)" "código $(jq -r .estudiante.codigo <<<"$me"), $(jq -r .estudiante.programa <<<"$me")"
res "10 Cursos" "$([[ $(jq '.cursos|length' <<<"$cs") == 5 ]]; echo $?)" "$(jq '.cursos|length' <<<"$cs") cursos en $(jq -r .periodo <<<"$cs")"
res "11 Calificaciones" "$([[ $(jq '[.cursos[].evaluaciones|length]|add' <<<"$gr") == 25 && $(jq '[.cursos[].promedio]|map(select(.!=null))|length' <<<"$gr") == 5 ]]; echo $?)" "$(jq '[.cursos[].evaluaciones|length]|add' <<<"$gr") evaluaciones, promedios calculados"
res "12 Horarios" "$([[ $(jq '.sesiones|length' <<<"$sc") == 10 ]]; echo $?)" "$(jq '.sesiones|length' <<<"$sc") sesiones semanales"
res "13 Panel de estudiante" "$([[ $n200 == 5 && $(jq .creditos <<<"$db") -gt 0 ]]; echo $?)" "5/5 endpoints 200; $(jq .creditos <<<"$db") créditos, promedio $(jq .promedio_ponderado <<<"$db")"

log "14. Cierre de sesión"
lo=$(kc "-b /tmp/cj -c /tmp/cj $J -X POST $URL/api/logout"); after=$(kc "-b /tmp/cj $URL/api/me")
echo "logout → $(code "$lo"); /api/me después → $(code "$after")" | save 05_cierre_sesion.txt
res "14 Cierre de sesión" "$([[ $(code "$lo") == 200 && $(code "$after") == 401 ]]; echo $?)" "logout 200, sesión invalidada (401)"

log "15. Limitación de intentos fallidos"
codes=$(for i in 1 2 3 4 5 6; do echo "$(kc "$J -X POST -d '{\"usuario\":\"luis.mamani\",\"password\":\"mal$i\"}' $URL/api/login" | tail -1)"; done | tr '\n' ' ')
echo "Intentos fallidos consecutivos para luis.mamani: $codes" | save 06_limite_intentos.txt
res "15 Limitación de intentos" "$([[ $codes == "401 401 401 401 401 429 " ]]; echo $?)" "códigos: $codes"
vm $V 'sudo systemctl restart portal-academico'   # reinicia el contador en memoria para otras pruebas
for _ in $(seq 15); do vm $V 'curl -sf http://127.0.0.1:8000/api/health >/dev/null' && break; sleep 1; done

log "16. Base de datos: datos reales, hashing y privilegios mínimos"
{ echo "# $(date -Is)"
  vm $V "sudo mysql -t portal_academico -e \"SELECT 'usuarios' tabla, COUNT(*) filas FROM usuarios UNION ALL SELECT 'estudiantes',COUNT(*) FROM estudiantes UNION ALL SELECT 'cursos',COUNT(*) FROM cursos UNION ALL SELECT 'matriculas',COUNT(*) FROM matriculas UNION ALL SELECT 'calificaciones',COUNT(*) FROM calificaciones UNION ALL SELECT 'horarios',COUNT(*) FROM horarios UNION ALL SELECT 'sesiones',COUNT(*) FROM sesiones;\""
  echo "## Contraseñas almacenadas (solo prefijo del hash scrypt)"; vm $V "sudo mysql -t portal_academico -e 'SELECT usuario, rol, LEFT(password_hash,24) AS hash_prefijo, LENGTH(password_hash) AS longitud FROM usuarios;'"
  echo "## Sesiones: solo se guarda SHA-256 del token"; vm $V "sudo mysql -t portal_academico -e 'SELECT id, LENGTH(token_hash) AS len_hash, creada_en, expira_en FROM sesiones;'"
  echo "## Privilegios del usuario de la aplicación"; vm $V "sudo mysql -N -e \"SHOW GRANTS FOR 'portal_app'@'localhost'\""
  echo "## Intento de escritura no autorizada con el usuario de la aplicación"
  vm $V 'sudo bash -c "set -a; . /etc/portal-academico/portal.env; f=\$(mktemp); chmod 600 \$f; printf \"[client]\nuser=%s\npassword=%s\n\" \$PORTAL_DB_USER \$PORTAL_DB_PASSWORD > \$f;
     mysql --defaults-extra-file=\$f portal_academico -e \"UPDATE calificaciones SET nota=20 WHERE id=1\" 2>&1; echo rc=\$?;
     mysql --defaults-extra-file=\$f portal_academico -e \"DROP TABLE horarios\" 2>&1; echo rc=\$?; rm -f \$f"'
  echo "## Usuarios MySQL y su origen permitido"; vm $V "sudo mysql -t -e \"SELECT user, host, plugin FROM mysql.user WHERE user LIKE 'portal%';\""; } | save 07_base_datos.txt
f=$EV/07_base_datos.txt
denied=$(grep -c 'command denied' "$f"); scrypt=$(grep -c 'scrypt\$16384' "$f")
res "16 MySQL con datos reales" "$(grep -qE '\| calificaciones +\| +90 \|' "$f"; echo $?)" "90 calificaciones, 18 matrículas, 16 horarios, 4 estudiantes"
res "17 Contraseñas con scrypt" "$([[ $scrypt == 5 ]]; echo $?)" "$scrypt/5 usuarios con hash scrypt (sin texto plano)"
res "18 Privilegios mínimos (portal_app)" "$([[ $denied == 2 ]]; echo $?)" "UPDATE de notas y DROP TABLE denegados"

log "19. Exposición de red: portal solo por la red experimental, MySQL solo local"
{ echo "# $(date -Is)"
  echo "## Anfitrión → 192.168.150.20:80 (mgmt)"; curl -s -o /dev/null -w '%{http_code}\n' --max-time 4 http://192.168.150.20/ ; echo "rc=$?"
  echo "## Lab-Centinela → 192.168.150.20:80 (mgmt)"; vm $C 'curl -s -o /dev/null --max-time 4 http://192.168.150.20/; echo rc=$?'
  echo "## Lab-Centinela → 10.10.0.10:80 (experimental)"; vm $C 'curl -s -o /dev/null -w "HTTP %{http_code}\n" --max-time 4 http://10.10.0.10/api/health'
  echo "## Lab-Cliente → 10.10.0.10:3306 y :8000 (MySQL y API interna)"; vm $K 'nc -z -w2 10.10.0.10 3306; echo "3306 rc=$?"; nc -z -w2 10.10.0.10 8000; echo "8000 rc=$?"'; } | save 08_exposicion_red.txt
f=$EV/08_exposicion_red.txt
blocked=$(grep -cE '^rc=[1-9]|(3306|8000) rc=[1-9]' "$f")
res "19 Portal solo por red experimental" "$([[ $blocked -ge 4 && $(grep -c 'HTTP 200' "$f") == 1 ]]; echo $?)" "mgmt :80 cerrado (anfitrión y Centinela); MySQL/API interna inaccesibles; acceso por 10.10.0.10 OK"

log "20. El tráfico del portal atraviesa la SDN"
a=$(vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp' | grep 'in_port=2,dl_src=52:54:00:ce:02:1e,dl_dst=52:54:00:ce:01:14' | grep -o 'n_packets=[0-9]*' | cut -d= -f2)
vm $C 'sudo timeout 8 tcpdump -ni mon0 -c 20 "tcp port 80" -w /tmp/portal.pcap >/dev/null 2>&1' & sleep 1.5
for i in 1 2 3; do vm $K "curl -s -o /dev/null $URL/api/health"; done; wait
b=$(vm $C 'sudo ovs-ofctl -O OpenFlow13 dump-flows br-exp' | grep 'in_port=2,dl_src=52:54:00:ce:02:1e,dl_dst=52:54:00:ce:01:14' | grep -o 'n_packets=[0-9]*' | cut -d= -f2)
cap=$(vm $C 'sudo tcpdump -nr /tmp/portal.pcap 2>/dev/null | wc -l; sudo rm -f /tmp/portal.pcap')
{ echo "# $(date -Is)"; echo "Flujo OpenFlow Cliente→Víctima n_packets: antes=${a:-0} después=${b:-0}"; echo "Paquetes TCP/80 copiados por el espejo a mon0: $cap"; } | save 09_trafico_sdn.txt
res "20 Tráfico HTTP por OpenFlow y espejo" "$([[ -n $b && $((b - ${a:-0})) -gt 0 && $cap -gt 0 ]]; echo $?)" "flujo +$((${b:-0} - ${a:-0})) paquetes; $cap paquetes HTTP vistos en mon0"

log "21. Registros sin información sensible"
leak=$(vm $V "sudo journalctl -u portal-academico --no-pager | grep -c '$DEMO_PW'; sudo grep -c '$DEMO_PW' /var/log/nginx/portal_access.log /var/log/nginx/portal_error.log 2>/dev/null | awk -F: '{s+=\$2} END {print s+0}'" | paste -sd+ | bc)
{ echo "# $(date -Is)"; echo "Apariciones de la contraseña de demostración en journal y logs de Nginx: $leak"
  echo "## Muestra del journal del portal"; vm $V 'sudo journalctl -u portal-academico -n 12 --no-pager -o cat'
  echo "## Muestra del access log de Nginx"; vm $V 'sudo tail -n 5 /var/log/nginx/portal_access.log'; } | save 10_registros.txt
res "21 Registros sin secretos" "$([[ $leak == 0 ]]; echo $?)" "0 apariciones de contraseñas en logs"

if ((REBOOT)); then
  log "22. Persistencia tras reiniciar Lab-Victima"
  { echo "# $(date -Is)"; vm $V 'sudo systemctl reboot' || true; sleep 10; vm_wait $V 240 && echo "SSH disponible"
    for _ in $(seq 40); do vm $K "curl -sf --max-time 3 $URL/api/health" >/dev/null 2>&1 && break; sleep 3; done
    vm $V 'uptime; for s in mysql portal-academico nginx; do echo "$s: $(systemctl is-active $s)"; done; sudo ss -ltn | grep -E ":(80|3306|8000) "'
    echo "## Health desde Lab-Cliente"; vm $K "curl -s $URL/api/health"; echo
    echo "## Login tras el reinicio"; vm $K "curl -s -o /dev/null -w 'HTTP %{http_code}\n' -H 'Content-Type: application/json' -H 'X-Requested-With: portal' -X POST -d '{\"usuario\":\"carla.rojas\",\"password\":\"$DEMO_PW\"}' $URL/api/login"; } | save 11_persistencia_reinicio.txt
  f=$EV/11_persistencia_reinicio.txt
  res "22 Persistencia tras reinicio de Lab-Victima" "$([[ $(grep -cE ': active$' "$f") == 3 && $(grep -c '"status":"ok"' "$f") == 1 && $(grep -c 'HTTP 200' "$f") == 1 ]]; echo $?)" "3 servicios activos, health ok y login correcto tras reinicio"
else
  RES+=("OMITIDA | 22 Persistencia tras reinicio | ejecutar con --reboot")
fi

log "23. Sin Internet"
noint=$(vm $V 'timeout 5 curl -sI https://archive.ubuntu.com >/dev/null; echo $?')
res "23 Funciona sin Internet" "$([[ $noint != 0 && $("$ROOT/scripts/lab_network_mode.sh" status) == *offline* ]]; echo $?)" "Lab-Victima sin salida a Internet; red mgmt aislada"

{ echo "# Resumen pruebas fase 5 — $(date -Is)"; printf '%s\n' "${RES[@]}"; echo "Total: $ok pasan, $ko fallan"; } | tee "$EV/resumen_pruebas.txt"
((ko == 0))
