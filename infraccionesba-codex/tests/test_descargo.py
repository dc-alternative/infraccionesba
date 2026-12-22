import unittest
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

from infraccionesba.descargo import agregar, objetivo, preparar
from infraccionesba.domain import Acta, Caso


class PruebaDescargo(unittest.TestCase):
    def setUp(self):
        self.caso = Caso("TEST", "AA000AA", "00000000", "00000000000", "M",
                         ("01-001",), "", (), True)
        self.multas = [Acta("01-001", "AA000AA", True), Acta("01-002", "BB000BB", True)]
        self.listado = [MagicMock(acta=m.id_acta, dominio=m.patente) for m in self.multas]
        self.p = MagicMock(url="https://infraccionesba.gba.gob.ar/mi-web")
        self.fila = self.p.locator.return_value.filter.return_value
        self.fila.count.return_value = 1
        self.fila.inner_text.return_value = "Dominio: AA000AA"
        self.enlace = self.fila.locator.return_value
        self.enlace.count.return_value = 1
        self.caso_produccion = replace(
            self.caso, adjuntos=("descargo", "dni", "cedula"),
            causas_esperadas_portal="1", deuda_objetivo="123.45",
            cantidad_causas_objetivo="1")
        self.listado_importes = [
            SimpleNamespace(acta="01-001", dominio="AA000AA", importe=Decimal("123.45")),
            SimpleNamespace(acta="01-002", dominio="BB000BB", importe=Decimal("55.00"))]
        self.archivos = tuple(MagicMock() for _ in range(3))

    def test_precondiciones(self):
        for cambio in (dict(autorizado=False), dict(actas=()), dict(actas=("01-001","01-002")),
                       dict(patente="BB000BB"), dict(actas=("01-00",))):
            with self.assertRaises(ValueError):
                objetivo(replace(self.caso, **cambio), self.listado)
        with self.assertRaises(ValueError):
            objetivo(self.caso, self.listado * 2)

    def test_inhabilitada(self):
        self.enlace.count.return_value = 0
        with self.assertRaisesRegex(ValueError, "ACCION_NO_HABILITADA"):
            agregar(self.p, self.caso, self.listado)
        self.enlace.click.assert_not_called()

    def test_advertencia(self):
        filas = self.p.locator.return_value.locator.return_value
        filas.count.return_value = 1
        filas.get_by_text.return_value.count.return_value = 1
        filas.inner_text.return_value = "Dominio: AA000AA"
        self.assertEqual(preparar(self.p, self.caso_produccion,
                                  self.listado_importes, self.archivos), "REVISAR_ADVERTENCIA")
        self.enlace.click.assert_called_once()
        self.p.get_by_text.return_value.click.assert_called_once()
        self.p.locator.return_value.click.assert_not_called()

    def test_preparar_bloquea_deuda_distinta_antes_de_seleccionar(self):
        caso=replace(self.caso_produccion,deuda_objetivo="124.00")
        with self.assertRaisesRegex(ValueError,"SELECCION_EXCEL_NO_COINCIDE"):
            preparar(self.p,caso,self.listado_importes,self.archivos)
        self.enlace.click.assert_not_called()

    def test_preparar_bloquea_sin_los_tres_adjuntos(self):
        caso=replace(self.caso_produccion,adjuntos=("descargo",))
        with self.assertRaisesRegex(ValueError,"DATOS_PRODUCCION_INCOMPLETOS"):
            preparar(self.p,caso,self.listado_importes,self.archivos)
        self.enlace.click.assert_not_called()
