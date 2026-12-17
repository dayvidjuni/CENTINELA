#!/usr/bin/env python3
"""Análisis estadístico de la fase 12 (solo biblioteca estándar; sin descargas).

Lee evidence/phase12/resultados.json (generado por experimento_fase12.py) y produce:
  evidence/phase12/resumen_estadistico.csv   media, mediana, mín, máx, desviación estándar, p95, n
  evidence/phase12/resumen_estadistico.json
  evidence/phase12/graficas/*.svg (+ .png con Firefox sin ventana si está disponible)

Criterios: las estadísticas de tiempos se calculan sobre las ejecuciones con valor medido (n se informa
por métrica); las ejecuciones fallidas NO se descartan del porcentaje de éxito y se listan aparte.
Desviación estándar muestral (n−1). Percentil 95 por interpolación lineal entre rangos (método «linear»,
igual que numpy.percentile por defecto).

  /usr/bin/python3.12 scripts/analisis_fase12.py
"""
import csv
import json
import math
import shutil
import statistics as st
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "evidence" / "phase12"
G = D / "graficas"

METRICAS = [  # clave, nombre, unidad
    ("deteccion_ms", "Tiempo de detección (paquete → alerta registrada)", "ms"),
    ("procesamiento_ms", "Tiempo de procesamiento (decisión de la política)", "ms"),
    ("aplicacion_openflow_ms", "Aplicación OpenFlow (2 flujos DROP + barrera)", "ms"),
    ("evento_a_politica_ms", "Evento → política aplicada (marca de Suricata)", "ms"),
    ("respuesta_total_ms", "Tiempo total de respuesta (orden del marcador → cliente aislado)", "ms"),
    ("interrupcion_efectiva_ms", "Interrupción observada por el monitor", "ms"),
    ("duracion_efectiva_ms", "Duración efectiva de la cuarentena (política aplicada → fin)", "ms"),
    ("recuperacion_ms", "Tiempo de recuperación (fin de la política → portal accesible)", "ms"),
    ("sondeos_monitor", "Sondeos del monitor independiente por ejecución", "sondeos"),
    ("centinela_cpu_media_pct", "CPU media de Lab-Centinela durante la ejecución", "%"),
    ("centinela_cpu_max_pct", "CPU máxima de Lab-Centinela durante la ejecución", "%"),
    ("centinela_ram_media_pct", "RAM media usada en Lab-Centinela", "%"),
    ("centinela_ram_media_mib", "RAM media usada en Lab-Centinela", "MiB"),
    ("victima_cpu_media_pct", "CPU media de Lab-Victima durante la ejecución", "%"),
    ("cliente_cpu_media_pct", "CPU media de Lab-Cliente durante la ejecución", "%"),
]


def bonito(hi, partes=5):
    """Máximo de eje redondo (1, 2, 2,5 o 5 × 10^k por división)."""
    if hi <= 0:
        return 1.0
    paso = hi / partes
    e = 10 ** math.floor(math.log10(paso))
    for m in (1, 2, 2.5, 5, 10):
        if m * e >= paso:
            return m * e * partes
    return hi


def p95(v):
    s = sorted(v)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * 0.95
    f = math.floor(k)
    return s[f] + (s[min(f + 1, len(s) - 1)] - s[f]) * (k - f)


def resumen(vals):
    v = [float(x) for x in vals if x is not None]
    if not v:
        return None
    return {"n": len(v), "media": st.mean(v), "mediana": st.median(v), "min": min(v), "max": max(v),
            "desv_estandar": st.stdev(v) if len(v) > 1 else 0.0, "p95": p95(v)}


