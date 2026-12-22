import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from infraccionesba.evidencia import (carpeta, generar_pdf_respaldo,
                                      nombre_pdf_respaldo, registrar)
from infraccionesba.domain import Caso


class EvidenciaTest(unittest.TestCase):
    def test_genera_pdf_de_respaldo_verificado_y_privado(self):
        with tempfile.TemporaryDirectory() as temp:
            class Page:
                content = ""
                def screenshot(self, **_kwargs):
                    return b"\x89PNG\r\n\x1a\nfixture"
                def set_content(self, contenido, **_kwargs):
                    self.content = contenido
                def pdf(self, **_kwargs):
                    return b"%PDF-1.7\nrespaldo\n%%EOF\n"
            class Browser:
                def __init__(self):
                    self.page = Page()
                def new_page(self):
                    return self.page
                def close(self):
                    pass
            class BrowserType:
                def launch(self, **kwargs):
                    self.kwargs = kwargs
                    self.browser = Browser()
                    return self.browser
            browser_type = BrowserType()
            caso = Caso("C1", "AA000AA", "12345678", "00112233445", "M",
                        ("01-001",), "MOTIVO", ("D", "I", "C"), True,
                        deuda_objetivo="123.45")
            meta = generar_pdf_respaldo(browser_type, Page(), caso, "PRESENTADO",
                                        Path(temp) / "evidencia")
            archivo = Path(temp) / "evidencia" / "AA000AA_01-001_123.45.pdf"
            self.assertTrue(archivo.is_file())
            self.assertEqual(meta["archivo"], archivo.name)
            self.assertRegex(meta["fecha_argentina"],
                             r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}")
            self.assertEqual(archivo.read_bytes()[:5], b"%PDF-")
            self.assertEqual(meta["sha256"], __import__("hashlib").sha256(
                archivo.read_bytes()).hexdigest())
            self.assertTrue(browser_type.kwargs["headless"])
            self.assertRegex(browser_type.browser.page.content,
                              r"Fecha \(Argentina\)</dt><dd>\d{2}/\d{2}/\d{4} "
                              r"\d{2}:\d{2}:\d{2}</dd>")

    def test_no_genera_pdf_si_estado_no_esta_verificado(self):
        browser_type = MagicMock()
        caso = Caso("C1", "AA000AA", "12345678", "00112233445", "M",
                    ("01-001",), "MOTIVO", ("D", "I", "C"), True,
                    deuda_objetivo="123.45")
        with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(
                ValueError, "PDF_REQUIERE_RESULTADO_VERIFICADO"):
            generar_pdf_respaldo(browser_type, MagicMock(), caso, "REVISAR",
                                 Path(temp) / "evidencia")
        browser_type.launch.assert_not_called()

    def test_pdf_invalido_no_se_publica(self):
        with tempfile.TemporaryDirectory() as temp:
            browser = MagicMock()
            browser.new_page.return_value.pdf.return_value = b"not a PDF"
            browser_type = MagicMock()
            browser_type.launch.return_value = browser
            caso = Caso("C1", "AA000AA", "12345678", "00112233445", "M",
                        ("01-001",), "MOTIVO", ("D", "I", "C"), True,
                        deuda_objetivo="123.45")
            page = MagicMock()
            page.screenshot.return_value = b"\x89PNG\r\n\x1a\nfixture"
            with self.assertRaisesRegex(ValueError, "PDF_RESPALDO_INVALIDO"):
                generar_pdf_respaldo(browser_type, page, caso, "PRESENTADO",
                                     Path(temp) / "evidencia")
            self.assertFalse((Path(temp) / "evidencia" /
                              "AA000AA_01-001_123.45.pdf").exists())

    def test_nombre_incluye_dominio_acta_y_total_normalizado(self):
        caso = Caso("C1", "af536fs", "12345678", "00112233445", "M",
                    ("02-148-00216570-3",), "MOTIVO", ("D", "I", "C"), True,
                    deuda_objetivo="175500")
        self.assertEqual(nombre_pdf_respaldo(caso),
                         "AF536FS_02-148-00216570-3_175500.00.pdf")

    def test_guarda_captura_y_manifiesto_sin_identidad(self):
        with tempfile.TemporaryDirectory() as temp:
            destino=carpeta(Path(temp),"CASO-INTERNO","ACTA-TEST-001")
            self.assertNotIn("CASO-INTERNO",str(destino))
            pagina=MagicMock()
            manifiesto=registrar(destino,"02_acta_seleccionada","VALIDADA",
                                 "ACTA-TEST-001",captura=pagina)
            pagina.screenshot.assert_called_once()
            datos=json.loads(manifiesto.read_text(encoding="utf8"))
            self.assertEqual(datos["eventos"][0]["resultado"],"VALIDADA")
            self.assertEqual(datos["eventos"][0]["captura"],"02_acta_seleccionada.png")
            texto=manifiesto.read_text(encoding="utf8")
            self.assertNotIn("numero_tramite",texto)
            self.assertNotIn("dni",texto)

    def test_rechaza_etapa_fuera_del_esquema(self):
        with tempfile.TemporaryDirectory() as temp:
            destino=carpeta(Path(temp),"CASO","ACTA")
            with self.assertRaisesRegex(ValueError,"ETAPA_EVIDENCIA_INVALIDA"):
                registrar(destino,"ruta/con-datos","OK","ACTA")


if __name__ == "__main__":
    unittest.main()
