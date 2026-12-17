# ROADMAP — CENTINELA

| # | Fase | Entregables | Verificación | Estado |
|---|---|---|---|---|
| 0 | Descargas offline | imagen, wheels, npm, Node, reglas, .deb | `scripts/check_offline.sh` | ✅ completada (2026-12-15) |
| 1 | Infraestructura KVM | redes libvirt, pool, imagen base | `virsh net-list`, `vol-list` | ✅ completada (2026-12-15) |
| 2 | Aprovisionamiento VMs | 3 VMs con cloud-init | cloud-init `done`, servicios activos | ✅ completada (2026-12-15) |
| 3 | Redes y OVS | `br-exp` en Lab-Centinela, fail-mode secure, espejo para Suricata | `scripts/test_fase3.sh` (11/11) | ✅ completada (2026-12-16) |
| 4 | OS-Ken + OpenFlow 1.3 | app propia (L2 learning + tabla de políticas), `ofp_handler` explícito | `scripts/test_fase4.sh --reboot` (10/10) | ✅ completada (2026-12-16) |
| 5 | App académica + MySQL | app web en Víctima (Nginx + API + MySQL) | `scripts/test_fase5.sh --reboot` (23/23) | ✅ completada (2026-12-16) |
| 6 | Suricata | instancia en Lab-Centinela, ET Open offline + reglas locales benignas | `scripts/test_fase6.sh --reboot` | ✅ completada (2026-12-16) |
| 7 | Procesamiento de alertas | lector de `eve.json` → eventos normalizados | `scripts/test_fase7.sh` | ✅ completada (2026-12-16) |
| 8 | Aislamiento y recuperación | flujos drop temporales, lista de autorizados, expiración | `scripts/test_fase8.sh --reboot` + `scripts/demo_seguridad.sh` | ✅ completada (2026-12-16) |
| 9 | API REST | FastAPI: topología, flujos, alertas, políticas, métricas | `scripts/test_fase9.sh` | ✅ completada (2026-12-16) |
| 10 | Dashboard | React offline: topología cytoscape, gráficas, eventos en tiempo real (WebSocket) | `scripts/test_fase10.sh` + capturas | ✅ completada (2026-12-16) |
| 11 | Métricas y registros | contadores OpenFlow, psutil, registro persistente | `scripts/test_fase11.sh` | ✅ completada (2026-12-16) |
| 12 | Pruebas de integración | 20 cuarentenas de 15 s + 20 navegaciones, estadística y gráficas | `scripts/experimento_fase12.py` (20/20, 0 falsos positivos) | ✅ completada (2026-12-16) |
| 13 | Automatización | `./centinela.sh iniciar/estado/abrir/demo/detener` | `scripts/validar_automatizacion.sh` (10/10, arranque en frío 20,6 s) | ✅ completada (2026-12-16) |
| 14 | Documentación | informe APA 7 (DOCX + PDF), diagramas, guía | `docs/informe/generar_informe.py` → `ENTREGA_FINAL/` (41 págs.) | ✅ completada (2026-12-17) |

**Mejora visual (2026-12-16, rama `mejoras-visuales`):** topología isométrica 2.5D, modo exposición con
narrativa de 8 etapas y pantalla de resultados medidos, `centinela.sh`. Versión estable previa: etiqueta
`estable-fase11` (ver `docs/GUIA_EXPOSICION.md`).
