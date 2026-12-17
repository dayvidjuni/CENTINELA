"""Generador mínimo de documentos Word (OOXML) con la biblioteca estándar.

Pensado para el informe de CENTINELA: estilos APA 7 (Times New Roman 12, interlineado doble,
márgenes de 2,54 cm, sangría de 1,27 cm), títulos en negro, índice automático (campo TOC),
figuras y tablas numeradas, referencias con sangría francesa y numeración de páginas.
"""
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

EMU_CM = 360000
TEXTO_TWIPS = 9026          # ancho útil: 21 cm − 2 × 2,54 cm
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')


def x(t: str) -> str:
    return escape(t, {'"': "&quot;"})


# ---------------------------------------------------------------- texto con formato en línea
_TOK = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[\[[^\]]+\]\])")


def runs(texto: str, base: str = "", tam: float | None = None) -> str:
    """**negrita**, *cursiva*, `código`, [[url]] (hipervínculo)."""
    out = []
    for parte in _TOK.split(texto):
        if not parte:
            continue
        rpr = base
        t = parte
        if parte.startswith("**"):
            t, rpr = parte[2:-2], rpr + "<w:b/>"
        elif parte.startswith("*"):
            t, rpr = parte[1:-1], rpr + "<w:i/>"
        elif parte.startswith("`"):
            t, rpr = parte[1:-1], rpr + '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/><w:sz w:val="21"/>'
        elif parte.startswith("[["):
            out.append(("LINK", parte[2:-2]))
            continue
        if tam:
            rpr += f'<w:sz w:val="{int(tam * 2)}"/><w:szCs w:val="{int(tam * 2)}"/>'
        out.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{x(t)}</w:t></w:r>')
    return out


