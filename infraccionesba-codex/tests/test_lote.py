import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from infraccionesba.excel import leer_casos
from infraccionesba.lote import aprobar, generar, simular
from infraccionesba.store import Store


class LoteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "lote"
        generar(self.base)
        self.path = self.base / "casos.xlsx"

    def modificar(self, coordenada, valor):
        libro = load_workbook(self.path)
        libro.active[coordenada] = valor
        libro.save(self.path)
        libro.close()

    def resultados(self):
        libro = load_workbook(self.base / "resultados.xlsx", read_only=True)
        try:
            return list(libro.active.values)[1:]
        finally:
            libro.close()

    def test_lote_reinicio_y_recuperacion(self):
        aprobar(self.base)
        with patch("infraccionesba.lote.respaldo", return_value="ERROR_ARCHIVO"):
            self.assertEqual(simular(self.base), 68)
        filas = self.resultados()
        self.assertEqual(len(filas), 140)
        self.assertEqual(Counter(f[2] for f in filas),
                         {"PRESENTADO": 133, "REVISAR": 5, "BLOQUEADO": 2})
        self.assertEqual(filas[0][5], "ERROR_ARCHIVO")
        self.assertEqual(filas[6][4], "ENVIO_INCIERTO")
        self.assertEqual(simular(self.base), 0)
        self.assertEqual(len(list((self.base / "evidencia").glob("*.html"))), 133)
        store = Store(self.base / "simulacion.sqlite")
        try:
            self.assertEqual(store.db.execute(
                "SELECT count(*) FROM historial WHERE estado='ENVIANDO'").fetchone()[0], 136)
        finally:
            store.cerrar()

    def test_cambios_tras_aprobar(self):
        aprobar(self.base)
        self.modificar("G2", "OTRO")
        (self.base / "documentos" / "DEMO-006.txt").write_text("cambio")
        with patch("infraccionesba.lote.respaldo", return_value=""):
            self.assertEqual(simular(self.base), 66)
        filas = self.resultados()
        for i in (0, 10):
            self.assertEqual(filas[i][4], "APROBACION_NO_COINCIDE")
        with self.assertRaises(FileExistsError):
            aprobar(self.base)

    def test_excel_invalido(self):
        for celda, valor, error in [
            ("I2", '="SI"', "CELDAS_DEBEN_SER_TEXTO"),
            ("I2", "S", "AUTORIZACION_INVALIDA"),
            ("I2", "SI", None),
            ("F2", "A;;B", "LISTA_INVALIDA"),
            ("F2", "DEMO-002-A", "ACTAS_DUPLICADAS"),
        ]:
            self.modificar(celda, valor)
            if error:
                with self.assertRaisesRegex(ValueError, error):
                    leer_casos(self.path)

    def test_adjunto_fuera_de_carpeta(self):
        self.modificar("H2", "../casos.xlsx")
        with self.assertRaisesRegex(ValueError, "REFERENCIA_INVALIDA"):
            aprobar(self.base)
        self.assertFalse((self.base / "aprobacion.json").exists())
