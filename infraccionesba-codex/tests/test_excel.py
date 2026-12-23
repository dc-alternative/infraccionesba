import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from infraccionesba.excel import CAMPOS, CAMPOS_PRODUCCION, leer_casos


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

    def test_estructura_produccion_agrupa_tres_adjuntos_y_objetivo(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Casos"
        sheet.append(CAMPOS_PRODUCCION)
        sheet.append(("C1", "AA000AA", "00123456", "00001234567", "M",
                      "A1;A2", "Motivo", "", "SI", "4", "1234.50", "2",
                      "drive-descargo", "drive-dni", "drive-cedula"))
        book.save(self.path)
        book.close()
        caso = leer_casos(self.path)[0]
        self.assertEqual(caso.adjuntos, ("drive-descargo", "drive-dni", "drive-cedula"))
        self.assertEqual(caso.cantidad_causas_objetivo, "2")
        self.assertEqual(caso.deuda_objetivo, "1234.50")

    def test_produccion_admite_dos_imagenes_combinadas_de_identidad(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Casos"
        sheet.append(CAMPOS_PRODUCCION)
        sheet.append(("C1", "AA000AA", "00123456", "00001234567", "M",
                      "A1", "Motivo", "", "SI", "1", "1234.50", "1",
                      "drive-descargo", "", "", "frente-combinado.jpg;dorso-combinado.jpg"))
        book.save(self.path)
        book.close()
        caso = leer_casos(self.path)[0]
        self.assertEqual(caso.adjuntos, (
            "drive-descargo", "frente-combinado.jpg", "dorso-combinado.jpg"))
        self.assertEqual(caso.roles_adjuntos, (
            "descargo", "dni_cedula_frente", "dni_cedula_dorso"))

    def test_produccion_admite_cuatro_imagenes_separadas_por_cara(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Casos"
        sheet.append(CAMPOS_PRODUCCION)
        sheet.append(("C1", "AA000AA", "00123456", "00001234567", "M",
                      "A1", "Motivo", "", "SI", "1", "1234.50", "1",
                      "drive-descargo", "", "", "dni-frente.jpg;dni-dorso.jpg;"
                      "cedula-frente.jpg;cedula-dorso.jpg"))
        book.save(self.path)
        book.close()
        caso = leer_casos(self.path)[0]
        self.assertEqual(len(caso.adjuntos), 5)
        self.assertEqual(caso.roles_adjuntos, (
            "descargo", "dni_frente", "dni_dorso", "cedula_frente", "cedula_dorso"))

    def test_bloquea_cantidad_ambigua_o_modo_de_adjuntos_mezclado(self):
        for identidad, dni in (("frente.jpg", ""),
                               ("frente.jpg;dorso.jpg;extra.jpg", ""),
                               ("frente.jpg;dorso.jpg", "dni.jpg")):
            book = Workbook()
            sheet = book.active
            sheet.title = "Casos"
            sheet.append(CAMPOS_PRODUCCION)
            sheet.append(("C1", "AA000AA", "00123456", "00001234567", "M",
                          "A1", "Motivo", "", "SI", "1", "1234.50", "1",
                          "drive-descargo", dni, "", identidad))
            book.save(self.path)
            book.close()
            with self.assertRaisesRegex(ValueError, "ADJUNTOS_INCOMPLETOS"):
                leer_casos(self.path)

    def test_bloquea_cantidad_que_no_coincide_con_actas(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Casos"
        sheet.append(CAMPOS_PRODUCCION)
        sheet.append(("C1", "AA000AA", "00123456", "00001234567", "M",
                      "A1;A2", "Motivo", "", "SI", "4", "1234.50", "1",
                      "drive-descargo", "drive-dni", "drive-cedula"))
        book.save(self.path)
        book.close()
        with self.assertRaisesRegex(ValueError, "CANTIDAD_CAUSAS_NO_COINCIDE"):
            leer_casos(self.path)
