"""Datos sintéticos aislados para revisar el panel y sus transiciones."""
import argparse
from pathlib import Path
import sqlite3

from openpyxl import Workbook

from .cola import importar
from .domain import Caso, Estado
from .excel import CAMPOS_PRODUCCION
from .store import Store

ID_CASO = "DEMO-001"
DOMINIO = "ZZ000ZZ"
ACTAS = ("DEMO-ACTA-001", "DEMO-ACTA-002")


def caso_demo():
    return Caso(ID_CASO, DOMINIO, "00000000", "00000000000", "X", ACTAS,
                "MOTIVO FICTICIO", ("demo-file-descargo", "demo-file-dni",
                                    "demo-file-cedula"), True, "4", "12345.67", "2")


def crear(base: Path):
    base = base.resolve()
    base.mkdir(parents=True, exist_ok=True)
    db = base / "operacion.sqlite"
    libro_path = base / "casos-demo.xlsx"
    marca = base / "DEMO_ONLY.txt"
    if db.exists() or libro_path.exists() or marca.exists():
        raise FileExistsError("La carpeta ya contiene datos demo. Usá otra carpeta.")
    marca.write_text("DATOS FICTICIOS. NO USAR COMO OPERACION REAL.\n", encoding="utf8")
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Casos"
    hoja.append(CAMPOS_PRODUCCION)
    c = caso_demo()
    hoja.append((c.id_caso, c.patente, c.dni, c.numero_tramite, c.sexo,
                 ";".join(c.actas), c.motivo, "", "SI", c.causas_esperadas_portal,
                 c.deuda_objetivo, c.cantidad_causas_objetivo, *c.adjuntos))
    libro.save(libro_path)
    libro.close()
    store = Store(db)
    store.cerrar()
    resultado = importar(db, libro_path, "LOCAL")
    if resultado["importados"] != len(ACTAS):
        raise RuntimeError("La fila sintética no se importó como estaba previsto.")
    print(f"Caso ficticio creado: {ID_CASO}, {len(ACTAS)} actas, estado PENDIENTE.")
    print(f"Excel: {libro_path}")
    print(f"SQLite: {db}")


def avanzar(base: Path, paso: str):
    base = base.resolve()
    db = base / "operacion.sqlite"
    if not db.is_file():
        raise FileNotFoundError("No existe la base de datos del demo.")
    marca = base / "DEMO_ONLY.txt"
    if not marca.is_file() or marca.read_text(encoding="utf8") != (
            "DATOS FICTICIOS. NO USAR COMO OPERACION REAL.\n"):
        raise ValueError("Se requiere la marca de base sintética. No se modificó SQLite.")
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        jobs = con.execute("SELECT acta,caso FROM trabajos ORDER BY acta").fetchall()
        if jobs != [(acta, ID_CASO) for acta in sorted(ACTAS)]:
            raise ValueError("La cola no coincide exactamente con el caso demo.")
        ajenos = con.execute(
            "SELECT count(*) FROM actas WHERE caso<>?", (ID_CASO,)).fetchone()[0]
        if ajenos:
            raise ValueError("La base contiene casos ajenos al demo. No se modificó SQLite.")
    finally:
        con.close()
    store = Store(db)
    try:
        rows = store.db.execute(
            "SELECT acta,caso,estado FROM actas ORDER BY acta").fetchall()
        esperado = sorted(ACTAS)
        existentes = sorted(r[0] for r in rows if r[1] == ID_CASO)
        if existentes and existentes != esperado:
            raise ValueError("La base no coincide con el caso demo esperado.")
        if not existentes:
            caso_demo_actual = caso_demo()
            if paso != "procesando" or not store.reservar(caso_demo_actual):
                raise ValueError("El paso inicial debe ser procesando.")
            print("Estado cambiado a PROCESANDO para ambas actas.")
            return
        estados = {r[0]: Estado(r[2]) for r in rows if r[1] == ID_CASO}
        caso = caso_demo()
        if paso == "procesando":
            raise ValueError("El caso ya empezó. Elegí enviando o final.")
        if paso == "enviando":
            if set(estados.values()) != {Estado.PROCESANDO}:
                raise ValueError("Para pasar a ENVIANDO ambas actas deben estar PROCESANDO.")
            store.marcar(caso, {a: Estado.ENVIANDO for a in ACTAS})
            print("Estado cambiado a ENVIANDO para ambas actas.")
            return
        if paso == "final":
            if set(estados.values()) != {Estado.ENVIANDO}:
                raise ValueError("Para finalizar ambas actas deben estar ENVIANDO.")
            store.marcar(caso, {ACTAS[0]: Estado.PRESENTADO, ACTAS[1]: Estado.REVISAR})
            print("Demo final: una acta PRESENTADO y una REVISAR, para mostrar estado parcial.")
            return
        raise ValueError("Paso demo no reconocido.")
    finally:
        store.cerrar()


def main():
    parser = argparse.ArgumentParser(description="Panel local con caso sintético")
    sub = parser.add_subparsers(dest="accion", required=True)
    crear_cmd = sub.add_parser("crear")
    crear_cmd.add_argument("--work-dir", type=Path, default=Path("var/panel-demo"))
    avanzar_cmd = sub.add_parser("avanzar")
    avanzar_cmd.add_argument("--work-dir", type=Path, default=Path("var/panel-demo"))
    avanzar_cmd.add_argument("--paso", choices=("procesando", "enviando", "final"), required=True)
    args = parser.parse_args()
    try:
        if args.accion == "crear":
            crear(args.work_dir)
        else:
            avanzar(args.work_dir, args.paso)
    except (FileExistsError, FileNotFoundError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