class Doc:
    def __init__(self):
        self.body: list[str] = []
        self.media: list[tuple[str, bytes]] = []
        self.rels: list[tuple[str, str, str, str]] = []   # id, tipo, destino, modo
        self.nfig = 0
        self.ntab = 0
        self.bookmark = 0

    # ------------------------------------------------------------ utilidades
    def _rel(self, tipo, destino, externo=False):
        rid = f"rId{100 + len(self.rels)}"
        self.rels.append((rid, tipo, destino, "External" if externo else ""))
        return rid

    def _runs(self, texto, base="", tam=None):
        out = []
        for r in runs(texto, base, tam):
            if isinstance(r, tuple):
                url = r[1]
                rid = self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", url, True)
                out.append(f'<w:hyperlink r:id="{rid}"><w:r><w:rPr><w:rStyle w:val="Hipervinculo"/></w:rPr>'
                           f'<w:t xml:space="preserve">{x(url)}</w:t></w:r></w:hyperlink>')
            else:
                out.append(r)
        return "".join(out)

    def p(self, texto="", estilo="Normal", jc=None, salto_antes=False, keep=False, extra_ppr="", base="", tam=None):
        ppr = f'<w:pStyle w:val="{estilo}"/>'
        if keep:
            ppr += "<w:keepNext/>"
        if salto_antes:
            ppr += "<w:pageBreakBefore/>"
        ppr += extra_ppr
        if jc:
            ppr += f'<w:jc w:val="{jc}"/>'
        self.body.append(f"<w:p><w:pPr>{ppr}</w:pPr>{self._runs(texto, base, tam)}</w:p>")

    def h(self, nivel, texto, salto=False):
        self.p(texto, f"Titulo{nivel}", salto_antes=salto)

    def salto(self):
        self.body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')

    def toc(self, instr='TOC \\o "1-3" \\h \\z \\u', vacio="Actualice el índice (F9)."):
        self.body.append(
            '<w:p><w:pPr><w:pStyle w:val="Normal"/><w:ind w:firstLine="0"/></w:pPr>'
            '<w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
            f'<w:r><w:instrText xml:space="preserve"> {instr} </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r><w:t>{x(vacio)}</w:t></w:r>'
            '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')

    def vinetas(self, items, num_id=1):
        for it in items:
            self.body.append(f'<w:p><w:pPr><w:pStyle w:val="Lista"/><w:numPr><w:ilvl w:val="0"/>'
                             f'<w:numId w:val="{num_id}"/></w:numPr></w:pPr>{self._runs(it)}</w:p>')

    def codigo(self, texto):
        lineas = texto.strip("\n").split("\n")
        for i, l in enumerate(lineas):
            extra = "" if i < len(lineas) - 1 else ""
            keep = "<w:keepNext/>" if i < len(lineas) - 1 else ""
            self.body.append(f'<w:p><w:pPr><w:pStyle w:val="Codigo"/>{keep}{extra}</w:pPr>'
                             f'<w:r><w:t xml:space="preserve">{x(l) or " "}</w:t></w:r></w:p>')

    def leyenda(self, estilo, numero, titulo):
        """Número en negrita y título en cursiva en la línea siguiente (un párrafo: índice de figuras/tablas)."""
        self.body.append(f'<w:p><w:pPr><w:pStyle w:val="{estilo}"/><w:keepNext/></w:pPr>'
                         f'<w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">{x(numero)}</w:t></w:r><w:r><w:br/></w:r>'
                         f'<w:r><w:rPr><w:i/></w:rPr><w:t xml:space="preserve">{x(titulo)}</w:t></w:r></w:p>')

    # ------------------------------------------------------------ figuras
    def imagen(self, ruta: Path, ancho_cm: float, jc="center", estilo="Imagen", keep=False):
        data = Path(ruta).read_bytes()
        w, h = Image.open(ruta).size
        alto_cm = ancho_cm * h / w                # nunca se deforma: relación de aspecto original
        nombre = f"img{len(self.media) + 1}{Path(ruta).suffix.lower()}"
        self.media.append((nombre, data))
        rid = self._rel("http://schemas.openxmlformats.org/officeDocument/2006/relationships/image", f"media/{nombre}")
        cx, cy = int(ancho_cm * EMU_CM), int(alto_cm * EMU_CM)
        n = len(self.media)
        self.body.append(
            f'<w:p><w:pPr><w:pStyle w:val="{estilo}"/>{"<w:keepNext/>" if keep else ""}<w:jc w:val="{jc}"/></w:pPr><w:r><w:drawing>'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:docPr id="{n}" name="Imagen {n}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="{nombre}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            '</wp:inline></w:drawing></w:r></w:p>')
        return alto_cm

    def figura(self, ruta, titulo, ancho_cm=15.9, nota=None, max_alto_cm=None):
        """APA 7: «Figura N» en negrita, título en cursiva debajo, imagen y nota."""
        self.nfig += 1
        if max_alto_cm:
            w, h = Image.open(ruta).size
            ancho_cm = min(ancho_cm, max_alto_cm * w / h)
        self.leyenda("FiguraLeyenda", f"Figura {self.nfig}", titulo)
        self.imagen(ruta, ancho_cm, keep=bool(nota))
        if nota:
            self.p(f"*Nota.* {nota}", "Nota")
        return self.nfig

    # ------------------------------------------------------------ tablas
    def tabla(self, titulo, cabecera, filas, anchos=None, nota=None, tam=10.5, alinear=None):
        self.ntab += 1
        self.leyenda("TablaLeyenda", f"Tabla {self.ntab}", titulo)
        n = len(cabecera)
        if not anchos:
            anchos = [1] * n
        tot = sum(anchos)
        tw = [int(TEXTO_TWIPS * a / tot) for a in anchos]
        alinear = alinear or ["left"] * n
        borde = '<w:top w:val="single" w:sz="8" w:color="000000"/><w:bottom w:val="single" w:sz="8" w:color="000000"/>'
        out = [f'<w:tbl><w:tblPr><w:tblW w:w="{TEXTO_TWIPS}" w:type="dxa"/><w:jc w:val="center"/>'
               f'<w:tblBorders>{borde}</w:tblBorders><w:tblLayout w:type="fixed"/>'
               '<w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar>'
               '</w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{t}"/>' for t in tw) + "</w:tblGrid>"]

        def fila(celdas, cab=False, ultima=False):
            trpr = "<w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if cab else "") + "</w:trPr>"
            r = [f"<w:tr>{trpr}"]
            for i, c in enumerate(celdas):
                bd = '<w:tcBorders><w:bottom w:val="single" w:sz="6" w:color="000000"/></w:tcBorders>' if cab else ""
                # la cabecera se mantiene con la primera fila; las tablas largas pueden dividirse (cabecera repetida)
                keep = "<w:keepNext/>" if (cab or len(filas) <= 6) and not ultima else ""
                parrafos = str(c).split("\n")
                cont = "".join(
                    f'<w:p><w:pPr><w:pStyle w:val="TablaTexto"/>{keep}<w:jc w:val="{alinear[i]}"/></w:pPr>'
                    f'{self._runs(("**" + t + "**") if cab and t else t, tam=tam)}</w:p>' for t in parrafos)
                r.append(f'<w:tc><w:tcPr><w:tcW w:w="{tw[i]}" w:type="dxa"/>{bd}</w:tcPr>{cont}</w:tc>')
            r.append("</w:tr>")
            return "".join(r)
        out.append(fila(cabecera, cab=True))
        for k, f in enumerate(filas):
            out.append(fila(f, ultima=(k == len(filas) - 1)))
        out.append("</w:tbl>")
        self.body.append("".join(out))
        if nota:
            self.p(f"*Nota.* {nota}", "Nota")
        else:
            self.p("", "Nota")

    # ------------------------------------------------------------ guardado
    def guardar(self, ruta: Path, estilos: str, cabecera_xml: str, titulo: str, autor: str):
        sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rIdHdr"/>'
                '<w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
                '<w:titlePg/></w:sectPr>')
        doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {NS}><w:body>{"".join(self.body)}{sect}</w:body></w:document>'
        rels = ['<Relationship Id="rIdSt" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>',
                '<Relationship Id="rIdSe" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>',
                '<Relationship Id="rIdNu" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>',
                '<Relationship Id="rIdHdr" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>']
        for rid, tipo, dest, modo in self.rels:
            m = f' TargetMode="{modo}"' if modo else ""
            rels.append(f'<Relationship Id="{rid}" Type="{tipo}" Target="{x(dest)}"{m}/>')
        ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/>'
              '<Default Extension="png" ContentType="image/png"/><Default Extension="jpg" ContentType="image/jpeg"/>'
              '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
              '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
              '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
              '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
              '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
              '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
              '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
              '</Types>')
        settings = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings {NS}>'
                    '<w:defaultTabStop w:val="720"/><w:characterSpacingControl w:val="doNotCompress"/>'
                    '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
                    '</w:settings>')
        numbering = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering {NS}>'
                     '<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/>'
                     '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
                     '<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/></w:rPr></w:lvl></w:abstractNum>'
                     '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="singleLevel"/>'
                     '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/><w:lvlJc w:val="left"/>'
                     '<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>'
                     '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num><w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>'
                     '</w:numbering>')
        core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties '
                'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                f'<dc:title>{x(titulo)}</dc:title><dc:creator>{x(autor)}</dc:creator><dc:language>es-PE</dc:language>'
                '</cp:coreProperties>')
        app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties '
               'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>CENTINELA docx_lib</Application></Properties>')
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", ct)
            z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                       '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                       '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
                       '</Relationships>')
            z.writestr("word/document.xml", doc)
            z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
            z.writestr("word/styles.xml", estilos)
            z.writestr("word/settings.xml", settings)
            z.writestr("word/numbering.xml", numbering)
            z.writestr("word/header1.xml", cabecera_xml)
            z.writestr("docProps/core.xml", core)
            z.writestr("docProps/app.xml", app)
            for nombre, data in self.media:
                z.writestr(f"word/media/{nombre}", data)


