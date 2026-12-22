import sqlite3
import tempfile
import unittest
from pathlib import Path

from infraccionesba.programacion import (
    cerrar_ejecucion, horario_configurado, reclamar_ejecucion, ultima_ejecucion,
)


class ProgramacionTest(unittest.TestCase):
    def test_horario_opcional_y_validado(self):
        self.assertIsNone(horario_configurado(""))
        self.assertEqual(horario_configurado("02:05"), "02:05")
        for valor in ("2:05", "24:00", "08:60", "mañana"):
            with self.assertRaisesRegex(ValueError, "DRIVE_SYNC_AT"):
                horario_configurado(valor)

    def test_ejecucion_diaria_es_idempotente_y_persistida(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "operation.sqlite"
            self.assertTrue(reclamar_ejecucion(db, "2026-12-23", "02:00"))
            self.assertFalse(reclamar_ejecucion(db, "2026-12-23", "02:00"))
            cerrar_ejecucion(db, "2026-12-23", {
                "archivos_procesados": 2, "casos_importados": 3,
                "casos_bloqueados": 1,
            })
            ultimo = ultima_ejecucion(db)
            self.assertEqual(ultimo["estado"], "COMPLETADO")
            self.assertEqual(ultimo["archivos"], 2)
            self.assertEqual(ultimo["importados"], 3)
            self.assertEqual(ultimo["bloqueados"], 1)

    def test_ejecucion_fallida_conserva_estado_revisable(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "operation.sqlite"
            self.assertTrue(reclamar_ejecucion(db, "2026-12-23", "02:00"))
            cerrar_ejecucion(db, "2026-12-23", codigo="DRIVE_FOLDER_ID_INVALIDO")
            ultimo = ultima_ejecucion(db)
            self.assertEqual(ultimo["estado"], "ERROR")
            self.assertEqual(ultimo["codigo"], "DRIVE_FOLDER_ID_INVALIDO")


if __name__ == "__main__":
    unittest.main()
