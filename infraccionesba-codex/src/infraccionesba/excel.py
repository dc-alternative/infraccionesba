from pathlib import Path
from decimal import Decimal, InvalidOperation
import re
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


def leer_casos(path: Path) -> list[Caso]:
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        if "Casos" not in book.sheetnames:
            raise ValueError("HOJA_CASOS_FALTANTE")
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
        if len(set(encabezado)) != len(encabezado):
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
