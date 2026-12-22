from pathlib import Path
from openpyxl import load_workbook
from .domain import Caso

CAMPOS = ("id_caso", "patente", "dni", "numero_tramite", "sexo", "actas",
          "motivo", "adjuntos", "autorizado")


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
            for k in CAMPOS:
                cell = cells[k]
                raw[k] = cell.value
                if cell.value is not None and cell.data_type not in ("s", "inlineStr"):
                    raise ValueError(f"CELDAS_DEBEN_SER_TEXTO fila {numero} campo {k}")
            valores = {k: (raw[k] or "").strip() for k in CAMPOS}
            if valores["autorizado"].upper() not in ("SI", "NO"):
                raise ValueError(f"AUTORIZACION_INVALIDA fila {numero}")
            def lista(k: str) -> tuple[str, ...]:
                if not valores[k]:
                    return ()
                items = tuple(x.strip() for x in valores[k].split(";"))
                if not all(items) or len(set(items)) != len(items):
                    raise ValueError(f"LISTA_INVALIDA fila {numero} campo {k}")
                return items
            casos.append(Caso(
                valores["id_caso"], valores["patente"].upper(), valores["dni"],
                valores["numero_tramite"], valores["sexo"], lista("actas"),
                valores["motivo"], lista("adjuntos"), valores["autorizado"].upper() == "SI"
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
