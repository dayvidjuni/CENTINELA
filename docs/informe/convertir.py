#!/usr/bin/env python3
"""Abre el DOCX generado en LibreOffice (sin ventana), actualiza índices y campos, y guarda
el DOCX final y el PDF desde el MISMO documento (así ambos se corresponden).

  /usr/bin/python3.12 docs/informe/convertir.py entrada.docx salida.docx salida.pdf
"""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import uno
from com.sun.star.beans import PropertyValue


def prop(n, v):
    p = PropertyValue(); p.Name = n; p.Value = v
    return p


def main(entrada, salida_docx, salida_pdf):
    perfil = tempfile.mkdtemp(prefix="lo-informe-")
    tubo = f"informe{int(time.time())}"
    lo = subprocess.Popen(["soffice", "--headless", "--invisible", "--nologo", "--norestore",
                           f"-env:UserInstallation=file://{perfil}",
                           f"--accept=pipe,name={tubo};urp;StarOffice.ComponentContext"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        for _ in range(120):
            try:
                ctx = resolver.resolve(f"uno:pipe,name={tubo};urp;StarOffice.ComponentContext")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        else:
            raise SystemExit("LibreOffice no responde")
        desk = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        doc = desk.loadComponentFromURL(Path(entrada).resolve().as_uri(), "_blank", 0, (prop("Hidden", True),))
        # dos pasadas: la numeración de páginas del índice cambia al rellenarlo
        for _ in range(2):
            idx = doc.getDocumentIndexes()
            for i in range(idx.getCount()):
                idx.getByIndex(i).update()
            doc.getTextFields().refresh()
            doc.refresh()
        doc.storeToURL(Path(salida_docx).resolve().as_uri(), (prop("FilterName", "MS Word 2007 XML"),))
        doc.storeToURL(Path(salida_pdf).resolve().as_uri(), (
            prop("FilterName", "writer_pdf_Export"),
            prop("FilterData", uno.Any("[]com.sun.star.beans.PropertyValue", tuple([
                prop("UseTaggedPDF", True), prop("ExportBookmarks", True), prop("Quality", 92),
                prop("ReduceImageResolution", False)]))),
        ))
        n = doc.getCurrentController().getPropertyValue("PageCount")
        print(f"páginas: {n}")
        doc.close(True)
    finally:
        try:
            desk.terminate()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
        lo.terminate()


if __name__ == "__main__":
    main(*sys.argv[1:4])
