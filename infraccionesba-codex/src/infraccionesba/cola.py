"""Importación validada de Excel a una cola local sin guardar credenciales."""
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing

from .excel import leer_casos
from .domain import FORMATOS_ROLES_ADJUNTOS


def importar(db, xlsx, drive_id="LOCAL"):
    xlsx = Path(xlsx)
    if xlsx.is_symlink() or not xlsx.is_file() or xlsx.suffix.lower() != ".xlsx":
        raise ValueError("EXCEL_INVALIDO")
    casos = leer_casos(xlsx)
    con = sqlite3.connect(db, timeout=15)
    nuevos = bloqueados = repetidos = cambios = 0
    try:
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS trabajos (
                acta TEXT PRIMARY KEY, caso TEXT NOT NULL, patente TEXT NOT NULL,
                estado TEXT NOT NULL, codigo TEXT NOT NULL, huella TEXT NOT NULL,
                fuente TEXT NOT NULL, actualizado TEXT DEFAULT CURRENT_TIMESTAMP,
                causas_esperadas_portal TEXT NOT NULL DEFAULT '',
                deuda_objetivo TEXT NOT NULL DEFAULT '',
                cantidad_causas_objetivo TEXT NOT NULL DEFAULT '',
                adjuntos_count INTEGER NOT NULL DEFAULT 0
            )""")
            columnas = {r[1] for r in con.execute("PRAGMA table_info(trabajos)")}
            migraciones = {
                "causas_esperadas_portal": "TEXT NOT NULL DEFAULT ''",
                "deuda_objetivo": "TEXT NOT NULL DEFAULT ''",
                "cantidad_causas_objetivo": "TEXT NOT NULL DEFAULT ''",
                "adjuntos_count": "INTEGER NOT NULL DEFAULT 0",
            }
            for columna, definicion in migraciones.items():
                if columna not in columnas:
                    con.execute(f"ALTER TABLE trabajos ADD COLUMN {columna} {definicion}")
            actuales = set()
            for caso in casos:
                errores = caso.errores()
                if (not caso.causas_esperadas_portal or not caso.deuda_objetivo
                        or not caso.cantidad_causas_objetivo
                        or caso.roles_adjuntos not in FORMATOS_ROLES_ADJUNTOS):
                    errores = (*errores, "DATOS_PRODUCCION_INCOMPLETOS")
                estado, codigo = ("BLOQUEADO", errores[0]) if errores else ("PENDIENTE", "VALIDADO")
                for acta in caso.actas or (f"FILA-{caso.id_caso}",):
                    actuales.add((caso.id_caso, acta))
                    datos = (caso.id_caso, caso.patente, caso.actas, caso.motivo,
                             caso.adjuntos, caso.autorizado, caso.causas_esperadas_portal,
                             caso.deuda_objetivo, caso.cantidad_causas_objetivo,
                             caso.roles_adjuntos)
                    huella = hashlib.sha256(
                        json.dumps(datos, ensure_ascii=True).encode()).hexdigest()
                    anterior = con.execute(
                        "SELECT caso,huella,fuente FROM trabajos WHERE acta=?", (acta,)
                    ).fetchone()
                    if anterior is None:
                        con.execute("""INSERT INTO trabajos
                            (acta,caso,patente,estado,codigo,huella,fuente,
                             causas_esperadas_portal,deuda_objetivo,cantidad_causas_objetivo,
                             adjuntos_count)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                            (acta, caso.id_caso, caso.patente, estado, codigo, huella, drive_id,
                             caso.causas_esperadas_portal, caso.deuda_objetivo,
                             caso.cantidad_causas_objetivo, len(caso.adjuntos)))
                        nuevos += estado == "PENDIENTE"
                        bloqueados += estado == "BLOQUEADO"
                    elif anterior == (caso.id_caso, huella, drive_id):
                        repetidos += 1
                    else:
                        con.execute("""UPDATE trabajos SET estado='BLOQUEADO',
                            codigo='FILA_CAMBIO_REQUIERE_REAPROBACION',huella=?,fuente=?,
                            causas_esperadas_portal=?,deuda_objetivo=?,
                            cantidad_causas_objetivo=?,adjuntos_count=?,
                            actualizado=CURRENT_TIMESTAMP WHERE acta=?""",
                            (huella, drive_id, caso.causas_esperadas_portal,
                             caso.deuda_objetivo, caso.cantidad_causas_objetivo,
                             len(caso.adjuntos), acta))
                        cambios += 1
            anteriores = con.execute(
                "SELECT acta,caso FROM trabajos WHERE fuente=?", (drive_id,)).fetchall()
            for acta, caso_id in anteriores:
                if (caso_id, acta) not in actuales:
                    con.execute("""UPDATE trabajos SET estado='BLOQUEADO',
                        codigo='ACTA_RETIRADA_REQUIERE_REVISION',actualizado=CURRENT_TIMESTAMP
                        WHERE acta=? AND fuente=?""", (acta, drive_id))
                    cambios += 1
        return {"importados": nuevos, "bloqueados": bloqueados,
                "duplicados": repetidos, "cambios_requieren_revision": cambios}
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
            "SELECT caso,acta,patente,estado,codigo,fuente,actualizado, "
            "causas_esperadas_portal,deuda_objetivo,cantidad_causas_objetivo,adjuntos_count "
            "FROM trabajos "
            "ORDER BY actualizado DESC,caso,acta")]
