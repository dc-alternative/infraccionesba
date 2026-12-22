import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from decimal import Decimal

from infraccionesba.consulta import consultar, extraer, informe, validar_seleccion
from infraccionesba.domain import Caso

FILA = """N° de Acta: 01-010-0000001-1 Estado CUPÓN: Vencida
Dominio: AA000AA Generación: 10/10/2025 Estado CAUSA: CON DEUDA
Vencimiento: 20/11/2025 Importe: $ 123.45"""
OTRA = FILA.replace("0000001", "0000002").replace("AA000AA", "BB000BB").replace("Vencida", "En fecha")
LISTADO = "Mis Infracciones (2) " + FILA + " " + OTRA
CASO = Caso("C1", "AA000AA", "00000000", "00000000000", "M",
            ("01-010-0000001-1",), "M", ("DOC",), True)


class ConsultaTest(unittest.TestCase):
    def test_control_por_dominio(self):
        multas = extraer(LISTADO)
        self.assertEqual(sum(m.importe for m in multas), Decimal("246.90"))
        self.assertIn("Coinciden", validar_seleccion(CASO, multas))
        self.assertIn("Solo consulta", validar_seleccion(replace(CASO, actas=()), multas))
        for ids in [(multas[1].acta,), ("INVÁLIDA",), tuple(m.acta for m in multas)]:
            self.assertIn("Revisar", validar_seleccion(replace(CASO, actas=ids), multas))

    def test_compara_cantidad_y_deuda_objetivo(self):
        multas = extraer(LISTADO)
        objetivo = replace(CASO, causas_esperadas_portal="1", deuda_objetivo="123.45",
                           cantidad_causas_objetivo="1")
        self.assertIn("Coinciden", validar_seleccion(objetivo, multas))
        self.assertIn("cantidad", validar_seleccion(
            replace(objetivo, causas_esperadas_portal="2"), multas))
        self.assertIn("deuda objetivo", validar_seleccion(
            replace(objetivo, deuda_objetivo="246.90"), multas))

    def test_errores(self):
        for antes, despues in [("(2)", "(3)"), ("0000002", "0000001"),
                               ("123.45", "1.234,50"), ("123.45", "0.00"),
                               ("20/11", "31/11"), ("20/11", "01/01"),
                               ("Dominio", "Otro"), ("CON DEUDA", "NUEVO")]:
            with self.subTest(cambio=antes), self.assertRaises(ValueError):
                extraer(LISTADO.replace(antes, despues))

    def test_detecta_domicilio_vial_pendiente(self):
        class Localizador:
            def inner_text(self, timeout=None):
                return "Constitución Obligatoria de Domicilio Vial Electrónico"

        class Pagina:
            url = "https://infraccionesba.gba.gob.ar/"

            def locator(self, selector):
                return Localizador()

        with self.assertRaisesRegex(ValueError, "PORTAL_REQUIERE_DOMICILIO_VIAL"):
            consultar(Pagina())

    def test_informe(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = informe(extraer(LISTADO), CASO, Path(tmp)).read_text(encoding="utf8")
            self.assertIn("$ 246,90", html)
            self.assertIn("BB000BB", html)
            self.assertNotIn(CASO.numero_tramite, html)
            self.assertNotIn(CASO.dni, html)