# ---------------------------------------------------------------- estilos APA 7
def _estilo(sid, nombre, ppr="", rpr="", tipo="paragraph", basado="Normal", sig=None, extra=""):
    b = f'<w:basedOn w:val="{basado}"/>' if basado else ""
    s = f'<w:next w:val="{sig}"/>' if sig else ""
    return (f'<w:style w:type="{tipo}" w:styleId="{sid}"><w:name w:val="{nombre}"/>{b}{s}{extra}<w:qFormat/>'
            f'<w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>')


def estilos_apa() -> str:
    tnr = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/>'
    neg = '<w:color w:val="000000"/>'
    dobles = '<w:spacing w:before="0" w:after="0" w:line="480" w:lineRule="auto"/>'
    simple = '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>'
    sin_sangria = '<w:ind w:firstLine="0" w:left="0"/>'
    st = [
        '<w:docDefaults><w:rPrDefault><w:rPr>' + tnr + '<w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="es-PE"/>' + neg +
        '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>' + dobles + '</w:pPr></w:pPrDefault></w:docDefaults>',
        _estilo("Normal", "Normal", dobles + '<w:ind w:firstLine="720"/><w:jc w:val="left"/><w:widowControl/>', tnr + neg, basado=None),
        _estilo("Titulo1", "heading 1", '<w:keepNext/><w:keepLines/>' + dobles + sin_sangria + '<w:jc w:val="center"/><w:outlineLvl w:val="0"/>',
                "<w:b/>" + neg, sig="Normal"),
        _estilo("Titulo2", "heading 2", '<w:keepNext/><w:keepLines/>' + dobles + sin_sangria + '<w:jc w:val="left"/><w:outlineLvl w:val="1"/>',
                "<w:b/>" + neg, sig="Normal"),
        _estilo("Titulo3", "heading 3", '<w:keepNext/><w:keepLines/>' + dobles + sin_sangria + '<w:jc w:val="left"/><w:outlineLvl w:val="2"/>',
                "<w:b/><w:i/>" + neg, sig="Normal"),
        _estilo("SinSangria", "Texto sin sangria", sin_sangria),
        _estilo("Portada", "Portada", simple + sin_sangria + '<w:jc w:val="center"/>', "<w:b/>"),
        _estilo("FiguraLeyenda", "Figura leyenda", '<w:keepNext/>' + sin_sangria + '<w:spacing w:before="240" w:after="120" w:line="480" w:lineRule="auto"/><w:jc w:val="left"/>'),
        _estilo("TablaLeyenda", "Tabla leyenda", '<w:keepNext/>' + sin_sangria + '<w:spacing w:before="240" w:after="120" w:line="480" w:lineRule="auto"/><w:jc w:val="left"/>'),
        _estilo("TituloIndice", "Titulo sin indice", '<w:keepNext/>' + dobles + sin_sangria + '<w:jc w:val="center"/>', "<w:b/>"),
        _estilo("FiguraNumero", "Figura numero", '<w:keepNext/>' + sin_sangria + '<w:spacing w:before="240" w:after="0" w:line="480" w:lineRule="auto"/><w:jc w:val="left"/>', "<w:b/>"),
        _estilo("FiguraTitulo", "Figura titulo", '<w:keepNext/>' + sin_sangria + '<w:spacing w:before="0" w:after="120" w:line="276" w:lineRule="auto"/><w:jc w:val="left"/>', "<w:i/>"),
        _estilo("TablaNumero", "Tabla numero", '<w:keepNext/>' + sin_sangria + '<w:spacing w:before="240" w:after="0" w:line="480" w:lineRule="auto"/><w:jc w:val="left"/>', "<w:b/>"),
        _estilo("TablaTitulo", "Tabla titulo", '<w:keepNext/>' + sin_sangria + '<w:spacing w:before="0" w:after="120" w:line="276" w:lineRule="auto"/><w:jc w:val="left"/>', "<w:i/>"),
        _estilo("Imagen", "Imagen", sin_sangria + '<w:spacing w:before="0" w:after="60" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/>'),
        _estilo("Nota", "Nota de figura", sin_sangria + '<w:spacing w:before="60" w:after="240" w:line="276" w:lineRule="auto"/><w:jc w:val="left"/>',
                '<w:sz w:val="22"/><w:szCs w:val="22"/>'),
        _estilo("TablaTexto", "Texto de tabla", sin_sangria + '<w:spacing w:before="30" w:after="30" w:line="240" w:lineRule="auto"/>',
                '<w:sz w:val="21"/><w:szCs w:val="21"/>'),
        _estilo("Codigo", "Codigo", sin_sangria + '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/><w:ind w:left="284" w:firstLine="0"/><w:jc w:val="left"/>',
                '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New"/><w:sz w:val="19"/><w:szCs w:val="19"/>'),
        _estilo("Referencia", "Referencia", dobles + '<w:ind w:left="720" w:hanging="720"/><w:jc w:val="left"/>'),
        _estilo("Lista", "Lista APA", dobles + '<w:ind w:left="720" w:hanging="360"/><w:jc w:val="left"/>'),
        _estilo("Resumen", "Resumen", dobles + sin_sangria + '<w:jc w:val="left"/>'),
        _estilo("TOC1", "toc 1", '<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9016"/></w:tabs><w:spacing w:before="40" w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="0" w:firstLine="0"/><w:jc w:val="left"/>', ""),
        _estilo("TOC2", "toc 2", '<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9016"/></w:tabs><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="360" w:firstLine="0"/><w:jc w:val="left"/>', ""),
        _estilo("TOC3", "toc 3", '<w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9016"/></w:tabs><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="720" w:firstLine="0"/><w:jc w:val="left"/>', ""),
        '<w:style w:type="character" w:styleId="Hipervinculo"><w:name w:val="Hyperlink"/><w:rPr><w:color w:val="1F3F7A"/><w:u w:val="single"/></w:rPr></w:style>',
        '<w:style w:type="paragraph" w:styleId="Encabezado"><w:name w:val="header"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:line="240" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="right"/></w:pPr></w:style>',
    ]
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {NS}>' + "".join(st) + "</w:styles>"


def cabecera_numero() -> str:
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {NS}><w:p><w:pPr><w:pStyle w:val="Encabezado"/><w:jc w:val="right"/></w:pPr>'
            '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:hdr>')
