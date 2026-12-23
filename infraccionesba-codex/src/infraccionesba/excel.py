from pathlib import Path
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import parse_qs, urlparse
from openpyxl import load_workbook
from .domain import (Caso, ROLES_ADJUNTOS_CARAS,
                     ROLES_ADJUNTOS_DOCUMENTOS,
                     ROLES_ADJUNTOS_IDENTIDAD_COMBINADA,
                     roles_para_cantidad_adjuntos)

CAMPOS = ("id_caso", "patente", "dni", "numero_tramite", "sexo", "actas",
          "motivo", "adjuntos", "autorizado")
CAMPOS_PRODUCCION = CAMPOS + (
    "causas_esperadas_portal", "deuda_objetivo", "cantidad_causas_objetivo",
    "adjunto_descargo", "adjunto_dni", "adjunto_cedula", "adjuntos_identidad",
)
CASOS_SENCILLO = (
    "id_caso", "patente", "dni", "numero_tramite", "sexo", "actas",
    "causas_esperadas_portal", "deuda_objetivo", "autorizado",
)
ADJUNTOS_SENCILLO = ("id_caso", "rol", "drive_file_id")
ROLES_SENCILLOS = {
    "DESCARGO": "descargo",
    "DNI": "dni",
    "CEDULA": "cedula",
    "DNI_FRENTE": "dni_frente",
    "DNI_DORSO": "dni_dorso",
    "CEDULA_FRENTE": "cedula_frente",
    "CEDULA_DORSO": "cedula_dorso",
    "DNI_CEDULA_FRENTE": "dni_cedula_frente",
    "DNI_CEDULA_DORSO": "dni_cedula_dorso",
}


def _encabezado(hoja, requeridas):
    for numero, fila in enumerate(hoja.iter_rows(), 1):
        valores = tuple(c.value for c in fila)
        nombres = tuple(v.strip() if isinstance(v, str) else v for v in valores)
        if set(requeridas).issubset(nombres):
            presentes = [nombre for nombre in nombres if nombre not in (None, "")]
            if len(set(presentes)) != len(presentes):
                raise ValueError("COLUMNAS_DUPLICADAS")
            return nombres, numero
        if numero >= 20:
            break
    raise ValueError("COLUMNAS_FALTANTES")


def _lista(valor, campo, fila):
    if not valor:
        return ()
    items = tuple(x.strip() for x in valor.split(";"))
    if not all(items) or len(set(items)) != len(items):
        raise ValueError(f"LISTA_INVALIDA fila {fila} campo {campo}")
    return items


def _referencia_drive(valor, fila):
    valor = (valor or "").strip()
    identificador = valor
    if "://" in valor:
        url = urlparse(valor)
        if url.scheme != "https" or url.netloc not in ("drive.google.com", "docs.google.com"):
            raise ValueError(f"REFERENCIA_DRIVE_INVALIDA fila {fila}")
        coincidencia = re.search(r"/(?:file|document|spreadsheets|presentation)/d/([A-Za-z0-9_-]+)", url.path)
        identificador = (coincidencia.group(1) if coincidencia else
                         parse_qs(url.query).get("id", [""])[0])
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", identificador):
        raise ValueError(f"REFERENCIA_DRIVE_INVALIDA fila {fila}")
    return identificador


