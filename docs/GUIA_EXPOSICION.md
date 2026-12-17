# Guía rápida para la exposición — CENTINELA

Todo funciona sin Internet. Los comandos se ejecutan desde `~/Escritorio/FINAL ADMIN`.

## 1. Encender y abrir

```bash
./centinela.sh iniciar --abrir    # enciende las 3 VMs, verifica todos los servicios y abre Firefox
./centinela.sh credenciales       # usuario admin (acciones) / observador (solo lectura)
./centinela.sh estado             # resumen rápido en cualquier momento
```

- Dashboard: <http://127.0.0.1:8090/>.
- Portal académico (visto desde Lab-Cliente por la red experimental): <http://127.0.0.1:8088/>.
- `iniciar` es idempotente: si algo falla, se puede repetir. Desde las VMs apagadas tarda unos 25 s.
  No usa esperas fijas: espera a cada servicio con un límite de tiempo y dice cuál falla.
- Al terminar: `./centinela.sh detener`. Cierra los túneles y apaga Cliente → Víctima → Centinela
  sin forzar, y conserva todos los datos.

## 2. Hacer la demostración

**Opción recomendada: modo exposición** (menú → *Modo exposición*, o el botón naranja del *Resumen*).

1. Pulsa ⛶ para la pantalla completa.
2. Pulsa **Demostración**. Se lanza el escenario real completo: evento informativo, advertencia y marcador de cuarentena.
3. La columna derecha avanza por las 8 etapas. Cada etapa se marca solo cuando el servidor la confirma:
   1. Red operativa
   2. Evento de prueba
   3. Detección
   4. Análisis
   5. Respuesta SDN
   6. Cuarentena
   7. Recuperación
   8. Resultados
4. Durante la cuarentena, Lab-Cliente se pone rojo y aparecen el candado y una cuenta atrás sincronizada con el servidor. El enlace experimental queda cortado y la red de administración sigue visible.
5. Al terminar aparece la pantalla de **resultados medidos**:
   - tiempos: detección, procesamiento, aplicación OpenFlow, respuesta total, duración efectiva y recuperación;
   - comprobaciones: administración disponible, portal recuperado y comprobaciones superadas.
6. Si quieres explicarla con calma, pulsa **Explicar**. Recorre la última demostración ya registrada a ritmo de clase, y lo indica con la etiqueta «REPRODUCCIÓN EXPLICATIVA». No toca el sistema real; vuelves con «Volver a EN VIVO».

**Otras opciones:**
- Los botones **Informativo** y **Advertencia** generan alertas que no aíslan al cliente.
- *Demostración* en el menú lateral ofrece los escenarios paso a paso.
- En la terminal: `./centinela.sh demo`, o `./centinela.sh demo --paso-a-paso` con pausas para explicar. Las pausas no alteran las mediciones, porque las toma un monitor independiente.

Las cifras no se inventan: todas salen de la demostración que acabas de hacer. Valores típicos medidos:

| Medida | Valor típico |
|---|---|
| Detección | 20–250 ms |
| Aplicación OpenFlow | 2–4 ms |
| Respuesta total | 30–260 ms |
| Duración efectiva | 30,4 s (configurada 30 s) |
| Recuperación | 45–360 ms |

## 3. Vistas de la topología

- **Isométrica** (por defecto): dibujos propios de cada equipo.
  - Las partículas siguen el sentido real del tráfico, y su cantidad es proporcional a los contadores OpenFlow.
  - Los enlaces sin tráfico permanecen quietos.
  - Rueda del ratón: zoom; arrastrar: desplazar; clic en un elemento: detalles. Los botones de capas permiten ocultar tipos de enlace.
- **Clásica** (respaldo): el grafo Cytoscape de la fase 10. Se elige con el selector *Isométrica / Clásica*, que el navegador recuerda.

## 4. Qué hace cada componente (explicación sencilla)

| Componente | Dónde | Qué hace |
|---|---|---|
| Anfitrión KVM | portátil | Ejecuta las 3 máquinas virtuales (KVM/libvirt). |
| Open vSwitch `br-exp` | Lab-Centinela | El switch virtual por el que pasa todo el tráfico de laboratorio. Obedece al controlador. |
| Controlador OS-Ken | Lab-Centinela | Programa el switch con OpenFlow 1.3. Instala las reglas DROP de cuarentena con caducidad automática. |
| Suricata | Lab-Centinela | Recibe una copia del tráfico (puerto espejo `mon0`) y genera alertas cuando sus reglas coinciden. |
| Procesador de alertas | Lab-Centinela | Lee las alertas, valida quién es el equipo y decide la política: registrar, revisar o poner en cuarentena. |
| API y dashboard | Lab-Centinela | Reúnen el estado y las métricas y los muestran en el navegador. Solo se accede por túnel SSH. |
| Portal académico | Lab-Victima | El servicio que se protege: Nginx, FastAPI y MySQL. |
| Lab-Cliente | Lab-Cliente | Un puesto de estudiante. Genera el tráfico legítimo y los marcadores de prueba **benignos**. |
| Red de gestión | 192.168.150.0/24 | Administración. Sigue disponible durante la cuarentena y no pasa por el switch SDN. |

## 5. Solución rápida de problemas

| Síntoma | Qué hacer |
|---|---|
| El dashboard no carga | Ejecuta `./centinela.sh iniciar`: reabre los túneles y verifica la API. |
| «Sin conexión» o «Sondeo HTTP» en la cabecera | Espera unos segundos: se reconecta sola. Si no, recarga la página con F5. |
| Hay una cuarentena activa y no quieres esperar | Ejecuta `scripts/cuarentena.sh restaurar`. |
| Una demostración responde «ya hay una en curso» (409) | Espera a que termine la actual (unos 35 s). |
| Algún servicio aparece en rojo | Ejecuta `./centinela.sh iniciar`: reinicia lo que esté caído y dice qué falló. |
| Ves tiempos raros entre VMs en la terminal | Ejecuta `scripts/sync_clocks.sh`; `iniciar` ya lo hace. |
| La vista isométrica da problemas | Cambia a **Clásica** con el selector de la topología. |
| Quieres ver los registros de un servicio | Ejecuta `scripts/logs.sh` o `scripts/security_status.sh`. |

## 6. Versiones estables y cómo volver

- **`estable-fase13`** (versión actual, verificada con el experimento de la fase 12): copias
  `centinela-estable-fase13.bundle`, `centinela-estable-fase13-*.tar.gz` y `dashboard-estable-fase13-dist.tar.gz`.
- **`estable-fase11`**: versión anterior a las mejoras visuales (instrucciones abajo).

### Volver a la versión anterior a las mejoras visuales

Todo lo anterior sigue intacto:
- en Git: rama `main` y etiqueta `estable-fase11`;
- en `~/Escritorio/centinela-respaldos/`: copias del código y del dashboard compilado.

```bash
git stash            # solo si hay cambios sin guardar
git checkout estable-fase11
scripts/build_frontend.sh && scripts/deploy_api.sh
# o, sin compilar: extraer dashboard-estable-fase11-dist.tar.gz en frontend/dist y ejecutar scripts/deploy_api.sh
```

Para volver a las mejoras: `git checkout mejoras-visuales`, recompilar y desplegar igual.

Copias en `~/Escritorio/centinela-respaldos/`:
- `centinela-estable-fase11.bundle`: el repositorio completo; se restaura con `git clone`.
- `centinela-estable-fase11-*.tar.gz`: el código fuente.
- `dashboard-estable-fase11-dist.tar.gz`: el dashboard compilado.
