import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from infraccionesba.excel import CAMPOS, leer_casos


class ExcelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "input.xlsx"

    def tearDown(self):
        self.tmp.cleanup()

    def escribir(self, *filas):
        book = Workbook()
        book.active.title = "Casos"
        book.active.append(CAMPOS)
        for fila in filas:
            book.active.append(fila)
        book.save(self.path)
        book.close()

    def test_preserva_ceros(self):
        self.escribir(("C1", "AA000AA", "00123456", "00001234567", "F",
                       "A1;A2", "M", "DOC", "SI"))
        caso = leer_casos(self.path)[0]
        self.assertEqual(caso.dni, "00123456")
        self.assertEqual(caso.numero_tramite, "00001234567")
        self.assertEqual(caso.actas, ("A1", "A2"))

    def test_rechaza_numero_sin_formato_texto(self):
        self.escribir(("C1", "AA000AA", 123456, "00001234567", "F",
                       "A1", "M", "DOC", "SI"))
        with self.assertRaisesRegex(ValueError, "CELDAS_DEBEN_SER_TEXTO"):
            leer_casos(self.path)

    def test_casos_duplicados(self):
        fila = ("C1", "AA000AA", "00123456", "00001234567", "F",
                "A1", "M", "DOC", "SI")
        self.escribir(fila, fila)
        with self.assertRaisesRegex(ValueError, "CASOS_DUPLICADOS"):
            leer_casos(self.path)

    def test_encabezado_despues_de_instrucciones(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Casos"
        sheet.append(("Instrucciones de carga",))
        sheet.append(("Los identificadores deben cargarse como texto.",))
        sheet.append(CAMPOS)
        sheet.append(("C1", "AA000AA", "00123456", "00001234567", "M",
                      "A1", "M", "file-00000001", "SI"))
        book.save(self.path)
        book.close()
        caso = leer_casos(self.path)[0]
        self.assertEqual(caso.dni, "00123456")
        self.assertEqual(caso.numero_tramite, "00001234567")
