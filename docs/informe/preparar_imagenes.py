#!/usr/bin/env python3
"""Prepara las imágenes del informe (solo herramientas locales).

- Diagramas propios y gráficas de la fase 12 (SVG) → PNG a doble resolución con Firefox sin ventana.
- Capturas reales del proyecto → recortes sin deformar (Pillow, solo recorte, nunca reescalado anisótropo).

  /usr/bin/python3.12 docs/informe/preparar_imagenes.py
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "informe" / "img"
EV = ROOT / "evidence"

SVGS = {  # salida: (svg, ancho, alto)
    "arquitectura.png": (ROOT / "docs/informe/diagramas/arquitectura.svg", 1600, 980),
    "flujo.png": (ROOT / "docs/informe/diagramas/flujo.svg", 1600, 900),
}
for n in ("01_respuesta_por_ejecucion", "02_recuperacion_por_ejecucion", "03_duracion_efectiva",
          "04_cpu_centinela", "05_distribucion_tiempos", "06_ram_centinela"):
    SVGS[f"g_{n}.png"] = (EV / "phase12/graficas" / f"{n}.svg", None, None)

# recortes (x0, y0, x1, y1) en píxeles de la captura original; None = imagen completa
RECORTES = {
    "topologia.png": (EV / "visual_final/final_1920x1080_03_topologia.png", (255, 79, 1544, 1048)),
    "topologia_cuarentena.png": (EV / "visual_final/demo_1920x1080_03_topologia_cuarentena.png", (255, 79, 1544, 1048)),
    "topologia_recuperacion.png": (EV / "visual_final/demo_1920x1080_04_topologia_recuperacion.png", (255, 79, 1544, 1048)),
    "topologia_clasica.png": (EV / "visual_final/clasica_1920x1080_02_topologia.png", (255, 79, 1544, 1048)),
    "resumen.png": (EV / "visual_final/final_1920x1080_04_resumen.png", None),
    "expo_cuarentena.png": (EV / "visual_final/demo_1920x1080_02_expo_cuarentena.png", None),
    "expo_en_curso.png": (EV / "visual_final/demo_1920x1080_01_expo_en_curso.png", None),
    "resultados.png": (EV / "visual_final/demo_1920x1080_05_resultados.png", (400, 258, 1520, 822)),
    "dispositivos.png": (EV / "phase10/screenshots/1920x1080_04_dispositivos.png", (232, 0, 1920, 372)),
    "alertas.png": (EV / "phase10/screenshots/1920x1080_05_alertas.png", (232, 0, 1920, 700)),
    "metricas.png": (EV / "phase10/screenshots/1920x1080_08_metricas.png", None),
    "cuarentenas.png": (EV / "phase10/screenshots/cuarentena_1600x900_04_cuarentenas.png", None),
    "portal_inicio.png": (EV / "phase5/capturas/02_inicio.png", None),
    "portal_login.png": (EV / "phase5/capturas/01_login.png", None),
    "portal_notas.png": (EV / "phase5/capturas/04_calificaciones.png", (0, 0, 1354, 814)),
}


def svg_a_png(svg: Path, png: Path, w=None, h=None):
    txt = svg.read_text()
    if w is None:
        w = int(txt.split('width="')[1].split('"')[0]); h = int(txt.split('height="')[1].split('"')[0])
    prof = tempfile.mkdtemp(prefix="ffinf-")
    # página auxiliar que dibuja el SVG (vectorial) al doble de tamaño → PNG nítido
    html = Path(prof, "doble.html")
    html.write_text(f'<html><body style="margin:0;background:#fff"><img src="{svg.as_uri()}" '
                    f'style="display:block;width:{2 * w}px;height:{2 * h}px"></body></html>')
    subprocess.run(["firefox", "--headless", "--no-remote", "--profile", prof, "--window-size", f"{2 * w},{2 * h}",
                    "--screenshot", str(png), html.as_uri()], capture_output=True, timeout=120)
    shutil.rmtree(prof, ignore_errors=True)
    if not png.exists():
        raise SystemExit(f"no se generó {png}")
    im = Image.open(png)
    print(f"{png.name}: {im.size}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for nombre, (svg, w, h) in SVGS.items():
        svg_a_png(svg, OUT / nombre, w, h)
    for nombre, (src, caja) in RECORTES.items():
        im = Image.open(src).convert("RGB")
        if caja:
            im = im.crop(caja)
        im.save(OUT / nombre, optimize=True)
        print(f"{nombre}: {im.size}")


if __name__ == "__main__":
    main()