# ------------------------------------------------------------------ gráficas SVG (sin dependencias)
def svg_serie(nombre, titulo, unidad, series, ref=None, ymin0=True):
    """Valores por ejecución (eje X = número de ejecución). series: [(etiqueta, color, [valores])]."""
    W, H, L, R, T, B = 900, 460, 78, 190, 56, 56
    todos = [y for _, _, ys in series for y in ys if y is not None] + ([ref[1]] if ref else [])
    lo = 0 if ymin0 else min(todos)
    hi = bonito(max(todos) * 1.05) if todos else 1
    if not ymin0:
        paso = bonito((max(todos) - min(todos)) * 1.2) / 5
        lo, hi = math.floor(min(todos) / paso) * paso - paso, math.ceil(max(todos) / paso) * paso
        if hi - lo < 5 * paso:
            hi = lo + 5 * paso
    n = max(len(ys) for _, _, ys in series)
    X = lambda i: L + (W - L - R) * (i / max(1, n - 1))  # noqa: E731
    Y = lambda y: T + (H - T - B) * (1 - (y - lo) / (hi - lo))  # noqa: E731
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="DejaVu Sans, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
         f'<text x="{L}" y="30" font-size="17" font-weight="bold" fill="#242622">{titulo}</text>']
    for k in range(6):
        yv = lo + (hi - lo) * k / 5
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(yv):.1f}" y2="{Y(yv):.1f}" stroke="#E3E4DF"/>')
        o.append(f'<text x="{L - 8}" y="{Y(yv) + 4:.1f}" font-size="12" text-anchor="end" fill="#555">{yv:.0f}</text>')
    for i in range(n):
        o.append(f'<text x="{X(i):.1f}" y="{H - B + 18}" font-size="11" text-anchor="middle" fill="#555">{i + 1}</text>')
    o.append(f'<text x="{(L + W - R) / 2}" y="{H - 12}" font-size="13" text-anchor="middle" fill="#333">Ejecución</text>')
    o.append(f'<text transform="translate(18,{(T + H - B) / 2}) rotate(-90)" font-size="13" text-anchor="middle" fill="#333">{unidad}</text>')
    o.append(f'<line x1="{L}" x2="{L}" y1="{T}" y2="{H - B}" stroke="#888"/><line x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}" stroke="#888"/>')
    if ref:
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(ref[1]):.1f}" y2="{Y(ref[1]):.1f}" stroke="#8A8F87" stroke-dasharray="6 5"/>')
    ly = T + 8
    for etq, col, ys in series:
        pts = [(X(i), Y(y)) for i, y in enumerate(ys) if y is not None]
        o.append('<polyline fill="none" stroke="%s" stroke-width="2" points="%s"/>' % (col, " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)))
        o += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="3.6" fill="{col}"/>' for a, b in pts]
        o.append(f'<rect x="{W - R + 16}" y="{ly - 9}" width="14" height="4" fill="{col}"/><text x="{W - R + 36}" y="{ly - 3}" font-size="12" fill="#333">{etq}</text>')
        ly += 22
    if ref:
        o.append(f'<line x1="{W - R + 16}" x2="{W - R + 30}" y1="{ly - 7}" y2="{ly - 7}" stroke="#8A8F87" stroke-dasharray="4 3"/><text x="{W - R + 36}" y="{ly - 3}" font-size="12" fill="#333">{ref[0]}</text>')
    o.append("</svg>")
    G.mkdir(parents=True, exist_ok=True)
    (G / f"{nombre}.svg").write_text("\n".join(o))
    return G / f"{nombre}.svg"


def svg_caja(nombre, titulo, grupos):
    """Diagrama de caja horizontal (mín, Q1, mediana, Q3, máx + puntos). grupos: [(etiqueta, valores_ms)]."""
    W, L, R, T, fila = 900, 300, 40, 56, 52
    H = T + fila * len(grupos) + 60
    hi = bonito(max(max(v) for _, v in grupos) * 1.02)
    X = lambda x: L + (W - L - R) * x / hi  # noqa: E731
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="DejaVu Sans, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>', f'<text x="20" y="30" font-size="17" font-weight="bold" fill="#242622">{titulo}</text>']
    for k in range(6):
        xv = hi * k / 5
        o.append(f'<line x1="{X(xv):.1f}" x2="{X(xv):.1f}" y1="{T}" y2="{H - 50}" stroke="#E3E4DF"/>')
        o.append(f'<text x="{X(xv):.1f}" y="{H - 32}" font-size="12" text-anchor="middle" fill="#555">{xv:.0f}</text>')
    o.append(f'<text x="{(L + W - R) / 2}" y="{H - 10}" font-size="13" text-anchor="middle" fill="#333">milisegundos</text>')
    for j, (etq, v) in enumerate(grupos):
        s = sorted(v); y = T + fila * j + fila / 2
        q1, q3 = st.quantiles(s, n=4, method="inclusive")[0], st.quantiles(s, n=4, method="inclusive")[2]
        o.append(f'<text x="{L - 12}" y="{y + 4}" font-size="13" text-anchor="end" fill="#242622">{etq}</text>')
        o.append(f'<line x1="{X(s[0]):.1f}" x2="{X(s[-1]):.1f}" y1="{y}" y2="{y}" stroke="#62675F"/>')
        o.append(f'<rect x="{X(q1):.1f}" y="{y - 13}" width="{max(1, X(q3) - X(q1)):.1f}" height="26" fill="#F6D8C4" stroke="#C4581C"/>')
        o.append(f'<line x1="{X(st.median(s)):.1f}" x2="{X(st.median(s)):.1f}" y1="{y - 13}" y2="{y + 13}" stroke="#7A2E0E" stroke-width="2.5"/>')
        o += [f'<circle cx="{X(x):.1f}" cy="{y}" r="2.6" fill="#242622" opacity=".55"/>' for x in s]
    o.append("</svg>")
    G.mkdir(parents=True, exist_ok=True)
    (G / f"{nombre}.svg").write_text("\n".join(o))
    return G / f"{nombre}.svg"


def a_png(svgs):
    ff = shutil.which("firefox")
    if not ff:
        return []
    hechos = []
    for s in svgs:
        w, h = 900, 460
        txt = s.read_text()
        try:
            w = int(txt.split('width="')[1].split('"')[0]); h = int(txt.split('height="')[1].split('"')[0])
        except (IndexError, ValueError):
            pass
        prof = tempfile.mkdtemp(prefix="ffpng-")
        png = s.with_suffix(".png")
        subprocess.run([ff, "--headless", "--no-remote", "--profile", prof, "--window-size", f"{w},{h}",
                        "--screenshot", str(png), s.as_uri()], capture_output=True, timeout=90)
        shutil.rmtree(prof, ignore_errors=True)
        if png.exists():
            hechos.append(png)
    return hechos


def main():
    R = json.loads((D / "resultados.json").read_text())
    filas, navs = R["demostraciones"], R["navegacion"]
    exito = [f for f in filas if f.get("resultado") == "exito"]
    tabla = []
    for k, nombre, u in METRICAS:
        r = resumen([f.get(k) for f in exito])
        if r:
            tabla.append({"metrica": k, "descripcion": nombre, "unidad": u, **{a: round(b, 3) for a, b in r.items()}})
    rn = resumen([n["tiempo_total_ms"] for n in navs if n["resultado"] == "exito"])
    if rn:
        tabla.append({"metrica": "navegacion_total_ms", "descripcion": "Navegación ordinaria completa (8 peticiones)",
                      "unidad": "ms", **{a: round(b, 3) for a, b in rn.items()}})
    N = len(filas)
    pct = lambda c, n: round(100 * c / n, 1) if n else None  # noqa: E731
    tasas = {
        "demostraciones_total": N,
        "demostraciones_exito": len(exito),
        "porcentaje_exito_demostraciones": pct(len(exito), N),
        "porcentaje_admin_disponible": pct(sum(f.get("admin_disponible") is True for f in filas), N),
        "porcentaje_victima_200_desde_centinela": pct(sum(f.get("victima_http_desde_centinela") == 200 for f in filas), N),
        "porcentaje_recuperacion_completa_verificada": pct(sum(f.get("recuperacion_completa_verificada") is True for f in filas), N),
        "duracion_configurada_s": sorted({f.get("duracion_configurada_s") for f in filas if f.get("duracion_configurada_s")}),
        "ejecuciones_fallidas": [{"ejecucion": f["ejecucion"], "motivo": f.get("motivo")} for f in filas if f.get("resultado") != "exito"],
        "navegaciones_total": len(navs),
        "navegaciones_exito": sum(n["resultado"] == "exito" for n in navs),
        "porcentaje_exito_navegacion": pct(sum(n["resultado"] == "exito" for n in navs), len(navs)),
        "aislamientos_incorrectos": sum(n["cuarentenas_incorrectas"] for n in navs),
        "alertas_en_navegacion": sum(n["alertas_generadas"] for n in navs),
        "peticiones_navegacion": sum(n["peticiones"] for n in navs),
        "peticiones_no_200": sum(c != "200" for n in navs for c in n["codigos"].split()),
    }
    if exito:
        dur = [f["duracion_efectiva_ms"] for f in exito if f.get("duracion_efectiva_ms") is not None]
        cfg = exito[0]["duracion_configurada_s"] * 1000
        tasas["exceso_duracion_ms_medio"] = round(st.mean(d - cfg for d in dur), 1) if dur else None
    with open(D / "resumen_estadistico.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["metrica", "descripcion", "unidad", "n", "media", "mediana", "min", "max", "desv_estandar", "p95"])
        w.writeheader(); w.writerows(tabla)
        fh.write("\n")
        cw = csv.writer(fh)
        cw.writerow(["indicador", "valor"])
        for k, v in tasas.items():
            cw.writerow([k, json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v])
    (D / "resumen_estadistico.json").write_text(json.dumps({"experimento": R["experimento"], "metricas": tabla, "indicadores": tasas},
                                                           ensure_ascii=False, indent=1))
    # Gráficas
    val = lambda k: [f.get(k) if f.get("resultado") == "exito" else None for f in filas]  # noqa: E731
    svgs = [
        svg_serie("01_respuesta_por_ejecucion", "Detección y respuesta por ejecución", "milisegundos",
                  [("Detección", "#C4581C", val("deteccion_ms")), ("Respuesta total", "#242622", val("respuesta_total_ms")),
                   ("Procesamiento", "#27815B", val("procesamiento_ms")), ("OpenFlow", "#8A6D1F", val("aplicacion_openflow_ms"))]),
        svg_serie("02_recuperacion_por_ejecucion", "Recuperación tras el fin de la política", "milisegundos",
                  [("Recuperación", "#27815B", val("recuperacion_ms"))]),
        svg_serie("03_duracion_efectiva", "Duración efectiva de la cuarentena", "milisegundos",
                  [("Duración efectiva", "#C73E3E", val("duracion_efectiva_ms"))],
                  ref=("Configurada", (exito[0]["duracion_configurada_s"] * 1000) if exito else 15000), ymin0=False),
        svg_serie("04_cpu_centinela", "CPU de Lab-Centinela durante cada ejecución", "% CPU",
                  [("CPU media", "#242622", val("centinela_cpu_media_pct")), ("CPU máxima", "#C4581C", val("centinela_cpu_max_pct"))]),
    ]
    svgs.append(svg_serie("06_ram_centinela", "Memoria RAM usada en Lab-Centinela durante cada ejecución", "MiB",
                          [("RAM media", "#27815B", val("centinela_ram_media_mib"))], ymin0=False))
    cajas = [(n, [f[k] for f in exito if f.get(k) is not None]) for n, k in
             (("Detección", "deteccion_ms"), ("Procesamiento", "procesamiento_ms"), ("Aplicación OpenFlow", "aplicacion_openflow_ms"),
              ("Respuesta total", "respuesta_total_ms"), ("Recuperación", "recuperacion_ms"))]
    if all(v for _, v in cajas):
        svgs.append(svg_caja("05_distribucion_tiempos", "Distribución de los tiempos (n = %d ejecuciones con éxito)" % len(exito), cajas))
    pngs = a_png(svgs)
    print(json.dumps(tasas, ensure_ascii=False, indent=1))
    for t in tabla:
        print(f"{t['metrica']:28s} n={t['n']:2d} media={t['media']:10.2f} mediana={t['mediana']:10.2f} min={t['min']:10.2f} "
              f"max={t['max']:10.2f} sd={t['desv_estandar']:9.2f} p95={t['p95']:10.2f} {t['unidad']}")
    print(f"gráficas: {len(svgs)} SVG, {len(pngs)} PNG en {G}")


if __name__ == "__main__":
    main()