def _leer_sencillo(book) -> list[Caso]:
    if "Adjuntos" not in book.sheetnames:
        raise ValueError("HOJA_ADJUNTOS_FALTANTE")
    hoja_casos = book["Casos"]
    headers, inicio = _encabezado(hoja_casos, CASOS_SENCILLO)
    casos = []
    for numero, fila in enumerate(hoja_casos.iter_rows(), 1):
        if numero <= inicio or all(c.value is None for c in fila):
            continue
        celdas = dict(zip(headers, fila))
        valores = {}
        for campo in CASOS_SENCILLO:
            celda = celdas[campo]
            valor = celda.value
            if valor is not None and celda.data_type not in ("s", "inlineStr"):
                raise ValueError(f"CELDAS_DEBEN_SER_TEXTO fila {numero} campo {campo}")
            valores[campo] = (valor or "").strip()
        lista_actas = _lista(valores["actas"], "actas", numero)
        if not valores["id_caso"]:
            raise ValueError(f"ID_CASO_FALTANTE fila {numero}")
        esperadas = valores["causas_esperadas_portal"]
        if esperadas and (not esperadas.isdigit() or int(esperadas) < len(lista_actas)):
            raise ValueError(f"CAUSAS_PORTAL_INVALIDAS fila {numero}")
        deuda = valores["deuda_objetivo"]
        if deuda:
            try:
                valida_deuda = (bool(re.fullmatch(r"\d+(?:\.\d{2})?", deuda))
                                and Decimal(deuda) > 0)
            except InvalidOperation:
                valida_deuda = False
            if not valida_deuda:
                raise ValueError(f"DEUDA_OBJETIVO_INVALIDA fila {numero}")
        if valores["autorizado"].upper() not in ("SI", "NO"):
            raise ValueError(f"AUTORIZACION_INVALIDA fila {numero}")
        caso = Caso(
            valores["id_caso"], valores["patente"].upper(), valores["dni"],
            valores["numero_tramite"], valores["sexo"], lista_actas,
            "DESCARGO_GENERICO", (), valores["autorizado"].upper() == "SI",
            esperadas, deuda,
            str(len(lista_actas)), (),
        )
        casos.append(caso)

    hoja_adjuntos = book["Adjuntos"]
    headers, inicio = _encabezado(hoja_adjuntos, ADJUNTOS_SENCILLO)
    por_caso = {caso.id_caso: {} for caso in casos}
    for numero, fila in enumerate(hoja_adjuntos.iter_rows(), 1):
        if numero <= inicio or all(c.value is None for c in fila):
            continue
        celdas = dict(zip(headers, fila))
        valores = {}
        for campo in ADJUNTOS_SENCILLO:
            celda = celdas[campo]
            valor = celda.value
            if valor is not None and celda.data_type not in ("s", "inlineStr"):
                raise ValueError(f"CELDAS_DEBEN_SER_TEXTO fila {numero} campo {campo}")
            valores[campo] = (valor or "").strip()
        caso_id = valores["id_caso"]
        rol = valores["rol"].upper()
        if caso_id not in por_caso:
            raise ValueError(f"CASO_ADJUNTO_NO_ENCONTRADO fila {numero}")
        if rol not in ROLES_SENCILLOS:
            raise ValueError(f"ROL_ADJUNTO_INVALIDO fila {numero}")
        if not valores["drive_file_id"]:
            raise ValueError(f"REFERENCIA_DRIVE_INVALIDA fila {numero}")
        referencia = _referencia_drive(valores["drive_file_id"], numero)
        rol_interno = ROLES_SENCILLOS[rol]
        if rol_interno in por_caso[caso_id]:
            raise ValueError(f"ROL_ADJUNTO_DUPLICADO fila {numero}")
        por_caso[caso_id][rol_interno] = referencia

    ordenes = (
        ("descargo", "dni", "cedula"),
        ("descargo", "dni_cedula_frente", "dni_cedula_dorso"),
        ("descargo", "dni_frente", "dni_dorso", "cedula_frente", "cedula_dorso"),
    )
    resultado = []
    for caso in casos:
        mapa = por_caso[caso.id_caso]
        roles = tuple(mapa)
        formato = next((orden for orden in ordenes if set(roles) == set(orden)), ())
        if roles and not formato:
            raise ValueError(f"ADJUNTOS_INCOMPLETOS caso {caso.id_caso}")
        adjuntos = tuple(mapa[rol] for rol in formato)
        resultado.append(Caso(
            caso.id_caso, caso.patente, caso.dni, caso.numero_tramite, caso.sexo,
            caso.actas, caso.motivo, adjuntos, caso.autorizado,
            caso.causas_esperadas_portal, caso.deuda_objetivo,
            caso.cantidad_causas_objetivo, formato,
        ))
    if len({caso.id_caso for caso in resultado}) != len(resultado):
        raise ValueError("CASOS_DUPLICADOS")
    actas = [acta for caso in resultado for acta in caso.actas]
    if len(set(actas)) != len(actas):
        raise ValueError("ACTAS_DUPLICADAS")
    return resultado


