# DESCARGAS — Recursos offline (fase 0, 2026-12-15)

Regenerables con `scripts/download_assets.sh` (reanudable, verifica cada recurso) y
`scripts/harvest_vm_debs.sh`. Verificación global: `scripts/check_offline.sh`.

| Recurso | Estado | Tamaño | Ubicación | Verificación | Pendiente |
|---|---|---|---|---|---|
| Ubuntu Server 24.04 cloud image AMD64 | ✅ | 580 MB | `offline/images/` (solo lectura) | SHA256 + firma GPG oficial (clave exportada en `offline/checksums/`) | — |
| Copia base en el pool libvirt | ✅ | 580 MB | `/var/lib/libvirt/images/centinela/ubuntu-24.04-base.qcow2` | `qemu-img`/capacidad 3,5 GiB | — |
| Node.js v26.15.0 LTS (linux-x64) | ✅ | 34 MB | `offline/node/` → `.tools/node` | SHA256SUMS oficial | — |
| Caché npm del panel (66 paquetes) | ✅ | 173 MB | `offline/npm/cache` + `frontend/package-lock.json` | `npm ci --offline` + `vite build` OK | — |
| Wheels del controlador (os-ken 3.1.1 + 40 deps, `ovs` compilado a wheel) | ✅ | 25 MB | `offline/wheels/controller` | `pip install --no-index` en anfitrión y en Lab-Centinela | — |
| Wheels de la API (FastAPI, Uvicorn, SQLAlchemy, PyMySQL…) | ✅ | 25 MB | `offline/wheels/api` | `pip install --no-index` en anfitrión y Lab-Victima | — |
| Reglas ET Open para Suricata 7.0.3 | ✅ | 5,5 MB | `offline/rules/` | MD5 oficial, 54 ficheros `.rules` | reglas locales (fase 6, sin Internet) |
| .deb de las VMs (repo APT local) | ✅ | 284 MB (126 MB únicos) | `offline/deb/vm/{centinela,victima,cliente,repo}` | resolución simulada de Suricata+OVS+Nginx+MySQL solo desde el repo | — |
| .deb del anfitrión (jq, libjq1, libonig5) | ✅ descargado **e instalado** | 0,4 MB | `offline/deb/host` | instalado con `scripts/host_sudo_install.sh`; verificado el 2026-12-16 (`dpkg-query`: jq 1.7.1-3ubuntu0.24.04.3, `jq --version` → jq-1.7) | — |

Total en `offline/`: **1,1 GB**. Con lo descargado por las VMs (índices APT incluidos) se
transfirieron ≈ **1,3 GB** de Internet.

## Versiones clave fijadas

- Controlador: `controller/requirements.lock` (os-ken 3.1.1, eventlet 0.41.4, ovs 4.0.0…).
- API: `backend/requirements.lock` (fastapi 0.168.1, pydantic 2.14.4, SQLAlchemy 2.1.10…).
- VMs: `offline/deb/vm/<rol>/installed.txt` (suricata 7.0.3, openvswitch 3.3.9, mysql 8.0.46, nginx 1.24.0).

## Fases 3, 4 y 5 (2026-12-16): sin descargas

No se descargó nada de Internet. Todo se instaló desde recursos locales:

- Controlador en Lab-Centinela: `pip install --no-index` desde `/opt/centinela/offline/wheels/controller`.
- Portal en Lab-Victima: `pip install --no-index` desde `/opt/centinela/offline/wheels/api`
  (FastAPI, Uvicorn, SQLAlchemy, PyMySQL, Pydantic, python-dotenv).
- OVS, MySQL, Nginx y nftables ya estaban instalados en las VMs desde la fase 2.
- Interfaz del portal: HTML/CSS/JS propios, sin dependencias externas ni fuentes remotas.
- Capturas: Firefox ya instalado en el anfitrión (perfil temporal, protocolo Marionette integrado).

## Fases 6, 7 y 8 (2026-12-16): sin descargas

No se descargó nada de Internet.

- Suricata 7.0.3 y `suricatasc`: ya instalados en Lab-Centinela desde la fase 2.
- Reglas: subconjunto de ET Open 7.0.3 extraído de `offline/rules/emerging.rules.tar.gz`
  (copia local verificada por MD5) + reglas locales propias (`suricata/rules/local.rules`).
- Procesador de alertas: PyYAML 6.0.5 y psutil 7.2.2 desde `/opt/centinela/offline/wheels/controller`
  (`pip --no-index`); SQLite y `zoneinfo` de la biblioteca estándar; `sqlite3`, `jq`, `bc` ya en la VM.
- Sincronización de relojes sin NTP externo (`scripts/sync_clocks.sh`).

## Fases 9, 10 y 11 (2026-12-16): sin descargas

No se descargó nada de Internet.

- API: FastAPI, Starlette, Uvicorn (httptools, uvloop, websockets), HTTPX, Pydantic, PyYAML y psutil
  desde `/opt/centinela/offline/wheels/api` (`pip --no-index`; versiones en `backend/requirements-api.txt`).
- Agentes: solo biblioteca estándar de Python 3.12 y `curl`, ya presentes en las VMs.
- Dashboard: React, Cytoscape.js, Recharts, lucide-react, Inter y JetBrains Mono desde
  `offline/npm/cache` (`npm ci --offline`, verificado en un directorio limpio) con Node v26.15.0 local.
- Capturas y pruebas de interfaz: Firefox del anfitrión vía Marionette (integrado), sin WebDriver externo.
