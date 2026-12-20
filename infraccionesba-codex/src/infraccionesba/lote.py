"""Ensayo local. Solo se instancia PortalSimulado."""
import csv
import hashlib
import json
import re
from dataclasses import asdict
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from .domain import Acta, Estado
from .excel import CAMPOS, leer_casos
from .simulador import PortalSimulado
from .store import Store
from .worker import procesar


def generar(base: Path):
    base.mkdir(parents=True, exist_ok=False)
    docs = base / "documentos"
    docs.mkdir()
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Casos"
    hoja.append(CAMPOS)
    hoja.freeze_panes = "B2"
    for col in "ABCDEFGHI":
        hoja.column_dimensions[col].width = 24
    with (base / "portal.csv").open("w", newline="", encoding="utf8") as archivo:
        portal = csv.writer(archivo)
        portal.writerow(("acta", "patente", "elegible", "respuesta"))
        for i in range(1, 71):
            codigo = f"DEMO-{i:03}"
            patente = f"AA{i:03}AA"
            nombre = codigo + ".txt"
            (docs / nombre).write_text("Documento ficticio " + codigo, encoding="utf8")
            actas = [codigo + "-A", codigo + "-B"]
            hoja.append((codigo, patente, "00000000", "00000000000", "F",
                         ";".join(actas), "FICTICIO", nombre, "NO" if i == 2 else "SI"))
            for acta in actas:
                respuesta = "TIMEOUT" if i == 4 else "OK"
                if i == 5 and acta == actas[1]:
                    respuesta = "PENDIENTE"
                portal.writerow((acta, patente, "NO" if i == 3 else "SI", respuesta))
    libro.save(base / "casos.xlsx")
    libro.close()


def documentos(base, caso):
    carpeta = base / "documentos"
    if carpeta.is_symlink() or carpeta.resolve() != base.resolve() / "documentos":
        raise ValueError("CARPETA_INVALIDA")
    for nombre in caso.adjuntos:
        if not re.fullmatch(r"[\w-][\w .-]*", nombre) or nombre.endswith("."):
            raise ValueError("REFERENCIA_INVALIDA")
        ruta = carpeta / nombre
        if (ruta.is_symlink() or ruta.resolve().parent != carpeta.resolve()
                or ruta.is_reserved() or not ruta.is_file() or not ruta.stat().st_size):
            raise ValueError("ADJUNTO_INVALIDO")
        yield ruta


def huella(base, caso):
    if caso.errores():
        raise ValueError(caso.errores()[0])
    hashes = []
    for ruta in documentos(base, caso):
        with ruta.open("rb") as archivo:
            hashes.append(hashlib.file_digest(archivo, "sha256").hexdigest())
    datos = json.dumps([asdict(caso), hashes], sort_keys=True).encode()
    return hashlib.sha256(datos).hexdigest()


def aprobar(base):
    casos = leer_casos(base / "casos.xlsx")
    firmas = {c.id_caso: huella(base, c) for c in casos if c.autorizado}
    if not firmas:
        raise ValueError("SIN_CASOS_AUTORIZADOS")
    with (base / "aprobacion.json").open("x", encoding="utf8") as archivo:
        json.dump(firmas, archivo)
    print(f"Simulación local. Casos aprobados: {len(firmas)}")


def catalogo(base):
    actas, respuestas = [], {}
    with (base / "portal.csv").open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            if fila["elegible"] not in ("SI", "NO") or fila["respuesta"] not in (
                    "OK", "PENDIENTE", "TIMEOUT"):
                raise ValueError("PORTAL_SIMULADO_INVALIDO")
            actas.append(Acta(fila["acta"], fila["patente"], fila["elegible"] == "SI"))
            respuestas[fila["acta"]] = fila["respuesta"]
    return actas, respuestas


def procesar_fila(base, caso, firmas, actas, respuestas, store):
    try:
        if firmas.get(caso.id_caso) != huella(base, caso):
            return "APROBACION_NO_COINCIDE", 0
    except ValueError as exc:
        return str(exc), 0
    except OSError:
        return "ADJUNTO_INACCESIBLE", 0
    portal = PortalSimulado(
        actas, fallo_envio=any(respuestas.get(a) == "TIMEOUT" for a in caso.actas),
        verificadas={a for a in caso.actas if respuestas.get(a) == "OK"})
    resultado = procesar(caso, portal, store, habilitar_envio=True)
    return resultado.codigo, portal.envios


def respaldo(base, caso, acta, fecha):
    nombre = hashlib.sha256(acta.encode()).hexdigest() + ".html"
    ruta = base / "evidencia" / nombre
    try:
        ruta.parent.mkdir(exist_ok=True)
        contenido = ('<!doctype html><meta charset="utf-8"><h1>Simulación sin valor oficial</h1>'
                     f'<p>Caso {escape(caso)} · Acta {escape(acta)}</p>'
                     f'<p>PRESENTADO en simulador · {escape(fecha)} UTC</p>')
        with TemporaryDirectory(dir=ruta.parent) as tmp:
            temporal = Path(tmp) / nombre
            temporal.write_text(contenido, encoding="utf8")
            temporal.replace(ruta)
        return str(ruta.relative_to(base))
    except OSError:
        return "ERROR_ARCHIVO"


def simular(base):
    casos = leer_casos(base / "casos.xlsx")
    firmas = json.loads((base / "aprobacion.json").read_text(encoding="utf8"))
    actas, respuestas = catalogo(base)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Simulacion"
    hoja.append(("caso", "acta", "estado_registrado", "fecha_utc", "control_actual", "respaldo_simulado"))
    hoja.freeze_panes = "C2"
    for col, ancho in zip("ABCDEF", (18, 21, 24, 25, 38, 90)):
        hoja.column_dimensions[col].width = ancho
    envios = 0
    store = Store(base / "simulacion.sqlite")
    try:
        for caso in casos:
            codigo, cantidad = procesar_fila(base, caso, firmas, actas, respuestas, store)
            envios += cantidad
            for acta in caso.actas or ("",):
                registro = store.db.execute(
                    "SELECT estado, actualizado FROM actas WHERE acta=? AND caso=?",
                    (acta, caso.id_caso)).fetchone()
                estado, fecha = registro or (Estado.BLOQUEADO.value, "")
                enlace = ""
                if estado == Estado.PRESENTADO:
                    enlace = respaldo(base, caso.id_caso, acta, fecha)
                fila = []
                for valor in (caso.id_caso, acta, estado, fecha, codigo, enlace):
                    celda = WriteOnlyCell(hoja, value=valor)
                    celda.data_type = "s"
                    fila.append(celda)
                hoja.append(fila)
        hoja.auto_filter.ref = hoja.dimensions
        with TemporaryDirectory(dir=base) as tmp:
            salida = Path(tmp) / "resultados.xlsx"
            libro.save(salida)
            salida.replace(base / salida.name)
    finally:
        store.cerrar()
        libro.close()
    print(f"SIMULACION | {len(casos)} casos | {envios} envios virtuales | resultados.xlsx")
    return envios
