"""Daily Drive intake schedule. This does not submit portal descargos."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sqlite3
from contextlib import closing
from threading import Event, Thread
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .sincronizacion import sincronizar_y_importar

try:
    ZONA_ARGENTINA = ZoneInfo("America/Argentina/Buenos_Aires")
except ZoneInfoNotFoundError:
    # Argentina currently uses UTC-3. The tzdata dependency supplies IANA data
    # in deployment, while this fallback keeps local Windows runs usable.
    ZONA_ARGENTINA = timezone(timedelta(hours=-3), "ART")
_FORMATO_HORA = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def horario_configurado(valor: str) -> str | None:
    hora = valor.strip()
    if not hora:
        return None
    if not _FORMATO_HORA.fullmatch(hora):
        raise ValueError("DRIVE_SYNC_AT debe usar HH:MM en horario argentino.")
    return hora


def reclamar_ejecucion(db: Path, fecha: str, hora: str) -> bool:
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db, timeout=15)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS programacion_drive (
            fecha TEXT PRIMARY KEY, hora TEXT NOT NULL, estado TEXT NOT NULL,
            inicio TEXT NOT NULL, fin TEXT, archivos INTEGER, importados INTEGER,
            bloqueados INTEGER, codigo TEXT NOT NULL DEFAULT '')""")
        with con:
            cursor = con.execute("""INSERT OR IGNORE INTO programacion_drive
                (fecha,hora,estado,inicio) VALUES(?,?,'EJECUTANDO',?)""",
                (fecha, hora, datetime.now(ZONA_ARGENTINA).isoformat(timespec="seconds")))
        return cursor.rowcount == 1


def cerrar_ejecucion(db: Path, fecha: str, resultado=None, codigo="") -> None:
    resultado = resultado or {}
    with closing(sqlite3.connect(db, timeout=15)) as con:
        with con:
            con.execute("""UPDATE programacion_drive SET estado=?,fin=?,archivos=?,
                importados=?,bloqueados=?,codigo=? WHERE fecha=? AND estado='EJECUTANDO'""",
                ("COMPLETADO" if not codigo else "ERROR",
                 datetime.now(ZONA_ARGENTINA).isoformat(timespec="seconds"),
                 resultado.get("archivos_procesados"), resultado.get("casos_importados"),
                 resultado.get("casos_bloqueados"), codigo[:80], fecha))


def ultima_ejecucion(db: Path) -> dict | None:
    if not Path(db).exists():
        return None
    try:
        with closing(sqlite3.connect(db, timeout=5)) as con:
            con.row_factory = sqlite3.Row
            existe = con.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='programacion_drive'""").fetchone()
            fila = con.execute("SELECT * FROM programacion_drive ORDER BY fecha DESC LIMIT 1").fetchone() if existe else None
            return dict(fila) if fila else None
    except sqlite3.Error:
        return None


def _loop(db: Path, inbox: Path, hora: str, detener: Event) -> None:
    while not detener.wait(15):
        ahora = datetime.now(ZONA_ARGENTINA)
        # Run at the configured minute or catch up after a restart later today.
        if ahora.strftime("%H:%M") < hora:
            continue
        fecha = ahora.date().isoformat()
        if not reclamar_ejecucion(db, fecha, hora):
            continue
        try:
            resultado = sincronizar_y_importar(db, inbox)
            cerrar_ejecucion(db, fecha, resultado)
        except Exception as exc:
            codigo = str(exc) if isinstance(exc, ValueError) else "DRIVE_SYNC_ERROR"
            cerrar_ejecucion(db, fecha, codigo=codigo)


class ProgramadorDrive:
    def __init__(self, db: Path, inbox: Path, hora: str | None):
        self.db = Path(db)
        self.inbox = Path(inbox)
        self.hora = hora
        self.detener = Event()
        self.hilo = None

    def iniciar(self):
        if self.hora:
            self.hilo = Thread(target=_loop,
                               args=(self.db, self.inbox, self.hora, self.detener),
                               name="programador-drive", daemon=True)
            self.hilo.start()

    def cerrar(self):
        self.detener.set()
        if self.hilo:
            self.hilo.join(timeout=2)
