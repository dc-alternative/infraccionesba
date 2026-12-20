import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from openpyxl import Workbook
from infraccionesba.excel import CAMPOS
from infraccionesba.navegador import seleccionar_acceso, completar


class AccesoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "entrada.xlsx"
        book = Workbook()
        hoja = book.active
        hoja.title = "Casos"
        hoja.append(CAMPOS)
        for codigo, sexo, permiso in (("A", "M", "NO"), ("B", "F", "SI"), ("C", "", "SI")):
            hoja.append((codigo, "", "12345678", "00112233445", sexo, "", "", "", permiso))
        book.save(self.path)
        book.close()

    def test_bloqueos(self):
        for codigo, motivo in (("A", "SIN_AUTORIZACION"), ("D", "CASO_NO_ENCONTRADO"),
                               ("C", "SEXO_INVALIDO")):
            with self.assertRaisesRegex(ValueError, motivo):
                seleccionar_acceso(self.path, codigo)

    def test_acceso(self):
        caso = seleccionar_acceso(self.path, "B")
        pagina = MagicMock()
        pagina.url = "https://sso-renaper.gba.gob.ar.ejemplo.invalid/"
        with self.assertRaisesRegex(ValueError, "ORIGEN_INESPERADO"):
            completar(pagina, caso)
        pagina.locator.assert_not_called()
        pagina.url = "https://sso-renaper.gba.gob.ar/"
        campos = {k: MagicMock() for k in ("#dni", "#nroTramite", "#sexo",
                                          'button[type="submit"]:enabled')}
        pagina.locator.side_effect = campos.__getitem__
        for campo, valor in zip(campos.values(), ("12345678", "00112233445", "F")):
            campo.input_value.return_value = valor
        completar(pagina, caso)
        campos["#nroTramite"].fill.assert_called_once_with("00112233445")
        boton = campos['button[type="submit"]:enabled']
        boton.click.assert_not_called()
        completar(pagina, caso, iniciar=True)
        boton.click.assert_called_once()
        campos["#sexo"].input_value.return_value = "M"
        with self.assertRaisesRegex(ValueError, "FORMULARIO_NO_COINCIDE"):
            completar(pagina, caso, iniciar=True)
        boton.click.assert_called_once()
