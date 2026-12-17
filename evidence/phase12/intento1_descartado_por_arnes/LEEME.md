# Intento 1 de la fase 12 (interrumpido): conservado, no mezclado con el definitivo

- Experimento `fase12-20261216-232012`, 2026-12-16 23:20 (hora de Perú). Se detuvo tras 8 ejecuciones.
- Resultados: 7 con éxito y 1 fallida (la ejecución 7).
- La ejecución 7 recibió `HTTP 409 «Hay una cuarentena activa»` al iniciarse.

## Causa del fallo

No hubo ninguna cuarentena indebida. El historial del controlador muestra, en ese intervalo, solo las
cuarentenas de las ejecuciones 1 a 6. La API comprobaba «hay cuarentena activa» con la copia del estado
que mantiene su bucle en vivo, y esa copia puede ir unos segundos por detrás del controlador. La
ejecución 7 se lanzó 0,6 s después de terminar la 6, cuando esa copia todavía mostraba la cuarentena
anterior como activa.

## Corrección

`backend/centinela_api/demo.py` consulta ahora el estado real del controlador al iniciar un escenario
de cuarentena. El mismo caso afectaba al botón «Repetir demostración» del dashboard si se pulsaba
justo al terminar una demostración. Tras la corrección:

- se volvieron a pasar las 9 pruebas unitarias de la API;
- se redesplegó la API;
- se repitió el experimento completo desde cero (resultados definitivos en `evidence/phase12/`).

Las 7 ejecuciones con éxito de este intento no se suman a la muestra definitiva, para no mezclar
experimentos.
