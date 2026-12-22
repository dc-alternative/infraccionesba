import sqlite3
import json
from pathlib import Path
from decimal import Decimal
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
        self.db.execute("""CREATE TABLE IF NOT EXISTS validaciones_portal (
            caso TEXT PRIMARY KEY, estado TEXT NOT NULL, mensaje TEXT NOT NULL,
            dominio_esperado TEXT NOT NULL, causas_esperadas TEXT NOT NULL,
            causas_observadas INTEGER NOT NULL, deuda_esperada TEXT NOT NULL,
            deuda_observada TEXT NOT NULL, actas_esperadas TEXT NOT NULL,
            actas_observadas TEXT NOT NULL, actualizado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        for evento in ("INSERT", "UPDATE"):
            self.db.execute(f"""CREATE TRIGGER IF NOT EXISTS registrar_{evento}
                AFTER {evento} ON actas BEGIN
                INSERT INTO historial(acta, caso, estado)
                VALUES (NEW.acta, NEW.caso, NEW.estado);
                END""")
        self.db.commit()

    def guardar_validacion_portal(self, caso: Caso, multas: list, mensaje: str) -> None:
        """Persiste la conciliación de solo lectura sin guardar credenciales personales."""
        del_dominio = [m for m in multas if m.dominio.upper() == caso.patente.upper()]
        por_acta = {m.acta: m for m in del_dominio}
        total = sum((por_acta[a].importe for a in caso.actas if a in por_acta), Decimal("0"))
        estado = "COINCIDE" if mensaje.startswith("Coinciden") else "REVISAR"
        with self.db:
            self.db.execute("""INSERT INTO validaciones_portal
                (caso,estado,mensaje,dominio_esperado,causas_esperadas,causas_observadas,
                 deuda_esperada,deuda_observada,actas_esperadas,actas_observadas,actualizado)
                VALUES(?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
                ON CONFLICT(caso) DO UPDATE SET estado=excluded.estado,mensaje=excluded.mensaje,
                dominio_esperado=excluded.dominio_esperado,
                causas_esperadas=excluded.causas_esperadas,
                causas_observadas=excluded.causas_observadas,
                deuda_esperada=excluded.deuda_esperada,deuda_observada=excluded.deuda_observada,
                actas_esperadas=excluded.actas_esperadas,actas_observadas=excluded.actas_observadas,
                actualizado=CURRENT_TIMESTAMP""", (
                    caso.id_caso, estado, mensaje, caso.patente,
                    caso.causas_esperadas_portal, len(del_dominio), caso.deuda_objetivo,
                    str(total), json.dumps(list(caso.actas)),
                    json.dumps([m.acta for m in del_dominio])))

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
