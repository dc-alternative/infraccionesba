"""Importación validada de Excel a una cola local sin guardar credenciales."""
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing

from .excel import leer_casos


def importar(db, xlsx, drive_id="LOCAL"):
    xlsx = Path(xlsx)
    if xlsx.is_symlink() or not xlsx.is_file() or xlsx.suffix.lower() != ".xlsx":
        raise ValueError("EXCEL_INVALIDO")
    casos = leer_casos(xlsx)
    con = sqlite3.connect(db, timeout=15)
    nuevos = bloqueados = repetidos = 0
    try:
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS trabajos (
                acta TEXT PRIMARY KEY, caso TEXT NOT NULL, patente TEXT NOT NULL,
                estado TEXT NOT NULL, codigo TEXT NOT NULL, huella TEXT NOT NULL,
                fuente TEXT NOT NULL, actualizado TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            for caso in casos:
                errores = caso.errores()
                estado, codigo = ("BLOQUEADO", errores[0]) if errores else ("PENDIENTE", "VALIDADO")
                for acta in caso.actas or (f"FILA-{caso.id_caso}",):
                    datos = (caso.id_caso, caso.patente, acta, caso.motivo,
                             caso.adjuntos, caso.autorizado)
                    huella = hashlib.sha256(
                        json.dumps(datos, ensure_ascii=True).encode()).hexdigest()
                    cursor = con.execute("""INSERT OR IGNORE INTO trabajos
                        (acta,caso,patente,estado,codigo,huella,fuente)
                        VALUES(?,?,?,?,?,?,?)""",
                        (acta, caso.id_caso, caso.patente, estado, codigo, huella, drive_id))
                    if cursor.rowcount:
                        nuevos += estado == "PENDIENTE"
                        bloqueados += estado == "BLOQUEADO"
                    else:
                        repetidos += 1
        return {"importados": nuevos, "bloqueados": bloqueados, "duplicados": repetidos}
    finally:
        con.close()


def listar(db):
    if not Path(db).exists():
        return []
    with closing(sqlite3.connect(db, timeout=10)) as con:
        con.row_factory = sqlite3.Row
        existe = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trabajos'"
        ).fetchone()
        return [] if not existe else [dict(r) for r in con.execute(
            "SELECT caso,acta,patente,estado,codigo,actualizado FROM trabajos "
            "ORDER BY actualizado DESC,caso,acta")]
