#!/usr/bin/env bash
# Instalación idempotente del Portal Académico DENTRO de Lab-Victima (se ejecuta como root).
#   vm-install.sh <dir_origen> [--reset-db]
# - Crea el usuario de servicio 'portal', el venv (offline, --no-index) y copia el código.
# - Genera secretos aleatorios SOLO dentro de la VM (/etc/portal-academico, nunca en el repo).
# - Configura MySQL (solo local), crea BD, usuario de migración y usuario de aplicación con
#   privilegios mínimos, y carga los datos de demostración.
# - Configura Nginx (solo IP experimental) y el servicio systemd.
set -euo pipefail
SRC=$1; RESET=${2:-}
APP=/opt/portal; ETC=/etc/portal-academico; DB=portal_academico
WHEELS=/opt/centinela/offline/wheels/api

id portal >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin portal
install -d -m 755 $APP $APP/app
install -d -m 750 -o root -g portal $ETC

# ---- código y dependencias (sin Internet)
[[ -x $APP/venv/bin/uvicorn ]] || python3 -m venv $APP/venv
$APP/venv/bin/pip install -q --no-index --find-links $WHEELS -r $SRC/requirements.txt
rm -rf $APP/app/portal $APP/static
cp -r $SRC/portal $APP/app/portal
cp -r $SRC/static $APP/static
find $APP -name __pycache__ -prune -exec rm -rf {} +
chmod -R a+rX $APP

# ---- secretos (se generan una vez; nunca salen de la VM)
gen() { python3 -c 'import secrets; print(secrets.token_urlsafe(24))'; }
if [[ ! -f $ETC/portal.env ]]; then
  umask 027
  cat > $ETC/portal.env <<EOF
PORTAL_DB_USER=portal_app
PORTAL_DB_PASSWORD=$(gen)
PORTAL_DB_NAME=$DB
PORTAL_DB_SOCKET=/var/run/mysqld/mysqld.sock
PORTAL_SESSION_IDLE_MINUTES=30
PORTAL_SESSION_ABSOLUTE_HOURS=8
PORTAL_COOKIE_SECURE=false
EOF
  chown root:portal $ETC/portal.env; chmod 640 $ETC/portal.env
fi
if [[ ! -f $ETC/admin.env ]]; then
  umask 077
  printf 'PORTAL_ADMIN_DB_USER=portal_admin\nPORTAL_ADMIN_DB_PASSWORD=%s\nPORTAL_DB_NAME=%s\n' "$(gen)" "$DB" > $ETC/admin.env
  chmod 600 $ETC/admin.env
fi
set -a; source $ETC/portal.env; source $ETC/admin.env; set +a

# ---- MySQL solo local
if ! cmp -s $SRC/deploy/mysql-portal.cnf /etc/mysql/mysql.conf.d/99-portal.cnf; then
  install -m 644 $SRC/deploy/mysql-portal.cnf /etc/mysql/mysql.conf.d/99-portal.cnf
  systemctl restart mysql
fi
systemctl enable --now mysql >/dev/null 2>&1

# Usuarios: migración (DDL sobre la BD) y aplicación (mínimos privilegios). Contraseñas vía
# fichero temporal 0600 para que no aparezcan en la lista de procesos.
SQLF=$(mktemp); chmod 600 "$SQLF"
cat > "$SQLF" <<EOF
CREATE DATABASE IF NOT EXISTS $DB CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS 'portal_admin'@'localhost' IDENTIFIED BY '$PORTAL_ADMIN_DB_PASSWORD';
ALTER USER 'portal_admin'@'localhost' IDENTIFIED BY '$PORTAL_ADMIN_DB_PASSWORD';
GRANT ALL PRIVILEGES ON $DB.* TO 'portal_admin'@'localhost';
CREATE USER IF NOT EXISTS 'portal_app'@'localhost' IDENTIFIED BY '$PORTAL_DB_PASSWORD';
ALTER USER 'portal_app'@'localhost' IDENTIFIED BY '$PORTAL_DB_PASSWORD';
FLUSH PRIVILEGES;
EOF
mysql < "$SQLF"; rm -f "$SQLF"

# Esquema + datos de demostración (usuario de migración)
( cd $APP/app && $APP/venv/bin/python -m portal.manage init $RESET )

# Privilegios mínimos de la aplicación (tras existir las tablas)
mysql <<EOF
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'portal_app'@'localhost';
GRANT SELECT ON $DB.estudiantes    TO 'portal_app'@'localhost';
GRANT SELECT ON $DB.cursos         TO 'portal_app'@'localhost';
GRANT SELECT ON $DB.matriculas     TO 'portal_app'@'localhost';
GRANT SELECT ON $DB.calificaciones TO 'portal_app'@'localhost';
GRANT SELECT ON $DB.horarios       TO 'portal_app'@'localhost';
GRANT SELECT, UPDATE (ultimo_acceso) ON $DB.usuarios TO 'portal_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON $DB.sesiones TO 'portal_app'@'localhost';
FLUSH PRIVILEGES;
EOF

# ---- servicio de la aplicación
install -m 644 $SRC/deploy/portal-academico.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable portal-academico >/dev/null 2>&1
systemctl restart portal-academico

# ---- Nginx: solo IP experimental
echo 'net.ipv4.ip_nonlocal_bind = 1' > /etc/sysctl.d/60-portal-nonlocal-bind.conf
sysctl -q -p /etc/sysctl.d/60-portal-nonlocal-bind.conf
install -m 644 $SRC/deploy/nginx-portal.conf /etc/nginx/sites-available/portal-academico
ln -sf /etc/nginx/sites-available/portal-academico /etc/nginx/sites-enabled/portal-academico
rm -f /etc/nginx/sites-enabled/default
nginx -t -q
systemctl enable nginx >/dev/null 2>&1
systemctl restart nginx   # restart (no reload): un cambio de dirección de escucha exige reabrir sockets

for _ in $(seq 20); do curl -sf http://127.0.0.1:8000/api/health >/dev/null && break; sleep 1; done
echo "Servicios: mysql=$(systemctl is-active mysql) portal=$(systemctl is-active portal-academico) nginx=$(systemctl is-active nginx)"
