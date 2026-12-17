# Fase 8 — Motor de políticas y cuarentena temporal

## 1. Las tres políticas

| Política | Disparador | Qué ocurre |
|---|---|---|
| Informativa | SID 9100001 | Se registra, se mantiene la conectividad, suben las métricas |
| Advertencia | SID 9100002 | Se registra, se mantiene la conectividad, se marca para revisión |
| Cuarentena de demostración | **solo** SID 9100003, **solo** Lab-Cliente | Su tráfico experimental se corta durante 15/30/60/120 s (30 s por defecto) y vuelve solo |

## 2. Cómo se aplica la cuarentena (OpenFlow)

El procesador de alertas pide la cuarentena al controlador OS-Ken (API local con token). El
controlador instala en `br-exp` **dos flujos DROP**:

```
cookie=0xce4711, priority=200, in_port=2                 → drop   (todo lo que envía Lab-Cliente)
cookie=0xce4711, priority=200, dl_dst=52:54:00:ce:02:1e  → drop   (todo lo que va hacia él)
```

- **Precedencia**: prioridad 200, por encima del reenvío aprendido (10); después se borran los
  flujos de reenvío del cliente, que ya no son válidos.
- **`hard_timeout` = duración**: es el **switch** quien retira la cuarentena al vencer. Por eso la
  conectividad vuelve **aunque fallen el procesador de alertas o el propio controlador**
  (pruebas 12 y 13).
- **Cookie propia** (`0xce4711`): reiniciar el controlador solo borra sus flujos de reenvío
  (`0xce4710`); la cuarentena en curso no se pierde (prueba 10).
- **Confirmación**: tras instalar los flujos se envía una barrera OpenFlow; la cuarentena se
  considera aplicada cuando el switch responde (≈1-4 ms medidos).

La red de **administración** es otra interfaz (`mgmt0`) fuera de la SDN: durante la cuarentena
el SSH al cliente y su gestión siguen funcionando.

## 3. Salvaguardas obligatorias

| Requisito | Implementación |
|---|---|
| Nunca aislar Víctima, Centinela, anfitrión, gestión, SSH, equipos externos | Solo los equipos del inventario con `quarantinable: true` (únicamente `lab-cliente`); el puerto `LOCAL` y todo lo desconocido se rechazan con 403. Verificado con 8 objetivos |
| No confiar solo en la IP | Triple verificación: IP y MAC de la alerta = inventario (procesador y controlador) **y** la MAC está aprendida en el puerto esperado (2). MAC suplantada → 422 |
| Sin cuarentenas indefinidas | Un evento repetido durante una cuarentena **no la prolonga** (409, alerta `agrupada`); `hard_timeout` en el switch; duración máxima 120 s |
| Duraciones | Solo 15/30/60/120 s (otras → 400) |
| Restauración manual autorizada | `scripts/cuarentena.sh restaurar`: exige SSH administrativo + sudo en la VM (token de la API); queda registrada con el usuario |
| Auditoría | Cada inicio, fin (expirada/manual), rechazo y reconciliación se registra en `/var/log/centinela/controller-events.jsonl`; historial en `quarantines.json` |
| Recuperación ante reinicios | Estado persistido en `/var/lib/centinela/controller/quarantines.json`; al reconectar se reinstala con el tiempo **restante**; las vencidas durante la caída se registran como `expirada_durante_reinicio` |
| Reconciliación | Cada ronda de estadísticas (5 s) se comparan las cuarentenas activas con los flujos reales: si faltan, se reinstalan; si hay flujos de cuarentena huérfanos, se eliminan (prueba 11) |
| Interrupción de la demostración | La demo restaura al cliente al recibir Ctrl+C/SIGTERM (prueba 14) |

## 4. Integración con el código existente (sin duplicar lógica)

- `policy.py`: nueva `QuarantineAwarePolicy`, que **envuelve** la política existente. Si un equipo
  está en cuarentena, la decisión es DROP con `install_flow=False` (no se convierte en flujo:
  ya lo aplica el switch); si no, decide la política base (`allow_all`).
- `quarantine.py`: lógica pura (validación, duraciones, duplicados, persistencia, expiración),
  probada con 21 pruebas unitarias sin switch.
- `app.py`: instala/retira flujos, barrera, expiración, reconciliación y la API local.
- `rest.py`: `GET /v1/quarantines`, `POST /v1/quarantines`, `POST /v1/quarantines/release`
  (los POST exigen la cabecera `X-Centinela-Token`; solo escucha en 127.0.0.1).

## 5. Fallo encontrado y corregido durante las pruebas

En la primera demostración de 30 s el cliente **no recuperó** la conectividad. Causa: al aplicar
la cuarentena se borraban primero los flujos de reenvío y después se instalaban los DROP; en ese
instante un paquete del cliente llegó al controlador, la política respondió DROP y `app.py` lo
instaló como **flujo DROP ordinario de prioridad 20 con `idle_timeout` 120 s**, que cada reintento
del cliente renovaba: un aislamiento indefinido. Corrección:

1. las decisiones de cuarentena nunca se instalan como flujo (`install_flow=False`);
2. primero se instalan los DROP de prioridad 200 y después se borran los de reenvío;
3. al terminar una cuarentena se purgan todos los flujos de CENTINELA del equipo.

Se añadió una prueba de regresión y se verificó con tráfico continuo (ping cada 50 ms) durante
toda la cuarentena: 0 flujos residuales y recuperación inmediata.

## 6. Operación

| Tarea | Comando |
|---|---|
| Ver cuarentenas | `scripts/cuarentena.sh estado` |
| Restaurar manualmente | `scripts/cuarentena.sh restaurar` |
| Cambiar duración | `scripts/cuarentena.sh duracion 15\|30\|60\|120` |
| Pruebas | `scripts/test_fase8.sh [--reboot]` |
