# Demostración de seguridad (`scripts/demo_seguridad.sh`)

Demostración **real** dentro del laboratorio aislado: Suricata detecta, el procesador decide y
el controlador OS-Ken aísla a Lab-Cliente con OpenFlow; al vencer, la conectividad vuelve sola.
Solo se usan peticiones HTTP inocuas con marcadores de laboratorio.

## 1. Preparación (una vez, antes de la exposición)

```bash
cd ~/Escritorio/"FINAL ADMIN"
scripts/security_status.sh          # todo debe estar "active"
scripts/portal_tunnel.sh start      # túnel para Firefox (la demo también lo abre)
```

En **Firefox** abre <http://127.0.0.1:8088/> e inicia sesión (por ejemplo `ana.quispe` /
`Pinoalto2026`, datos ficticios). Fíjate en el indicador **«Servicio disponible»** de la
cabecera: se comprueba cada 5 s.

## 2. Ejecución

```bash
scripts/demo_seguridad.sh                      # automática, cuarentena de 30 s
scripts/demo_seguridad.sh --paso-a-paso        # se detiene en cada paso ([Enter] para seguir)
scripts/demo_seguridad.sh --duracion 15        # 15 | 30 | 60 | 120 s (se restaura al terminar)
```

## 3. Qué verás (16 pasos)

1. Servicios activos y sin cuarentenas · 2. Portal responde desde Lab-Cliente ·
3. Evento **informativo** (registrado) · 4. Portal sigue disponible ·
5. **Advertencia** (marcada para revisión) · 6. Portal sigue disponible ·
7. Marcador **autorizado de cuarentena** · 8. Alerta real de Suricata (IP, MAC, ruta) ·
9. Procesamiento (`mitigada`) · 10. Los 2 flujos DROP de prioridad 200 en `br-exp` ·
11. El portal **deja de responder** desde Lab-Cliente · 12. La **administración sigue** (SSH,
red de gestión) y Víctima sigue sirviendo al resto · 13. **Cuenta regresiva** ·
14. **Recuperación automática** · 15. Portal accesible otra vez · 16. Resumen de tiempos.

**En Firefox**: tras el paso 7 el indicador pasa a rojo «Servicio no disponible» (el túnel sale
de Lab-Cliente, que está aislado); al terminar la cuenta regresiva vuelve a verde.

## 4. Mediciones (revisadas el 2026-12-16)

El resumen separa cuatro magnitudes; ninguna depende de las pausas del expositor:

| Magnitud | Cómo se mide |
|---|---|
| Duración configurada | configuración del procesador (15/30/60/120 s) |
| Duración efectiva de la política | aplicada → finalizada, según el controlador |
| Interrupción y recuperación efectivas | **monitor independiente** dentro de Lab-Cliente: sondea el portal cada 0,1 s desde antes del marcador |
| Comprobación manual (paso 14) | solo informativa: cuándo el expositor llegó a ese paso |

Además, las verificaciones de los pasos 8-12 se ejecutan **inmediatamente** tras el marcador y se
presentan después: con pausas largas la cuarentena podía vencer antes de comprobar los flujos.

Comparación real (`evidence/phase11/00_revision_mediciones_paso_a_paso.md`): automático y paso a paso
con pausas de 8 y 20 s dan interrupción ≈ 30,2-31,0 s y recuperación 0,06-0,35 s; antes de la
corrección la «recuperación» llegaba a 24,9 s en tu ejecución manual.

Para pruebas: `DEMO_PAUSA_SIMULADA=N` sustituye la espera de Enter por N segundos.

## 5. Seguridad de la demostración

- Si interrumpes la demo (Ctrl+C), una trampa **restaura inmediatamente** a Lab-Cliente.
- Aunque todo fallase, los flujos de cuarentena **caducan solos en el switch** (máx. 120 s).
- Restauración manual en cualquier momento: `scripts/cuarentena.sh restaurar`.

## 6. Si algo falla durante la exposición

| Síntoma | Acción |
|---|---|
| Un servicio no está activo | `scripts/security_status.sh`; `ssh -F infrastructure/ssh_config lab-centinela 'sudo systemctl restart <servicio>'` |
| El portal no vuelve | `scripts/cuarentena.sh restaurar` y `scripts/net_status.sh` |
| Firefox no carga | `scripts/portal_tunnel.sh stop && scripts/portal_tunnel.sh start` |
| Tiempos extraños entre VMs | `scripts/sync_clocks.sh` |
