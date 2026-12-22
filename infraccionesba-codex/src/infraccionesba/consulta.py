"""Consulta de solo lectura. No determina elegibilidad para descargos."""
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime
from html import escape
from pathlib import Path
import re
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4


@dataclass(frozen=True, repr=False)
class Multa:
    acta: str
    dominio: str
    generacion: str
    vencimiento: str
    importe: Decimal
    cupon: str
    causa: str


def campo(texto, nombre, patron):
    valores = re.findall(rf'\b{nombre}\s*:\s*({patron})', texto, re.I)
    if len(valores) != 1:
        raise ValueError("CAMPO_INESPERADO")
    return valores[0]


def extraer(texto):
    texto = " ".join(texto.split())
    cuenta = re.search(r'\bMis Infracciones\s*\(\s*(\d+)\s*\)', texto, re.I)
    bloques = re.split(r'\bActa\s*:\s*', texto, flags=re.I)[1:]
    if not cuenta or not bloques or len(bloques) != int(cuenta[1]):
        raise ValueError("LISTADO_INCOMPLETO")
    multas = []
    fecha = r'\d{2}/\d{2}/\d{4}\b'
    for bloque in bloques:
        acta = re.match(r'(\d+(?:-\d+)+)\b', bloque)
        if not acta:
            raise ValueError("ACTA_INVALIDA")
        importe = campo(bloque, "Importe", r'\$\s*\d+(?:[.,]\d{2})?(?![\d.,])')
        multas.append(Multa(
            acta[1], campo(bloque, "Dominio", r'[A-Z0-9]{6,7}\b'),
            campo(bloque, "Generación", fecha), campo(bloque, "Vencimiento", fecha),
            Decimal(importe[1:].strip().replace(",", ".")),
            campo(bloque, "Estado Cupón", r'(?:Vencid[ao]|En fecha)\b'),
            campo(bloque, "Estado Causa", r'CON DEUDA\b')))
    if len({m.acta for m in multas}) != len(multas):
        raise ValueError("ACTAS_DUPLICADAS")
    for m in multas:
        inicio = datetime.strptime(m.generacion, "%d/%m/%Y")
        fin = datetime.strptime(m.vencimiento, "%d/%m/%Y")
        if fin < inicio or m.importe <= 0:
            raise ValueError("DATOS_INCONSISTENTES")
    return multas


def validar_seleccion(caso, multas):
    if not caso.actas:
        return "Sin actas indicadas en Excel. Solo consulta."
    por_id = {m.acta: m for m in multas}
    if not caso.patente or any(
            a not in por_id or por_id[a].dominio.upper() != caso.patente.upper()
            for a in caso.actas):
        return "Revisar. Hay actas ausentes o el dominio no coincide con el Excel."
    del_dominio = [m for m in multas if m.dominio.upper() == caso.patente.upper()]
    if (caso.causas_esperadas_portal
            and len(del_dominio) != int(caso.causas_esperadas_portal)):
        return "Revisar. La cantidad de causas visibles para el dominio no coincide con el Excel."
    if caso.deuda_objetivo:
        total_objetivo = sum((por_id[a].importe for a in caso.actas), Decimal("0"))
        if total_objetivo != Decimal(caso.deuda_objetivo):
            return "Revisar. La suma de las actas elegidas no coincide con la deuda objetivo."
    return f"Coinciden los identificadores y el dominio de {len(caso.actas)} actas del Excel."


def consultar(pagina):
    limite = monotonic() + 15
    while monotonic() < limite:
        url = urlsplit(pagina.url)
        if (url.scheme, url.netloc, url.path.rstrip("/")) == (
                "https", "infraccionesba.gba.gob.ar", ""):
            try:
                cuerpo = pagina.locator("body").inner_text(timeout=1000)
            except Exception:
                cuerpo = ""
            if re.search(r"Constituci[oó]n Obligatoria de Domicilio Vial Electr[oó]nico",
                         cuerpo, re.I):
                raise ValueError("PORTAL_REQUIERE_DOMICILIO_VIAL")
        if (url.scheme, url.netloc, url.path.rstrip("/")) != (
                "https", "infraccionesba.gba.gob.ar", "/mi-web"):
            pagina.wait_for_timeout(500)
            continue
        try:
            return extraer(pagina.locator("body").inner_text(timeout=3000))
        except ValueError:
            pagina.wait_for_timeout(500)
    raise ValueError("LISTADO_NO_VERIFICADO")


def pesos(valor):
    return "$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def informe(multas, caso, carpeta=Path("var/consultas")):
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"consulta-{uuid4().hex[:10]}.html"
    filas = []
    for m in multas:
        datos = (m.acta, m.dominio, m.generacion, m.vencimiento,
                 m.cupon, m.causa, pesos(m.importe))
        filas.append("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in datos) + "</tr>")
    total = sum(m.importe for m in multas)
    with ruta.open("x", encoding="utf8") as archivo:
        archivo.write(f"""<!doctype html><html lang="es"><meta charset="utf-8">
<title>Consulta de infracciones</title>
<style>body{{margin:6%;font:16px 'Segoe UI',sans-serif;color:#183551}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:14px;text-align:left;white-space:nowrap}}
th{{background:#145565;color:white}}td{{border-bottom:1px solid #cedae2}}
strong{{font-size:24px}}div{{overflow:auto}}p{{margin:28px 0}}</style>
<h1>Infracciones consultadas</h1><p>InfraccionesBA · Mi Web</p>
<div><table><thead><tr><th>Acta</th><th>Dominio</th><th>Generación</th>
<th>Vencimiento</th><th>Cupón</th><th>Causa</th><th>Importe</th></tr></thead>
<tbody>{''.join(filas)}</tbody></table></div>
<p><strong>Total de {len(multas)} actas &nbsp; {pesos(total)}</strong></p>
<p>{validar_seleccion(caso, multas)}</p>
<p>Consulta de solo lectura. No se verificó la posibilidad de presentar descargos.</p></html>""")
    return ruta
