"""Inventario y descarga idempotente de Excel desde una carpeta Drive."""
from pathlib import Path
import re
import sqlite3

from . import drive


def sincronizar(db, inbox, servicio=None):
    servicio = servicio or drive.cliente()
    archivos = drive.listar(servicio)
    tipos = {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.google-apps.spreadsheet",
    }
    libros = [x for x in archivos if x.get("mimeType") in tipos and (
        x.get("mimeType") == "application/vnd.google-apps.spreadsheet"
        or Path(x.get("name", "")).suffix.lower() == ".xlsx")]
    inbox = Path(inbox)
    inbox.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db, timeout=15)
    descargados, sin_cambios = [], []
    try:
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS drive_files (
                file_id TEXT PRIMARY KEY, name TEXT NOT NULL, modified TEXT,
                md5 TEXT, local_path TEXT NOT NULL, actualizado TEXT DEFAULT CURRENT_TIMESTAMP
            )""")
            for meta in libros:
                file_id = meta.get("id", "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", file_id):
                    raise ValueError("DRIVE_FILE_ID_INVALIDO")
                anterior = con.execute(
                    "SELECT md5, modified, local_path FROM drive_files WHERE file_id=?",
                    (file_id,)).fetchone()
                if anterior and anterior[:2] == (meta.get("md5Checksum"), meta.get("modifiedTime")):
                    sin_cambios.append(file_id)
                    continue
                version = (meta.get("md5Checksum") or meta.get("modifiedTime") or file_id)
                carpeta = inbox / re.sub(r"[^A-Za-z0-9_-]", "_", file_id) / re.sub(
                    r"[^A-Za-z0-9_-]", "_", version)
                if meta.get("mimeType") == "application/vnd.google-apps.spreadsheet":
                    local, completo = drive.exportar_google_sheet(servicio, file_id, carpeta)
                else:
                    local, completo = drive.descargar(servicio, file_id, carpeta)
                con.execute("""INSERT INTO drive_files(file_id,name,modified,md5,local_path)
                    VALUES(?,?,?,?,?) ON CONFLICT(file_id) DO UPDATE SET
                    name=excluded.name,modified=excluded.modified,md5=excluded.md5,
                    local_path=excluded.local_path,actualizado=CURRENT_TIMESTAMP""",
                    (file_id, completo["name"], completo.get("modifiedTime"),
                     completo.get("md5Checksum"), str(local)))
                descargados.append({"id": file_id, "nombre": completo["name"],
                                    "ruta": str(local)})
        return {"encontrados": len(libros), "descargados": descargados,
                "sin_cambios": len(sin_cambios)}
    finally:
        con.close()


def sincronizar_y_importar(db, inbox, servicio=None):
    """Syncs Drive and validates every cached workbook into the idempotent queue."""
    from .cola import importar

    resultado = sincronizar(db, inbox, servicio)
    with sqlite3.connect(db, timeout=15) as con:
        archivos = con.execute(
            "SELECT file_id,local_path FROM drive_files ORDER BY actualizado,file_id"
        ).fetchall()
    importaciones = []
    for file_id, local_path in archivos:
        try:
            detalle = importar(db, local_path, file_id)
            importaciones.append({"estado": "VALIDADO", **detalle})
        except (ValueError, OSError, sqlite3.Error):
            importaciones.append({"estado": "REVISAR", "codigo": "EXCEL_INVALIDO"})
    resultado["archivos_procesados"] = len(importaciones)
    resultado["importaciones"] = importaciones
    resultado["casos_importados"] = sum(x.get("importados", 0) for x in importaciones)
    resultado["casos_bloqueados"] = sum(x.get("bloqueados", 0) for x in importaciones)
    resultado["filas_requieren_revision"] = sum(
        x.get("cambios_requieren_revision", 0) for x in importaciones)
    return resultado
