#!/usr/bin/env python3
"""Genera el informe académico final de CENTINELA (APA 7) en DOCX y PDF.

Las cifras experimentales se leen de evidence/phase12/ (no se transcriben a mano).
  /usr/bin/python3.12 docs/informe/generar_informe.py
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from docx_lib import Doc, cabecera_numero, estilos_apa  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
IMG = ROOT / "docs" / "informe" / "img"
EV = ROOT / "evidence" / "phase12"
SALIDA = ROOT / "ENTREGA_FINAL"
GITHUB = "https://github.com/dayvidjuni/CENTINELA"

RES = json.loads((EV / "resumen_estadistico.json").read_text())
M = {m["metrica"]: m for m in RES["metricas"]}
IND = RES["indicadores"]
FILAS = list(csv.DictReader(open(EV / "resultados.csv")))
NAV = list(csv.DictReader(open(EV / "navegacion.csv")))


def n(v, d=2):
    """Número con coma decimal (es-PE)."""
    s = f"{float(v):,.{d}f}"
    return s.replace(",", " ").replace(".", ",").replace(" ", " ")


def fila_est(clave, nombre, unidad, d=2, escala=1.0):
    m = M[clave]
    return [nombre, unidad, str(m["n"]), n(m["media"] * escala, d), n(m["mediana"] * escala, d),
            n(m["min"] * escala, d), n(m["max"] * escala, d), n(m["desv_estandar"] * escala, d), n(m["p95"] * escala, d)]


d = Doc()

# ====================================================================== PORTADA
d.p("UNIVERSIDAD NACIONAL DEL ALTIPLANO", "Portada", tam=12, extra_ppr='<w:spacing w:before="600" w:after="160"/>')
d.p("FACULTAD DE INGENIERÍA MECÁNICA ELÉCTRICA, ELECTRÓNICA Y SISTEMAS", "Portada", tam=10.5, extra_ppr='<w:spacing w:after="160"/>')
d.p("ESCUELA PROFESIONAL DE INGENIERÍA DE SISTEMAS", "Portada", tam=11, extra_ppr='<w:spacing w:after="280"/>')
d.imagen(IMG / "logo_unap.jpg", 5.4, estilo="Portada")
d.p("CENTINELA", "Portada", tam=16, extra_ppr='<w:spacing w:before="360" w:after="120"/>')
d.p("Diseño e implementación de una plataforma de administración y seguridad de redes definidas por software (SDN) "
    "para la detección de eventos y el aislamiento automatizado de dispositivos en un entorno universitario virtualizado",
    "Portada", tam=12, extra_ppr='<w:spacing w:after="360"/><w:ind w:left="567" w:right="567" w:firstLine="0"/>')
for etq, val in (("CURSO", "ADMINISTRACIÓN DE SISTEMAS DE COMUNICACIÓN DE DATOS"),
                 ("DOCENTE", "ING. UBALDO ALLCA MAMANI"),
                 ("PRESENTADO POR", "DAYVID JUNIOR SUAQUITA CCANCCAPA"),
                 ("SEMESTRE ACADÉMICO", "VII – 2026-II")):
    d.p(etq, "Portada", tam=10, extra_ppr='<w:spacing w:before="120" w:after="20"/>')
    d.p(val, "Portada", tam=11, base="<w:b w:val=\"0\"/>", extra_ppr='<w:spacing w:after="60"/>')
d.p("PUNO – PERÚ", "Portada", tam=11, extra_ppr='<w:spacing w:before="2600" w:after="60"/>')
d.p("Diciembre de 2026", "Portada", tam=11)

# ====================================================================== ÍNDICES
d.p("Índice", "TituloIndice", salto_antes=True)
d.toc()
d.p("Índice de figuras", "TituloIndice", salto_antes=True)
d.toc('TOC \\h \\z \\t "Figura leyenda,1"')
d.p("Índice de tablas", "TituloIndice", extra_ppr='<w:spacing w:before="360"/>')
d.toc('TOC \\h \\z \\t "Tabla leyenda,1"')

# ====================================================================== RESUMEN
d.h(1, "Resumen", salto=True)
d.p(f"En las redes universitarias, la respuesta manual ante un evento sospechoso suele ser lenta y propensa a errores. Este trabajo presenta CENTINELA, una "
    f"plataforma de laboratorio que integra redes definidas por software (SDN) y detección de intrusiones para aislar de forma "
    f"temporal y automática a un equipo que genera un evento de seguridad, sin afectar la administración de la red. El entorno "
    f"se construyó con tres máquinas virtuales sobre KVM y libvirt: un nodo de control con Open vSwitch, el controlador OS-Ken "
    f"(OpenFlow 1.3), el sensor Suricata, un procesador de alertas, una API REST y un panel web; un servidor con un portal "
    f"académico ficticio sobre Nginx, FastAPI y MySQL; y un cliente que genera tráfico legítimo y marcadores de prueba benignos. "
    f"La evaluación consistió en 20 cuarentenas controladas de 15 s y 20 sesiones de navegación ordinaria. Las 20 cuarentenas "
    f"se aplicaron y revirtieron correctamente; el tiempo medio desde el envío del marcador hasta el aislamiento fue de "
    f"{n(M['respuesta_total_ms']['media'])} ms (percentil 95: {n(M['respuesta_total_ms']['p95'])} ms) y la conectividad se "
    f"recuperó en {n(M['recuperacion_ms']['media'])} ms de media tras vencer la política. La administración y el portal se "
    f"mantuvieron disponibles en todas las ejecuciones, las 160 peticiones legítimas respondieron con éxito y no se observaron "
    f"aislamientos incorrectos. El nodo de control usó un {n(M['centinela_cpu_media_pct']['media'])} % de CPU de media. Los "
    f"resultados muestran que la combinación de SDN e IDS permite respuestas rápidas y reversibles dentro de un laboratorio "
    f"controlado.", "Resumen")
d.p("*Palabras clave:* redes definidas por software, OpenFlow, Suricata, detección de intrusiones, cuarentena automatizada, "
    "administración de redes", "Resumen", extra_ppr='<w:ind w:firstLine="720"/>')

d.h(1, "Abstract", salto=True)
d.p(f"In university networks, manual responses to suspicious events are often slow and error-prone. This report presents CENTINELA, a laboratory platform that "
    f"combines software-defined networking (SDN) and intrusion detection to temporarily and automatically isolate a host that "
    f"triggers a security event without affecting network management. The environment was built with three KVM/libvirt virtual "
    f"machines: a control node running Open vSwitch, the OS-Ken controller (OpenFlow 1.3), the Suricata sensor, an alert "
    f"processor, a REST API and a web dashboard; a server hosting a fictitious academic portal on Nginx, FastAPI and MySQL; and a "
    f"client that generates legitimate traffic and benign test markers. The evaluation comprised 20 controlled 15-second "
    f"quarantines and 20 ordinary browsing sessions. All 20 quarantines were applied and reverted correctly; the mean time from "
    f"sending the marker to isolating the host was {M['respuesta_total_ms']['media']:.2f} ms (95th percentile: "
    f"{M['respuesta_total_ms']['p95']:.2f} ms), and connectivity was restored {M['recuperacion_ms']['media']:.2f} ms on average "
    f"after the policy expired. Management access and the portal remained available in every run, all 160 legitimate requests "
    f"succeeded, and no incorrect isolation was observed. The control node used {M['centinela_cpu_media_pct']['media']:.2f}% CPU "
    f"on average. The results show that combining SDN with an IDS enables fast and reversible responses within a controlled "
    f"laboratory.", "Resumen")
d.p("*Keywords:* software-defined networking, OpenFlow, Suricata, intrusion detection, automated quarantine, network "
    "administration", "Resumen", extra_ppr='<w:ind w:firstLine="720"/>')

# ====================================================================== 1. INTRODUCCIÓN
d.h(1, "1. Introducción", salto=True)
d.p("La administración de redes reúne las tareas que mantienen una red disponible, segura y medible: configurar los equipos, "
    "controlar qué se comunica con qué, observar el tráfico y reaccionar cuando algo falla. En una universidad estas tareas "
    "afectan directamente a la actividad académica, porque la matrícula, las calificaciones o los horarios se consultan a través "
    "de la red, y su interrupción perjudica a estudiantes y docentes a la vez.")
d.p("Cuando la red crece, revisar cada equipo por separado deja de ser práctico y se necesita una monitorización centralizada. "
    "Sin embargo, observar no basta: si la respuesta ante un evento depende de que un administrador lo detecte, lo interprete y "
    "cambie la configuración a mano, pueden pasar minutos con el problema activo. Automatizar parte de esa respuesta, con reglas "
    "claras y reversibles, reduce ese tiempo y los errores de configuración.")
d.p("Las redes definidas por software (SDN) facilitan esta automatización, porque separan la decisión sobre el tráfico, tomada "
    "por un controlador central, del reenvío de los paquetes (Kreutz et al., 2015). Si un sistema de detección de intrusiones "
    "identifica un evento, el controlador puede ordenar que se bloquee el tráfico de un solo equipo sin tocar el resto de la red. "
    "Esta idea motivó CENTINELA, un laboratorio virtualizado que reproduce a pequeña escala una red universitaria para comprobar, "
    "con mediciones reales, si una respuesta automática puede ser rápida, precisa y reversible.")
d.p("El alcance se limita a un laboratorio de tres máquinas virtuales que funciona sin Internet. La institución representada, la "
    "Universidad de Pinoalto, es ficticia, y los eventos de seguridad se generan con marcadores benignos diseñados para el "
    "laboratorio, no con ataques reales.")

# ====================================================================== 2. PROBLEMA
d.h(1, "2. Planteamiento del problema")
d.h(2, "2.1 Descripción del problema")
d.p("En una red tradicional, cuando un equipo interno genera tráfico sospechoso, el administrador debe detectar el evento, "
    "identificar el equipo, localizar su puerto, aplicar un bloqueo y, más tarde, acordarse de retirarlo. Cada paso introduce "
    "demora y posibilidad de error: un bloqueo sobre el equipo equivocado interrumpe un servicio legítimo, y uno que nunca se "
    "retira deja a un usuario sin acceso. Además, un sistema de detección de intrusiones solo registra lo que observa; convertir "
    "sus alertas en una acción exige validar la identidad del equipo, elegir una respuesta según el tipo de evento y conservar "
    "siempre un canal de administración.")
d.h(2, "2.2 Formulación del problema")
d.p("*Problema general.* ¿De qué manera una plataforma basada en SDN y en un sistema de detección de intrusiones puede detectar "
    "eventos de seguridad controlados y aislar de forma temporal y automática al equipo que los genera, manteniendo la "
    "disponibilidad del servicio académico y del acceso administrativo en un entorno universitario virtualizado?")
d.p("*Problemas específicos.* ¿Cómo lograr que todo el tráfico entre cliente y servidor atraviese un conmutador controlado por "
    "OpenFlow 1.3? ¿Cómo convertir las alertas de Suricata en políticas graduadas? ¿Cuánto tarda el sistema en aislar al equipo "
    "y en devolverle la conectividad? ¿Se mantienen disponibles el portal y la administración, y se evitan aislamientos de "
    "tráfico legítimo?")
d.h(2, "2.3 Justificación")
d.p("Técnicamente, el proyecto muestra en un sistema funcional cómo el control centralizado permite respuestas por equipo y por "
    "tiempo limitado que, en una red tradicional, exigirían cambios manuales en varios dispositivos, y permite medir cada etapa "
    "con marcas de tiempo propias. Académicamente, integra contenidos del curso, como direccionamiento, segmentación, "
    "conmutación, monitorización y gestión de servicios, en una práctica reproducible que no depende de Internet ni de equipos "
    "externos.")
d.h(2, "2.4 Alcances y limitaciones")
d.p("El sistema aplica tres políticas (informativa, advertencia y cuarentena) y una cuarentena de 15, 30, 60 o 120 s que solo "
    "puede afectar al equipo cliente del inventario. Las limitaciones principales son el tamaño del entorno, la ausencia de "
    "tráfico de fondo y el uso exclusivo de marcadores benignos; las reglas generales ET Open se cargan solo en modo de "
    "observación. Por tanto, los resultados describen el laboratorio y no permiten afirmar que el sistema detecte cualquier "
    "ataque real.")

# ====================================================================== 3. OBJETIVOS
d.h(1, "3. Objetivos")
d.h(2, "3.1 Objetivo general")
d.p("Diseñar e implementar una plataforma de administración y seguridad basada en SDN que detecte eventos de laboratorio con "
    "Suricata y aísle de forma temporal y automática al equipo que los origina, conservando la disponibilidad del servicio "
    "académico y del acceso administrativo.")
d.h(2, "3.2 Objetivos específicos")
d.vinetas([
    "Construir tres máquinas virtuales con KVM y libvirt, con una red de administración aislada y una red experimental cuyo "
    "único camino sea un conmutador Open vSwitch controlado por OpenFlow 1.3.",
    "Desarrollar un controlador OS-Ken que reenvíe el tráfico y aplique cuarentenas con flujos de descarte de caducidad "
    "automática, confirmados por barrera OpenFlow.",
    "Integrar Suricata y un procesador de alertas que clasifique cada evento en tres políticas y verifique la identidad del "
    "equipo antes de aislarlo.",
    "Ofrecer una API REST y un panel web que muestren, sin datos simulados, la topología, las alertas, las cuarentenas y las "
    "métricas.",
    "Evaluar el sistema con 20 cuarentenas controladas y 20 sesiones de navegación ordinaria, midiendo tiempos de respuesta y "
    "recuperación, porcentaje de éxito, disponibilidad y consumo de recursos.",
])

# ====================================================================== 4. MARCO TEÓRICO
d.h(1, "4. Marco teórico y estado del arte")
d.h(2, "4.1 Administración de redes y disponibilidad")
d.p("Administrar una red implica planificar su direccionamiento, configurar sus equipos, supervisar su funcionamiento y responder "
    "ante fallos o incidentes. Uno de sus objetivos centrales es la disponibilidad, es decir, la proporción de tiempo en que un "
    "servicio responde correctamente. En CENTINELA la disponibilidad se mide directamente: un monitor consulta el portal desde el "
    "equipo cliente y registra cada respuesta.")
d.h(2, "4.2 Virtualización con KVM, QEMU y libvirt")
d.p("KVM convierte el núcleo Linux en un hipervisor que aprovecha las extensiones de virtualización del procesador, y QEMU emula "
    "los dispositivos de cada máquina virtual (Kivity et al., 2007). Sobre ellos, libvirt ofrece una interfaz común para definir "
    "máquinas, redes y almacenamiento de forma declarativa (The libvirt Project, s. f.), lo que permite reconstruir el laboratorio "
    "con scripts.")
d.h(2, "4.3 Redes tradicionales y redes definidas por software")
d.p("En una red tradicional cada conmutador decide por sí mismo cómo reenviar el tráfico a partir de su propia configuración. Las "
    "SDN separan el plano de control, que decide qué hacer con el tráfico, del plano de datos, que reenvía los paquetes según esas "
    "decisiones; el control se concentra en un controlador con visión global que programa los conmutadores mediante un protocolo "
    "estándar (Kreutz et al., 2015). McKeown et al. (2008) propusieron OpenFlow precisamente para experimentar en redes de campus "
    "sin alterar el equipamiento, un contexto muy cercano al de este proyecto.")
d.h(2, "4.4 OpenFlow 1.3, Open vSwitch y OS-Ken")
d.p("OpenFlow define cómo el controlador programa las tablas de flujos de un conmutador. Cada flujo combina criterios de "
    "coincidencia, como el puerto de entrada o las direcciones MAC, con una prioridad, unas acciones y dos temporizadores: "
    "`idle_timeout`, que elimina el flujo tras un periodo sin tráfico, y `hard_timeout`, que lo elimina al cumplirse un plazo fijo. "
    "Los mensajes de barrera confirman que el conmutador procesó las órdenes anteriores (Open Networking Foundation [ONF], 2015). "
    "Open vSwitch es un conmutador virtual de código abierto que implementa OpenFlow (Pfaff et al., 2015), y OS-Ken es un marco "
    "en Python para escribir controladores que reaccionan a eventos OpenFlow, mantenido en el ecosistema OpenStack (OpenStack, s. f.).")
d.h(2, "4.5 Sistemas IDS e IPS y Suricata")
d.p("Un sistema de detección de intrusiones (IDS) analiza el tráfico para identificar posibles incidentes, y un sistema de "
    "prevención (IPS) puede además bloquearlos (Scarfone & Mell, 2007). La detección por firmas compara el tráfico con patrones "
    "conocidos: produce alertas precisas, pero no reconoce lo que sus reglas no describen (Liao et al., 2013). Suricata es un motor "
    "IDS e IPS de código abierto que inspecciona protocolos de aplicación y registra sus eventos en JSON (Open Information Security "
    "Foundation [OISF], 2024). En CENTINELA, Suricata actúa como IDS pasivo sobre una copia del tráfico y el bloqueo lo ejecuta "
    "la SDN, lo que produce un comportamiento de prevención sin colocar el sensor en el camino de los paquetes.")
d.h(2, "4.6 Monitorización, segmentación y políticas de aislamiento")
d.p("Un puerto espejo copia los paquetes de un conmutador hacia un puerto de análisis. La segmentación separa la red en zonas, y "
    "una práctica habitual es mantener la administración fuera de banda, para gestionar los equipos aunque la red de servicio "
    "falle. Las políticas de aislamiento gradúan la respuesta: registrar, marcar para revisión o cortar el tráfico durante un "
    "tiempo. CENTINELA aplica las tres ideas.")
d.h(2, "4.7 Antecedentes sobre respuesta automatizada en SDN")
d.p("Dabbagh et al. (2015) señalan que la visión global y la programabilidad del controlador facilitan respuestas rápidas, pero "
    "convierten al controlador en un punto crítico. Yan et al. (2016) revisan el uso de SDN para defender entornos en la nube "
    "instalando reglas de filtrado de forma dinámica y advierten del riesgo de saturar el canal de control. CENTINELA sigue esta "
    "línea con un enfoque acotado: no propone un método de detección nuevo, sino que integra herramientas maduras, añade "
    "salvaguardas contra aislamientos indebidos o indefinidos y mide cada etapa de la respuesta.")

# ====================================================================== 5. MATERIALES Y MÉTODOS
d.h(1, "5. Materiales y métodos")
d.h(2, "5.1 Enfoque y metodología de desarrollo")
d.p("Se siguió un enfoque experimental aplicado: se construyó un sistema funcional y se evaluó con mediciones tomadas en el propio "
    "laboratorio. El desarrollo se dividió en quince fases incrementales, desde la preparación de recursos sin conexión hasta las "
    "pruebas de integración, la automatización y la documentación. Cada fase produjo scripts idempotentes, que pueden repetirse "
    "sin efectos no deseados, y una batería de pruebas que debía superarse antes de continuar; entre ellas, 63 pruebas unitarias "
    "del controlador, el procesador, la API y el portal.")
d.h(2, "5.2 Hardware, sistema anfitrión y herramientas")
d.p("El laboratorio se ejecutó en un portátil con procesador Intel Core i5-12450H de 12 hilos, 23 GiB de RAM y Linux Mint 22.2. "
    "La Tabla 1 resume las herramientas y versiones, comprobadas en el anfitrión y en las máquinas virtuales.")
d.tabla("Herramientas y versiones verificadas", ["Herramienta", "Versión", "Uso en CENTINELA"], [
    ["KVM, QEMU y libvirt", "QEMU 8.2.2 · libvirt 10.0.0", "Hipervisor, máquinas y redes virtuales"],
    ["Ubuntu Server (VM)", "24.04.5 LTS", "Sistema de las tres máquinas virtuales"],
    ["Open vSwitch · OS-Ken", "3.3.9 · 3.1.1", "Conmutador br-exp y controlador SDN"],
    ["Suricata", "7.0.3", "IDS sobre el puerto espejo"],
    ["Python · FastAPI · SQLAlchemy", "3.12.3 · 0.168.1 · 2.1.10", "Controlador, alertas, API y portal"],
    ["MySQL · Nginx", "8.0.46 · 1.24.0", "Base de datos y proxy del portal"],
    ["React · Vite · TypeScript", "19.3 · 8.4 · 5.9", "Panel web (dashboard)"],
], anchos=[3.4, 3.4, 4.6], nota="Versiones obtenidas de los equipos y de los archivos de dependencias fijadas del proyecto.")
d.h(2, "5.3 Máquinas virtuales, direccionamiento y redes")
d.p("Las tres máquinas se crearon a partir de una única imagen de Ubuntu Server 24.04, verificada con su suma SHA-256 y su firma "
    "oficial, y aprovisionada con cloud-init (Tabla 2). La red de administración `centinela-mgmt` (192.168.150.0/24) se usa para "
    "SSH, despliegues y agentes; solo tuvo salida a Internet durante el aprovisionamiento y sus puertos hacia Lab-Victima y "
    "Lab-Cliente están aislados entre sí, para que no exista un atajo que evite la SDN. La red experimental (10.10.0.0/24) está "
    "formada por dos enlaces punto a punto, `centinela-exp-v` y `centinela-exp-c`, que unen cada máquina con Lab-Centinela.")
d.tabla("Configuración de las máquinas virtuales", ["Máquina", "vCPU", "RAM", "Disco", "Administración", "Experimental", "Función"], [
    ["Lab-Centinela", "4", "4 GiB", "25 GB", "192.168.150.10", "10.10.0.1", "OVS, OS-Ken, Suricata, alertas, API y panel"],
    ["Lab-Victima", "2", "2 GiB", "15 GB", "192.168.150.20", "10.10.0.10", "Portal académico, Nginx y MySQL"],
    ["Lab-Cliente", "2", "2 GiB", "15 GB", "192.168.150.30", "10.10.0.20", "Tráfico legítimo y marcadores benignos"],
], anchos=[2.3, 1.15, 1.2, 1.3, 2.75, 2.2, 4.1], alinear=["left", "center", "center", "center", "left", "left", "left"], tam=10)
d.h(2, "5.4 Procedimiento experimental y variables")
d.p("El experimento se automatizó con el script `experimento_fase12.py`. La duración de la cuarentena se fijó en 15 s solo durante "
    "la prueba y después se restauró a los 30 s habituales de las demostraciones. El script lanzó 20 veces seguidas el escenario de "
    "cuarentena del servidor y exigió, antes y después de cada ejecución, un estado de reposo completo: ninguna cuarentena activa, "
    "ninguna demostración en curso y el portal respondiendo HTTP 200 desde el cliente. Luego ejecutó 20 sesiones de navegación "
    "ordinaria de ocho peticiones cada una (inicio, acceso, perfil, cursos, calificaciones, horario, panel y salida), esperando 3 s "
    "tras cada una para contar alertas y cuarentenas nuevas. La Tabla 3 define las variables.")
d.tabla("Variables e indicadores evaluados", ["Variable", "Definición operativa", "Unidad"], [
    ["Detección", "Marca del paquete en Suricata → alerta leída por el procesador", "ms"],
    ["Procesamiento", "Lectura de la alerta → decisión aplicada y registrada", "ms"],
    ["Aplicación OpenFlow", "Orden al controlador → dos flujos DROP confirmados por barrera", "ms"],
    ["Respuesta total", "Envío del marcador → cuarentena aplicada en el conmutador", "ms"],
    ["Duración efectiva", "Política aplicada → fin registrado por el controlador", "s"],
    ["Recuperación", "Fin de la política → primera respuesta correcta del portal al cliente", "ms"],
    ["Disponibilidad", "Gestión del cliente y portal (HTTP 200) durante la cuarentena", "%"],
    ["Aislamientos incorrectos", "Cuarentenas nuevas tras una navegación ordinaria", "número"],
    ["Recursos", "CPU y RAM de las máquinas, leídas por la API cada 5 s", "% y MiB"],
], anchos=[2.8, 6.8, 1.4], nota="Un monitor independiente consulta el portal cada 0,1 s más la latencia de la consulta, de modo "
   "que los tiempos no dependen del ritmo de quien presenta. Los relojes de las máquinas se sincronizaron antes de empezar.")
d.p("Los estadísticos (media, mediana, mínimo, máximo, desviación estándar muestral y percentil 95 por interpolación lineal) se "
    "calcularon con `analisis_fase12.py`. Los datos llevan el identificador `fase12-20261216-232258` y no se mezclan con pruebas "
    "anteriores. Un primer intento se interrumpió tras ocho ejecuciones porque una fue rechazada al iniciarse por un fallo de la "
    "API, que se corrigió; ese intento se conservó aparte y no forma parte de la muestra.")

# ====================================================================== 6. ARQUITECTURA
d.h(1, "6. Arquitectura e implementación")
d.h(2, "6.1 Arquitectura general de CENTINELA")
d.p("La Figura 1 resume la arquitectura. Lab-Centinela concentra el plano de control y seguridad (Suricata, el procesador de "
    "alertas, el controlador OS-Ken, la API y el panel) y el plano de datos (el conmutador `br-exp`). Lab-Victima aloja el servicio "
    "que se protege y Lab-Cliente representa a un estudiante. La red experimental, controlada con OpenFlow, y la de "
    "administración, que nunca pasa por la SDN, aparecen separadas.")
d.figura(IMG / "arquitectura.png", "Arquitectura general del laboratorio CENTINELA", 15.9,
         nota="Elaboración propia a partir de la configuración real del laboratorio.")
d.h(2, "6.2 Infraestructura virtualizada y redes")
d.p("La infraestructura se crea con scripts: `01_networks.sh` define las redes, `02_storage.sh` prepara el almacenamiento y "
    "`03_vms.sh` crea las máquinas con cloud-init. Los nombres de interfaz se fijan por dirección MAC (`mgmt0`, `exp0`, `expv0`, "
    "`expc0`) y las tareas con privilegios del anfitrión se reunieron en scripts revisables que ejecuta el usuario. La decisión de "
    "red más importante fue no conectar Lab-Victima y Lab-Cliente a un mismo puente: si compartieran un segmento podrían "
    "comunicarse directamente y el controlador no podría aislarlos. Con enlaces punto a punto, cada máquina ocupa un puerto propio "
    "de `br-exp`, como un equipo físico conectado a un conmutador, mientras la red de administración funciona fuera de banda.")
d.h(2, "6.3 Implementación de Open vSwitch")
d.p("El servicio `centinela-ovs` reaplica en cada arranque la configuración de `br-exp`: solo OpenFlow 1.3, modo "
    "`fail-mode=secure` (sin controlador no se reenvía tráfico nuevo) y puertos fijos, con `expv0` = 1, `expc0` = 2 y `mon0` = 10. "
    "El espejo `mon-exp` copia todo el tráfico hacia `mon0`, donde escucha Suricata. Se verificó que cada paquete aparece una sola "
    "vez en el espejo y que, con el controlador detenido, el cliente no alcanza al servidor.")
d.h(2, "6.4 Controlador SDN con OS-Ken")
d.p("El controlador es un paquete Python propio que se ejecuta como servicio sin privilegios y escucha solo en la interfaz local "
    "(puerto 6653 para OpenFlow y 8080 para su API). Al conectarse el conmutador instala tres reglas base: prioridad 0 para enviar "
    "lo desconocido al controlador, prioridad 100 para descartar lo que entra por el espejo y prioridad 90 para descartar tramas de "
    "las interfaces del anfitrión. Ante un paquete sin flujo, aprende la MAC de origen, consulta la política e instala un flujo de "
    "reenvío de prioridad 10 con `idle_timeout` de 120 s. Cada 5 s solicita estadísticas de flujos y puertos.")
d.h(2, "6.5 Aplicación de políticas mediante OpenFlow")
d.p("La cuarentena usa dos flujos de descarte de prioridad 200, superior a la del reenvío: uno para todo lo que entra por el puerto "
    "del cliente y otro para todo lo dirigido a su MAC. Llevan una cookie propia, distinta de la del reenvío, para que reiniciar el "
    "controlador no borre una cuarentena en curso, y la cuarentena se da por aplicada cuando el conmutador responde a un mensaje "
    "de barrera.")
d.codigo("cookie=0xce4711, priority=200, in_port=2                 actions=drop\n"
         "cookie=0xce4711, priority=200, dl_dst=52:54:00:ce:02:1e  actions=drop\n"
         "(ambos con hard_timeout igual a la duración de la cuarentena)")
d.p("El `hard_timeout` hace que el propio conmutador retire el bloqueo al vencer el plazo, aunque fallen el procesador o el "
    "controlador. Durante las pruebas se descubrió una condición de carrera: un paquete que llegaba al controlador justo al "
    "aplicar la cuarentena podía convertirse en un descarte ordinario con `idle_timeout`, renovado indefinidamente por los "
    "reintentos del cliente. Se corrigió instalando primero los descartes, borrando después el reenvío y sin convertir nunca una "
    "decisión de cuarentena en flujo.", extra_ppr='<w:spacing w:before="120"/>')
d.h(2, "6.6 Monitorización con Suricata")
d.p("Suricata 7.0.3 captura únicamente `mon0`. Su configuración se genera a partir del archivo de la distribución: la red interna "
    "se limita a 10.10.0.0/24, se desactiva la validación de sumas de comprobación (las interfaces virtuales delegan ese cálculo) "
    "y, por privacidad, no se guardan cargas útiles ni cuerpos HTTP. Se cargan tres reglas locales propias y 3 957 reglas ET Open "
    "en modo de observación (Tabla 4). Las reglas locales solo se activan con una ruta reservada (`/centinela-demo/<tipo>`) y una "
    "cabecera explícita que ningún enlace del portal utiliza.")
d.tabla("Reglas locales de demostración y su efecto", ["SID", "Evento de laboratorio", "Política", "Efecto"], [
    ["9100001", "Marcador informativo", "Informativa", "Se registra; la conectividad se mantiene"],
    ["9100002", "Marcador de advertencia", "Advertencia", "Se registra y se marca para revisión"],
    ["9100003", "Marcador de cuarentena", "Cuarentena", "Aislamiento temporal, solo de Lab-Cliente"],
    ["ET Open", "3 957 reglas generales", "Observación", "Solo registro; nunca provocan cuarentena"],
], anchos=[1.4, 3.2, 2.2, 4.6])
d.h(2, "6.7 Procesamiento de alertas y motor de políticas")
d.p("El procesador lee `eve.json` de forma incremental cada 0,25 s, gestiona la rotación del archivo y reanuda la lectura tras un "
    "reinicio. Cada línea se identifica con su huella SHA-256 y se guarda en la misma transacción que la posición del lector, de "
    "modo que no se pierden ni se duplican eventos. Las alertas se almacenan en SQLite, en UTC, con sus tiempos medidos, y un "
    "evento de más de 120 s nunca provoca una cuarentena. Antes de aislar, el motor comprueba que la regla esté autorizada, que el "
    "origen sea el único equipo aislable del inventario (Lab-Cliente) y que su IP y su MAC coincidan con lo registrado; el "
    "controlador repite la verificación y exige que la MAC esté aprendida en el puerto esperado. Así no puede aislarse el "
    "servidor, el nodo de control, el anfitrión ni la administración, ni actuarse solo por una IP que podría falsificarse.")
d.h(2, "6.8 Cuarentena y recuperación automática")
d.p("Un evento repetido no prolonga la cuarentena y la duración máxima es de 120 s. El estado se guarda en disco: si el "
    "controlador se reinicia, reinstala las cuarentenas activas con el tiempo restante, y cada 5 s compara las cuarentenas "
    "registradas con los flujos reales para reponer o eliminar descartes. Cuando una cuarentena está por vencer, la API activa un "
    "monitor que consulta el portal desde el cliente y registra el instante exacto de la recuperación. También existe una "
    "restauración manual que exige acceso administrativo y queda auditada.")
d.h(2, "6.9 Portal académico y MySQL")
d.p("El servicio protegido es el portal de la Universidad de Pinoalto, con acceso, cursos, calificaciones, horario y perfil, "
    "construido con Nginx, FastAPI y MySQL 8.0 (Figura 2). Nginx escucha solo en 10.10.0.10 y la API y la base de datos solo en la "
    "interfaz local. El portal usa contraseñas con hash scrypt, consultas parametrizadas, cookies `HttpOnly` y `SameSite=Strict`, "
    "límite de intentos de acceso y cabeceras de seguridad. Sus datos son ficticios y reproducibles.")
d.figura(IMG / "portal_inicio.png", "Panel del estudiante en el portal académico de demostración", 12,
         nota="Portal accedido desde Lab-Cliente por la red experimental. Institución y datos ficticios.")
d.h(2, "6.10 API REST y WebSocket")
d.p("La API, desarrollada con FastAPI, reúne la información real sin duplicar lógica: consulta el controlador, lee la base de "
    "alertas en solo lectura y obtiene métricas de agentes ligeros en Lab-Victima y Lab-Cliente. Ofrece quince módulos bajo "
    "`/api/v1` (estado, topología, dispositivos, flujos, alertas, cuarentenas, métricas, historial, demostraciones y reportes, "
    "entre otros) y un canal WebSocket que envía el estado cada segundo con la hora del servidor. Escucha solo en 127.0.0.1:8090, "
    "se accede por un túnel SSH de administración, distingue los roles de administrador y observador, aplica protección CSRF y "
    "auditoría, y no ejecuta órdenes arbitrarias: los marcadores los envía el agente del cliente con destinos fijos.")
d.h(2, "6.11 Dashboard interactivo y topología isométrica")
d.p("El panel se desarrolló con React, TypeScript y Vite, con tipografías e iconos locales. La vista de resumen (Figura 3) muestra "
    "indicadores calculados con datos reales: equipos disponibles, alertas, cuarentenas activas y tiempo medio de respuesta. Hay "
    "además vistas de topología, dispositivos, alertas, cuarentenas, métricas, historial, reportes y un modo de exposición.")
d.figura(IMG / "resumen.png", "Vista de resumen del dashboard de CENTINELA", 15.5)
d.p("La topología se dibuja con una vista isométrica propia en SVG (Figura 4). Las partículas siguen el sentido real del tráfico y "
    "su cantidad es proporcional a los contadores OpenFlow; un enlace sin tráfico permanece quieto. Durante una cuarentena el "
    "equipo se vuelve rojo, aparece un candado con cuenta regresiva sincronizada con el servidor y el enlace experimental se "
    "dibuja cortado. La vista clásica con Cytoscape se conserva como alternativa.")
d.figura(IMG / "topologia.png", "Topología isométrica de la red en funcionamiento normal", 11.5,
         nota="Las etiquetas «paq/s» indican la tasa medida en cada enlace experimental.")
d.h(2, "6.12 Automatización y funcionamiento sin Internet")
d.p("El script `centinela.sh` reúne la operación en cinco órdenes: `iniciar`, `estado`, `abrir`, `demo` y `detener`. La orden "
    "`iniciar` comprueba libvirt y las redes, enciende las máquinas, espera su acceso SSH, sincroniza los relojes y verifica en "
    "orden Open vSwitch, el controlador, Suricata, el procesador, la API, el portal y los agentes. No usa esperas fijas: cada paso "
    "tiene un límite de tiempo e informa del componente que falla. Es idempotente, y `detener` apaga las máquinas en orden "
    "inverso sin forzarlas. Desde el inicio se exigió trabajar sin Internet: la imagen base, los paquetes, las bibliotecas, Node.js "
    "y las reglas (unos 1,1 GB) se descargaron y verificaron previamente, y el script `check_offline.sh` comprueba 24 condiciones "
    "de preparación.")

# ====================================================================== 7. FUNCIONAMIENTO
d.h(1, "7. Funcionamiento del sistema")
d.p("El evento de prueba no es un ataque: es una petición HTTP inocua a una ruta reservada, con una cabecera explícita, cuyo único "
    "propósito es activar la regla 9100003 de forma reproducible. Un incidente malicioso real tendría otras características y no "
    "está cubierto por esta evaluación.")
d.h(2, "7.1 Navegación ordinaria y recorrido de una petición")
d.p("Cuando un estudiante abre el portal desde Lab-Cliente, la petición sale por `exp0` y llega al puerto 2 de `br-exp`. Si no "
    "existe un flujo para ese par de direcciones, el conmutador consulta al controlador, que aprende la MAC de origen e instala el "
    "reenvío hacia el puerto 1; los paquetes siguientes ya no pasan por el controlador. En Lab-Victima, Nginx entrega la petición a "
    "FastAPI, que consulta MySQL y responde por el mismo camino. A la vez, el espejo copia cada trama hacia `mon0`, donde Suricata la "
    "inspecciona sin intervenir en el reenvío.")
d.h(2, "7.2 Evento, detección, registro y política")
d.p("La Figura 5 resume las etapas con los valores medios del experimento. El agente de Lab-Cliente envía el marcador; el conmutador "
    "lo reenvía al portal y lo copia al espejo; Suricata reconoce la regla 9100003 y escribe el evento con las direcciones IP y MAC "
    "de origen. El procesador lo lee en su siguiente consulta, registra la alerta de severidad alta y, tras verificar la "
    "identidad, solicita la cuarentena a la API local del controlador, protegida con un token que nunca sale de Lab-Centinela.")
d.figura(IMG / "flujo.png", "Etapas de detección y respuesta ante el marcador de cuarentena", 14.5,
         nota="Elaboración propia. Los tiempos son medias de las 20 ejecuciones de la fase 12.")
d.h(2, "7.3 Aplicación de la cuarentena y acceso administrativo")
d.p("El controlador instala los dos descartes de prioridad 200, espera la confirmación de barrera y borra el reenvío del cliente, "
    "que deja de comunicarse por la red experimental. Su interfaz de administración, en cambio, no pasa por `br-exp`, por lo que el "
    "administrador puede seguir accediendo por SSH y el portal continúa atendiendo al resto de la red. La Figura 6 muestra este "
    "estado en el modo de exposición, con la etapa de cuarentena resaltada y el temporizador en curso.")
d.figura(IMG / "expo_cuarentena.png", "Modo exposición durante una cuarentena activa con cuenta regresiva", 14,
         nota="El panel lateral marca las etapas confirmadas por el servidor; el candado muestra el tiempo restante.")
d.h(2, "7.4 Recuperación automática")
d.p("Al vencer el plazo, Open vSwitch elimina los descartes y el controlador registra el fin en su revisión de cada segundo. Cuando "
    "el cliente vuelve a enviar tráfico, el controlador reinstala el reenvío y el monitor detecta la primera respuesta correcta "
    "del portal (Figura 7). Al final, el modo de exposición muestra los tiempos medidos de esa ejecución (Figura 8).")
d.figura(IMG / "topologia_recuperacion.png", "Recuperación automática de la conectividad de Lab-Cliente", 10.5)
d.figura(IMG / "resultados.png", "Pantalla de resultados medidos al terminar una demostración real", 11.5,
         nota="Demostración completa con cuarentena de 30 s, la duración habitual de las demostraciones.")

# ====================================================================== 8. RESULTADOS
d.h(1, "8. Resultados experimentales")
d.p(f"Los resultados corresponden solo al experimento `{RES['experimento']}`, realizado el 16 de diciembre de 2026 entre las 23:23 "
    "y las 23:30 (hora de Perú), con cuarentenas de 15 s; las demostraciones habituales usan 30 s y no se incluyen aquí.")
d.h(2, "8.1 Efectividad de la cuarentena y disponibilidad")
d.p(f"Las {IND['demostraciones_total']} ejecuciones terminaron con éxito, sin rechazos al iniciarse y con los diez pasos del "
    "escenario confirmados. En todas, la administración del cliente siguió disponible, el portal respondió HTTP 200 a "
    "Lab-Centinela y el sistema volvió a un reposo completo (Tabla 5).")
d.tabla("Indicadores de éxito y disponibilidad", ["Indicador", "Resultado", "Porcentaje"], [
    ["Cuarentenas aplicadas y revertidas correctamente", f"{IND['demostraciones_exito']} de {IND['demostraciones_total']}", f"{n(IND['porcentaje_exito_demostraciones'], 0)} %"],
    ["Administración del cliente disponible durante la cuarentena", f"{IND['demostraciones_total']} de {IND['demostraciones_total']}", f"{n(IND['porcentaje_admin_disponible'], 0)} %"],
    ["Portal disponible desde Lab-Centinela durante la cuarentena", f"{IND['demostraciones_total']} de {IND['demostraciones_total']}", f"{n(IND['porcentaje_victima_200_desde_centinela'], 0)} %"],
    ["Recuperación completa verificada tras cada ejecución", f"{IND['demostraciones_total']} de {IND['demostraciones_total']}", f"{n(IND['porcentaje_recuperacion_completa_verificada'], 0)} %"],
    ["Sesiones de navegación ordinaria correctas", f"{IND['navegaciones_exito']} de {IND['navegaciones_total']}", f"{n(IND['porcentaje_exito_navegacion'], 0)} %"],
    ["Peticiones legítimas con respuesta HTTP 200", f"{IND['peticiones_navegacion'] - IND['peticiones_no_200']} de {IND['peticiones_navegacion']}", "100 %"],
    ["Aislamientos incorrectos observados", str(IND["aislamientos_incorrectos"]), "0 %"],
    ["Alertas generadas por la navegación ordinaria", str(IND["alertas_en_navegacion"]), "—"],
], anchos=[6.2, 2.4, 2], alinear=["left", "center", "center"])
d.h(2, "8.2 Tiempos de detección y respuesta")
d.p("La Tabla 6 recoge los estadísticos de los tiempos medidos. Los tiempos se expresan en milisegundos y las duraciones en "
    "segundos.")
d.tabla("Estadísticos de los tiempos medidos (n = 20)", ["Métrica", "Unidad", "n", "Media", "Mediana", "Mín.", "Máx.", "DE", "P95"], [
    fila_est("deteccion_ms", "Detección", "ms"),
    fila_est("procesamiento_ms", "Procesamiento", "ms"),
    fila_est("aplicacion_openflow_ms", "Aplicación OpenFlow", "ms"),
    fila_est("evento_a_politica_ms", "Evento → política", "ms"),
    fila_est("respuesta_total_ms", "Respuesta total", "ms"),
    fila_est("duracion_efectiva_ms", "Duración efectiva", "s", 3, 0.001),
    fila_est("interrupcion_efectiva_ms", "Interrupción observada", "s", 3, 0.001),
    fila_est("recuperacion_ms", "Recuperación", "ms"),
], anchos=[3.1, 1.25, 0.7, 1.4, 1.4, 1.3, 1.3, 1.2, 1.3],
   alinear=["left", "center", "center", "right", "right", "right", "right", "right", "right"],
   nota="DE: desviación estándar muestral. P95: percentil 95 por interpolación lineal. Duración configurada: 15 s.")
d.p(f"La respuesta total, desde la orden de enviar el marcador hasta la cuarentena confirmada en el conmutador, fue de "
    f"{n(M['respuesta_total_ms']['media'])} ms de media, con un mínimo de {n(M['respuesta_total_ms']['min'])} ms y un máximo de "
    f"{n(M['respuesta_total_ms']['max'], 0)} ms. Casi todo ese tiempo corresponde a la detección "
    f"({n(M['deteccion_ms']['media'])} ms); la programación del conmutador tomó {n(M['aplicacion_openflow_ms']['media'])} ms y el "
    f"procesamiento completo de la alerta, que incluye esa aplicación y su registro, {n(M['procesamiento_ms']['media'])} ms "
    "(Figura 9).")
d.figura(IMG / "g_01_respuesta_por_ejecucion.png", "Tiempos de detección, procesamiento, OpenFlow y respuesta total por ejecución", 12.5)
d.p(f"La detección es también la medida más variable (DE = {n(M['deteccion_ms']['desv_estandar'])} ms), como se aprecia en la "
    "Figura 10. La causa está en el diseño del procesador, que lee `eve.json` mediante consultas cada 0,25 s: cada evento espera "
    "hasta la siguiente lectura entre 0 y 250 ms, y los valores observados (24 a 250 ms) coinciden con ese intervalo. La "
    "variabilidad procede, por tanto, de la forma de leer el registro y no de la red ni del conmutador.")
d.figura(IMG / "g_05_distribucion_tiempos.png", "Distribución de los tiempos medidos en las 20 ejecuciones", 12.5,
         nota="Diagramas de caja: la caja abarca del primer al tercer cuartil, la línea interior es la mediana y los puntos son las ejecuciones.")
d.h(2, "8.3 Duración efectiva y recuperación")
d.p(f"La duración efectiva fue de {n(M['duracion_efectiva_ms']['media'] / 1000, 2)} s de media, entre "
    f"{n(M['duracion_efectiva_ms']['min'] / 1000, 2)} y {n(M['duracion_efectiva_ms']['max'] / 1000, 2)} s (Figura 11): siempre "
    f"superó a la configurada en menos de un segundo, con un exceso medio de {n(IND['exceso_duracion_ms_medio'], 0)} ms. Open "
    "vSwitch comprueba la caducidad de los flujos con una granularidad de un segundo aproximadamente, y el controlador revisa las "
    f"cuarentenas vencidas cada segundo. La interrupción observada desde el cliente "
    f"({n(M['interrupcion_efectiva_ms']['media'] / 1000, 2)} s de media) confirma que el bloqueo nunca se prolongó más allá del "
    f"segundo siguiente al plazo. Tras retirarse la política, el portal volvió a responder en {n(M['recuperacion_ms']['media'])} ms de "
    f"media (mediana {n(M['recuperacion_ms']['mediana'])} ms, máximo {n(M['recuperacion_ms']['max'])} ms; Anexo E), intervalo que "
    "suma el reaprendizaje de la dirección del cliente y la espera hasta el siguiente sondeo del monitor.")
d.figura(IMG / "g_03_duracion_efectiva.png", "Duración efectiva de cada cuarentena frente a los 15 s configurados", 12.5)
d.h(2, "8.4 Navegación ordinaria y consumo de recursos")
d.p(f"Las 20 sesiones de navegación completaron sus ocho peticiones, con {IND['peticiones_navegacion']} respuestas HTTP 200, sin "
    f"alertas ni cuarentenas: no hubo aislamientos incorrectos. Cada sesión tardó {n(M['navegacion_total_ms']['media'])} ms de "
    f"media. Durante las ejecuciones, Lab-Centinela usó un {n(M['centinela_cpu_media_pct']['media'])} % de CPU de media (máximo "
    f"puntual {n(M['centinela_cpu_max_pct']['max'])} %) y unos {n(M['centinela_ram_media_mib']['media'], 0)} MiB de memoria, el "
    f"{n(M['centinela_ram_media_pct']['media'], 1)} % de sus 4 GiB; Lab-Victima promedió un "
    f"{n(M['victima_cpu_media_pct']['media'])} % de CPU y Lab-Cliente un {n(M['cliente_cpu_media_pct']['media'])} % (Anexo E). "
    "Estas lecturas se toman cada 5 s, por lo que pueden no reflejar picos muy breves.")
d.h(2, "8.5 Validación de la automatización")
d.p("La validación de `centinela.sh` de extremo a extremo superó las diez comprobaciones (Tabla 7). Tras los cambios finales se "
    "repitieron además las pruebas de la API (20 de 20), del panel (15 de 15) y de las métricas (11 de 11), sin fallos.")
d.tabla("Validación de la automatización con centinela.sh", ["Prueba", "Resultado"], [
    ["Apagado ordenado (Cliente → Víctima → Centinela), sin forzar", "Correcto, 6,4 s"],
    ["Arranque desde las máquinas apagadas", "Correcto, 20,6 s; 29 comprobaciones"],
    ["Segunda ejecución de iniciar (idempotencia)", "Correcto, 5,9 s"],
    ["Dashboard accesible por el túnel de administración", "HTTP 200"],
    ["Portal accesible por la red experimental", "HTTP 200"],
    ["Dashboard dibujado en el navegador", "Correcto (2 capturas)"],
    ["Demostración completa en la terminal", "17 de 17 comprobaciones"],
    ["Recuperación automática sin intervención", "0 cuarentenas activas; HTTP 200"],
    ["Funcionamiento sin Internet", "24 de 24 condiciones"],
    ["Total", "10 de 10 verificaciones"],
], anchos=[7, 4])

# ====================================================================== 9. DISCUSIÓN
d.h(1, "9. Discusión")
d.p("Dentro del laboratorio, la combinación de un IDS pasivo con un controlador SDN produjo una respuesta eficaz y acotada: las 20 "
    "cuarentenas afectaron al equipo correcto, duraron lo previsto y se revirtieron solas, y ninguna de las 160 peticiones "
    "legítimas se vio afectada. Esto concuerda con Kreutz et al. (2015) y Dabbagh et al. (2015) sobre la capacidad del control "
    "centralizado para aplicar respuestas finas: el bloqueo afecta a un puerto y a una dirección, no a un segmento completo.")
d.p("Una respuesta media de 136 ms, con un percentil 95 de 251 ms, es muy inferior a los minutos que puede requerir una "
    "intervención manual. El análisis por etapas señala además dónde mejorar: la aplicación OpenFlow y la decisión de la política "
    "suman pocos milisegundos, y la mayor parte del tiempo se debe a la lectura periódica del registro de Suricata. Una entrega "
    "inmediata de eventos reduciría previsiblemente la respuesta a unas decenas de milisegundos, aunque esa hipótesis no se ha "
    "comprobado en este trabajo.")
d.p("El consumo fue moderado (alrededor del 2 % de CPU y 706 MiB en el nodo de control) y la continuidad del servicio descansó en "
    "dos decisiones de diseño: la administración fuera de banda, que conserva el control del equipo aislado, y el `hard_timeout`, "
    "que garantiza el fin de la cuarentena aunque falle el software de control. Esta última responde a las advertencias de "
    "Dabbagh et al. (2015) sobre la dependencia del controlador y de Yan et al. (2016) sobre la carga del canal de control. La "
    "observación centralizada también ayudó durante el desarrollo, pues permitió detectar y corregir una condición de carrera que "
    "podía dejar un aislamiento indefinido y una comprobación basada en un estado desactualizado.")
d.p("Los resultados deben interpretarse con prudencia. La muestra es de 20 ejecuciones por condición, en un único anfitrión, con un "
    "solo equipo aislable, sin tráfico de fondo y con un único evento diseñado para ser detectado. La detección por firmas solo "
    "reconoce lo que describen sus reglas (Liao et al., 2013), y las reglas generales se usaron únicamente para observar. Por "
    "ello, los datos no pueden generalizarse a redes de producción ni demuestran que el sistema detecte cualquier ataque real; "
    "tampoco se evaluaron alta carga, varios clientes ni la protección del controlador frente a ataques.")

# ====================================================================== 10. CONCLUSIONES
d.h(1, "10. Conclusiones")
d.p("Se cumplió el objetivo general: CENTINELA detecta eventos de laboratorio con Suricata y aísla de forma temporal y automática "
    "al equipo que los genera mediante OpenFlow 1.3, conservando el servicio académico y el acceso administrativo.")
d.p("La infraestructura de tres máquinas virtuales hizo que el único camino entre cliente y servidor fuera un conmutador "
    "controlado por OS-Ken, y la separación entre red experimental y de administración mantuvo la gestión del equipo aislado en "
    "el 100 % de las cuarentenas.")
d.p(f"El controlador aplicó cada cuarentena en {n(M['aplicacion_openflow_ms']['media'])} ms de media y, gracias al "
    "`hard_timeout`, las 20 cuarentenas terminaron sin intervención manual, sin exceder en más de un segundo la duración "
    "configurada.")
d.p(f"El procesamiento de alertas distinguió las tres políticas y verificó la identidad antes de actuar. El tiempo desde el envío "
    f"del marcador hasta el aislamiento fue de {n(M['respuesta_total_ms']['media'])} ms de media, y la conectividad se recuperó en "
    f"{n(M['recuperacion_ms']['media'])} ms tras vencer la política, sin aislamientos incorrectos en 160 peticiones legítimas.")
d.p("La API y el panel permitieron administrar el laboratorio con datos reales, y `centinela.sh` automatizó su operación con 10 de "
    "10 verificaciones superadas y funcionamiento completo sin Internet.")

# ====================================================================== 11. RECOMENDACIONES
d.h(1, "11. Recomendaciones")
d.p("Se recomienda sustituir la lectura periódica de `eve.json` por una entrega inmediata de eventos y volver a medir la "
    "respuesta; ampliar el laboratorio con más clientes, varios conmutadores y tráfico de fondo para estudiar el controlador bajo "
    "carga; e incorporar políticas adicionales, como limitar la tasa o redirigir a una red de revisión, junto con un controlador "
    "redundante.")
d.p("En seguridad, conviene cifrar con TLS la API, el panel y el portal, que en el laboratorio usan HTTP en una red cerrada, y "
    "proteger el canal OpenFlow si el controlador se separa del conmutador. Cualquier evaluación con tráfico real o con "
    "herramientas de prueba de intrusión debería realizarse en otros entornos debidamente autorizados, manteniendo el principio "
    "de respuestas acotadas, reversibles y verificables.")

# ====================================================================== REFERENCIAS
d.h(1, "Referencias", salto=True)
REFS = [
    "Dabbagh, M., Hamdaoui, B., Guizani, M., & Rayes, A. (2015). Software-defined networking security: Pros and cons. "
    "*IEEE Communications Magazine, 53*(6), 73–79. [[https://doi.org/10.1109/MCOM.2015.7120048]]",
    "Kivity, A., Kamay, Y., Laor, D., Lublin, U., & Liguori, A. (2007). kvm: The Linux virtual machine monitor. En "
    "*Proceedings of the Linux Symposium* (Vol. 1, pp. 225–230). [[https://www.kernel.org/doc/ols/2007/ols2007v1-pages-225-230.pdf]]",
    "Kreutz, D., Ramos, F. M. V., Veríssimo, P. E., Rothenberg, C. E., Azodolmolky, S., & Uhlig, S. (2015). "
    "Software-defined networking: A comprehensive survey. *Proceedings of the IEEE, 103*(1), 14–76. "
    "[[https://doi.org/10.1109/JPROC.2014.2371999]]",
    "Liao, H.-J., Lin, C.-H. R., Lin, Y.-C., & Tung, K.-Y. (2013). Intrusion detection system: A comprehensive review. "
    "*Journal of Network and Computer Applications, 36*(1), 16–24. [[https://doi.org/10.1016/j.jnca.2012.09.004]]",
    "McKeown, N., Anderson, T., Balakrishnan, H., Parulkar, G., Peterson, L., Rexford, J., Shenker, S., & Turner, J. (2008). "
    "OpenFlow: Enabling innovation in campus networks. *ACM SIGCOMM Computer Communication Review, 38*(2), 69–74. "
    "[[https://doi.org/10.1145/1355734.1355746]]",
    "Open Information Security Foundation. (2024). *Suricata user guide* (versión 7.0.3). "
    "[[https://docs.suricata.io/en/suricata-7.0.3/]]",
    "Open Networking Foundation. (2015). *OpenFlow switch specification: Version 1.3.5* (ONF TS-023). "
    "[[https://opennetworking.org/wp-content/uploads/2014/10/openflow-switch-v1.3.5.pdf]]",
    "OpenStack. (s. f.). *os-ken documentation*. Recuperado el 17 de diciembre de 2026, de "
    "[[https://docs.openstack.org/os-ken/latest/]]",
    "Pfaff, B., Pettit, J., Koponen, T., Jackson, E., Zhou, A., Rajahalme, J., Gross, J., Wang, A., Stringer, J., Shelar, P., "
    "Amidon, K., & Casado, M. (2015). The design and implementation of Open vSwitch. En *12th USENIX Symposium on Networked "
    "Systems Design and Implementation (NSDI 15)* (pp. 117–130). USENIX Association. "
    "[[https://www.usenix.org/conference/nsdi15/technical-sessions/presentation/pfaff]]",
    "Scarfone, K., & Mell, P. (2007). *Guide to intrusion detection and prevention systems (IDPS)* (NIST Special Publication "
    "800-94). National Institute of Standards and Technology. [[https://doi.org/10.6028/NIST.SP.800-94]]",
    "The libvirt Project. (s. f.). *libvirt documentation*. Recuperado el 17 de diciembre de 2026, de "
    "[[https://libvirt.org/docs.html]]",
    "Yan, Q., Yu, F. R., Gong, Q., & Li, J. (2016). Software-defined networking (SDN) and distributed denial of service (DDoS) "
    "attacks in cloud computing environments: A survey, some research issues, and challenges. *IEEE Communications Surveys & "
    "Tutorials, 18*(1), 602–622. [[https://doi.org/10.1109/COMST.2015.2487361]]",
]
for r in REFS:
    d.p(r, "Referencia")

# ====================================================================== ANEXOS
d.h(1, "Anexos", salto=True)
d.p("Los anexos reúnen información complementaria: configuración, capturas, evidencias y resultados detallados que apoyan el "
    "cuerpo del informe.", "SinSangria")
d.h(2, "Anexo A. Arquitectura y configuración de la red")
d.tabla("Parámetros del conmutador br-exp y del controlador", ["Parámetro", "Valor", "Motivo"], [
    ["Protocolo", "Solo OpenFlow 1.3", "Requisito del proyecto"],
    ["fail-mode", "secure", "Sin controlador no se reenvía tráfico nuevo"],
    ["datapath-id", "0000000000000001", "Identificador estable para controlador y API"],
    ["Puertos", "expv0 = 1, expc0 = 2, mon0 = 10", "Reglas reproducibles"],
    ["LOCAL", "10.10.0.1/24", "Presencia de Lab-Centinela en la red experimental"],
    ["Controlador", "tcp:127.0.0.1:6653, fuera de banda", "Canal de control solo local"],
    ["Espejo", "mon-exp → mon0", "Copia del tráfico para Suricata"],
    ["Flujos base", "Prioridades 0, 90, 100 y 10 (cookie 0xce4710)", "Table-miss, descartes y reenvío aprendido"],
    ["Cuarentena", "Prioridad 200, cookie 0xce4711, hard_timeout", "Precedencia y caducidad en el conmutador"],
    ["Duraciones", "15, 30, 60 o 120 s (máximo 120 s)", "Evitar aislamientos indefinidos"],
], anchos=[2.4, 4.6, 4.4])

d.h(2, "Anexo B. Capturas de la plataforma CENTINELA")
d.figura(IMG / "dispositivos.png", "Vista de dispositivos con métricas reales de las tres máquinas virtuales", 15.9)
d.figura(IMG / "alertas.png", "Registro de alertas con severidad, regla, acción y estado", 15.9,
         nota="Alertas generadas por los marcadores benignos de demostración (SID 9100001, 9100002 y 9100003).")
d.figura(IMG / "topologia_cuarentena.png", "Topología isométrica durante la cuarentena de Lab-Cliente", 10.5,
         nota="Enlace experimental del cliente cortado; la administración y el enlace del servidor siguen activos.")
d.figura(IMG / "topologia_clasica.png", "Vista clásica de la topología, conservada como alternativa", 9.5)

d.h(2, "Anexo C. Portal académico")
d.figura(IMG / "portal_notas.png", "Vista de calificaciones del portal académico", 12,
         nota="Institución, estudiantes y calificaciones ficticios, generados con una semilla fija.")

d.h(2, "Anexo D. Evidencias de detección y cuarentena")
d.figura(IMG / "cuarentenas.png", "Vista de cuarentenas con la política activa y su historial", 14.5)
d.p("Las evidencias completas de cada fase, incluidos registros, salidas de las pruebas y capturas, se encuentran en la carpeta "
    "`evidence/` del repositorio, organizada por fases.", "SinSangria")

d.h(2, "Anexo E. Resultados experimentales complementarios")
filas = []
for f in FILAS:
    filas.append([f["ejecucion"], n(f["deteccion_ms"], 1), n(f["procesamiento_ms"], 1), n(f["aplicacion_openflow_ms"], 2),
                  n(f["respuesta_total_ms"], 1), n(float(f["duracion_efectiva_ms"]) / 1000, 3), n(f["recuperacion_ms"], 1),
                  n(f["centinela_cpu_media_pct"], 2), "Éxito" if f["resultado"] == "exito" else "Fallo"])
d.tabla("Resultados por ejecución del experimento de la fase 12",
        ["N.º", "Detección (ms)", "Proces. (ms)", "OpenFlow (ms)", "Respuesta (ms)", "Duración (s)", "Recup. (ms)", "CPU (%)", "Resultado"],
        filas, anchos=[0.8, 1.5, 1.4, 1.4, 1.5, 1.4, 1.4, 1.1, 1.3],
        alinear=["center"] + ["right"] * 7 + ["center"], tam=10,
        nota="En todas las ejecuciones la administración siguió disponible, el portal respondió HTTP 200 desde Lab-Centinela y "
             "se confirmaron los 10 pasos del escenario. CPU: media de Lab-Centinela durante la ejecución.")
d.figura(IMG / "g_02_recuperacion_por_ejecucion.png", "Tiempo de recuperación de la conectividad por ejecución", 11.5)
d.figura(IMG / "g_04_cpu_centinela.png", "Consumo de CPU de Lab-Centinela durante cada ejecución", 11.5)
d.figura(IMG / "g_06_ram_centinela.png", "Memoria RAM usada en Lab-Centinela durante cada ejecución", 11.5)

d.h(2, "Anexo F. Manual básico de ejecución")
d.p("Todas las órdenes se ejecutan desde la carpeta del proyecto en el anfitrión. Las credenciales del panel no se incluyen en "
    "este documento y se consultan localmente con la orden indicada.", "SinSangria")
d.codigo("./centinela.sh iniciar --abrir  # enciende, verifica y abre el panel\n"
         "./centinela.sh credenciales     # usuario del panel (terminal local)\n"
         "./centinela.sh estado           # máquinas, servicios y cuarentenas\n"
         "./centinela.sh demo             # demostración completa en terminal\n"
         "./centinela.sh detener          # apagado ordenado, conserva datos\n"
         "\n"
         "Panel:  http://127.0.0.1:8090/  (túnel SSH de administración)\n"
         "Portal: http://127.0.0.1:8088/  (vía Lab-Cliente, red experimental)")
d.p("Para la exposición se recomienda abrir el modo de exposición desde el panel, activar la pantalla completa y pulsar "
    "«Demostración». Si una cuarentena debe retirarse antes de tiempo, puede usarse `scripts/cuarentena.sh restaurar`. La guía "
    "completa se encuentra en `docs/GUIA_EXPOSICION.md`.", "SinSangria", extra_ppr='<w:spacing w:before="160"/>')

d.h(2, "Anexo G. Estructura del código fuente")
d.p(f"El código fuente, la documentación y las evidencias se publican en el repositorio [[{GITHUB}]]. Las imágenes de disco, "
    "las credenciales, los entornos virtuales y los recursos descargados no forman parte del repositorio.", "SinSangria")
d.tabla("Estructura del repositorio", ["Carpeta", "Contenido"], [
    ["infrastructure/", "Redes, almacenamiento y máquinas virtuales (libvirt y cloud-init)"],
    ["controller/", "Controlador OS-Ken, configuración de Open vSwitch y pruebas unitarias"],
    ["suricata/", "Generación de la configuración y reglas locales"],
    ["alerts/", "Procesador de alertas y motor de políticas"],
    ["backend/", "API REST (FastAPI) y motor de demostraciones"],
    ["frontend/", "Panel web (React, TypeScript y Vite)"],
    ["agent/", "Agentes ligeros de Lab-Victima y Lab-Cliente"],
    ["academic-app/", "Portal académico de demostración (Nginx, FastAPI y MySQL)"],
    ["scripts/", "Despliegue, pruebas por fase, experimento y análisis"],
    ["docs/", "Documentación técnica de cada componente y de este informe"],
    ["evidence/", "Registros, capturas y resultados de cada fase"],
    ["centinela.sh", "Control central del laboratorio"],
], anchos=[3, 8.4])

# ====================================================================== GUARDAR
SALIDA.mkdir(exist_ok=True)
borrador = SALIDA / "_borrador.docx"
d.guardar(borrador, estilos_apa(), cabecera_numero(),
          "CENTINELA — Informe académico final", "Dayvid Junior Suaquita Ccanccapa")
r = subprocess.run(["/usr/bin/python3.12", str(Path(__file__).with_name("convertir.py")), str(borrador),
                    str(SALIDA / "Informe_CENTINELA.docx"), str(SALIDA / "Informe_CENTINELA.pdf")],
                   capture_output=True, text=True, timeout=600)
print(r.stdout, r.stderr[-2000:])
borrador.unlink()
print(f"figuras: {d.nfig} · tablas: {d.ntab} · referencias: {len(REFS)}")
