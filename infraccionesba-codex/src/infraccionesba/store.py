import sqlite3
from pathlib import Path
from .domain import Caso, Estado


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, timeout=10)
        self.db.execute("""CREATE TABLE IF NOT EXISTS actas (
            acta TEXT PRIMARY KEY, caso TEXT NOT NULL,
            estado TEXT NOT NULL, actualizado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS historial (
            id INTEGER PRIMARY KEY, acta TEXT NOT NULL, caso TEXT NOT NULL,
            estado TEXT NOT NULL, fecha TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        for evento in ("INSERT", "UPDATE"):
            self.db.execute(f"""CREATE TRIGGER IF NOT EXISTS registrar_{evento}
                AFTER {evento} ON actas BEGIN
                INSERT INTO historial(acta, caso, estado)
                VALUES (NEW.acta, NEW.caso, NEW.estado);
                END""")
        self.db.commit()

    def reservar(self, caso: Caso) -> bool:
        try:
            with self.db:
                self.db.executemany(
                    "INSERT INTO actas(acta, caso, estado) VALUES (?,?,?)",
                    [(a, caso.id_caso, Estado.PROCESANDO) for a in caso.actas]
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def marcar(self, caso: Caso, resultados: dict[str, Estado]) -> None:
        with self.db:
            for acta, estado in resultados.items():
                cursor = self.db.execute(
                    "UPDATE actas SET estado=?, actualizado=CURRENT_TIMESTAMP WHERE acta=? AND caso=?",
                    (estado, acta, caso.id_caso)
                )
                if cursor.rowcount != 1:
                    raise RuntimeError("REGISTRO_NO_ENCONTRADO")

    def estado(self, acta: str) -> str | None:
        fila = self.db.execute("SELECT estado FROM actas WHERE acta=?", (acta,)).fetchone()
        return fila[0] if fila else None

    def cerrar(self) -> None:
        self.db.close()