def leer_casos(path: Path) -> list[Caso]:
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        if "Casos" not in book.sheetnames:
            raise ValueError("HOJA_CASOS_FALTANTE")
        if "Adjuntos" in book.sheetnames:
            casos = _leer_sencillo(book)
            if not casos:
                raise ValueError("LOTE_VACIO")
            if len({c.id_caso for c in casos}) != len(casos):
                raise ValueError("CASOS_DUPLICADOS")
            actas = [a for c in casos for a in c.actas]
            if len(set(actas)) != len(actas):
                raise ValueError("ACTAS_DUPLICADAS")
            return casos
        todas = book["Casos"].iter_rows()
        encabezado = None
        inicio = 0
        for numero, fila in enumerate(todas, 1):
            valores = tuple(c.value for c in fila)
            nombres = [v.strip() if isinstance(v, str) else v for v in valores]
            if set(CAMPOS).issubset(nombres):
                encabezado, inicio = valores, numero
                break
            if numero >= 20:
                break
        if encabezado is None:
            raise ValueError("COLUMNAS_FALTANTES")
        presentes = [nombre for nombre in encabezado if nombre not in (None, "")]
        if len(set(presentes)) != len(presentes):
            raise ValueError("COLUMNAS_DUPLICADAS")
        casos = []
        for numero, fila in enumerate(todas, inicio + 1):
            if all(c.value is None for c in fila):
                continue
            raw = {}
            cells = dict(zip(encabezado, fila))
            campos_entrada = tuple(k for k in CAMPOS_PRODUCCION if k in encabezado)
            for k in campos_entrada:
                cell = cells[k]
                raw[k] = cell.value
                if cell.value is not None and cell.data_type not in ("s", "inlineStr"):
                    raise ValueError(f"CELDAS_DEBEN_SER_TEXTO fila {numero} campo {k}")
            valores = {k: (raw.get(k) or "").strip() for k in CAMPOS_PRODUCCION}
            if valores["autorizado"].upper() not in ("SI", "NO"):
                raise ValueError(f"AUTORIZACION_INVALIDA fila {numero}")
            def lista(k: str) -> tuple[str, ...]:
                if not valores[k]:
                    return ()
                items = tuple(x.strip() for x in valores[k].split(";"))
                if not all(items) or len(set(items)) != len(items):
                    raise ValueError(f"LISTA_INVALIDA fila {numero} campo {k}")
                return items
            adjuntos_separados = tuple(valores[k] for k in (
                "adjunto_descargo", "adjunto_dni", "adjunto_cedula"))
            identidad = lista("adjuntos_identidad")
            if identidad:
                if (not adjuntos_separados[0] or adjuntos_separados[1:]
                        != ("", "") or valores["adjuntos"] or len(identidad) not in (2, 4)):
                    raise ValueError(f"ADJUNTOS_INCOMPLETOS fila {numero}")
                adjuntos = (adjuntos_separados[0], *identidad)
                roles_adjuntos = (ROLES_ADJUNTOS_IDENTIDAD_COMBINADA
                                  if len(identidad) == 2 else ROLES_ADJUNTOS_CARAS)
            elif any(adjuntos_separados):
                if not all(adjuntos_separados) or valores["adjuntos"]:
                    raise ValueError(f"ADJUNTOS_INCOMPLETOS fila {numero}")
                adjuntos = adjuntos_separados
                roles_adjuntos = ROLES_ADJUNTOS_DOCUMENTOS
            else:
                adjuntos = lista("adjuntos")
                roles_adjuntos = roles_para_cantidad_adjuntos(len(adjuntos))
            objetivo = valores["cantidad_causas_objetivo"]
            if objetivo and (not objetivo.isdigit() or int(objetivo) != len(lista("actas"))):
                raise ValueError(f"CANTIDAD_CAUSAS_NO_COINCIDE fila {numero}")
            esperadas = valores["causas_esperadas_portal"]
            if esperadas and (not esperadas.isdigit() or int(esperadas) < len(lista("actas"))):
                raise ValueError(f"CAUSAS_PORTAL_INVALIDAS fila {numero}")
            deuda = valores["deuda_objetivo"]
            if deuda:
                try:
                    valida_deuda = (bool(re.fullmatch(r"\d+(?:\.\d{2})?", deuda))
                                    and Decimal(deuda) > 0)
                except InvalidOperation:
                    valida_deuda = False
                if not valida_deuda:
                    raise ValueError(f"DEUDA_OBJETIVO_INVALIDA fila {numero}")
            casos.append(Caso(
                valores["id_caso"], valores["patente"].upper(), valores["dni"],
                valores["numero_tramite"], valores["sexo"], lista("actas"),
                valores["motivo"], adjuntos, valores["autorizado"].upper() == "SI",
                esperadas, deuda, objetivo, roles_adjuntos
            ))
        if len({c.id_caso for c in casos}) != len(casos):
            raise ValueError("CASOS_DUPLICADOS")
        actas = [a for c in casos for a in c.actas]
        if len(set(actas)) != len(actas):
            raise ValueError("ACTAS_DUPLICADAS")
        if not casos:
            raise ValueError("LOTE_VACIO")
        return casos
    finally:
        book.close()
