import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from infraccionesba.domain import Acta, Caso, Estado
from infraccionesba.simulador import PortalSimulado
from infraccionesba.store import Store
from infraccionesba.worker import procesar


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "test.sqlite")
        self.caso = Caso("C1", "AA000AA", "00000000", "00000000000", "F",
                         ("A1", "A2"), "MOTIVO", ("DOC",), True)
        self.actas = [Acta("A1", "AA000AA", True), Acta("A2", "AA000AA", True),
                      Acta("A3", "AA000AA", True)]

    def tearDown(self):
        self.store.cerrar()
        self.tmp.cleanup()

    def ejecutar(self, portal, caso=None):
        return procesar(caso or self.caso, portal, self.store, habilitar_envio=True)

    def test_exito_y_no_duplicado(self):
        portal = PortalSimulado(self.actas)
        self.assertEqual(self.ejecutar(portal).estado, Estado.PRESENTADO)
        self.assertEqual(portal.envios, 1)
        self.assertIsNone(self.store.estado("A3"))
        self.assertEqual(self.ejecutar(portal).estado, Estado.REVISAR)
        self.assertEqual(portal.envios, 1)

    def test_sin_autorizacion(self):
        portal = PortalSimulado(self.actas)
        self.assertEqual(self.ejecutar(portal, replace(self.caso, autorizado=False)).estado, Estado.BLOQUEADO)
        self.assertEqual(portal.envios, 0)

    def test_reintento_de_revisar_requiere_opt_in_explicito(self):
        self.assertTrue(self.store.reservar(self.caso))
        self.store.marcar(self.caso, {"A1": Estado.REVISAR, "A2": Estado.REVISAR})
        self.assertFalse(self.store.reservar(self.caso))
        self.assertTrue(self.store.reservar(
            self.caso, permitir_reintento_revisar=True))
        self.assertEqual(self.store.estado("A1"), Estado.PROCESANDO)
        self.assertEqual(self.store.estado("A2"), Estado.PROCESANDO)

    def test_reintento_de_otro_caso_o_presentado_se_bloquea(self):
        self.assertTrue(self.store.reservar(self.caso))
        self.store.marcar(self.caso, {"A1": Estado.REVISAR, "A2": Estado.PRESENTADO})
        otro_caso = replace(self.caso, id_caso="C2")
        self.assertFalse(self.store.reservar(
            otro_caso, permitir_reintento_revisar=True))
        self.assertFalse(self.store.reservar(
            self.caso, permitir_reintento_revisar=True))

    def test_desactivado_por_defecto(self):
        portal = PortalSimulado(self.actas)
        self.assertEqual(procesar(self.caso, portal, self.store).estado, Estado.BLOQUEADO)
        self.assertEqual(portal.envios, 0)

    def test_acta_faltante(self):
        portal = PortalSimulado(self.actas[:1])
        self.assertEqual(self.ejecutar(portal).estado, Estado.REVISAR)
        self.assertEqual(portal.envios, 0)

    def test_patente_erronea(self):
        portal = PortalSimulado([Acta("A1", "BB000BB", True), self.actas[1]])
        self.assertEqual(self.ejecutar(portal).estado, Estado.REVISAR)
        self.assertEqual(portal.envios, 0)

    def test_envio_incierto(self):
        portal = PortalSimulado(self.actas, fallo_envio=True)
        self.assertEqual(self.ejecutar(portal).codigo, "ENVIO_INCIERTO")
        self.assertEqual(self.store.estado("A1"), Estado.REVISAR)
        self.ejecutar(portal)
        self.assertEqual(portal.envios, 1)

    def test_resultado_parcial(self):
        portal = PortalSimulado(self.actas, verificadas={"A1"})
        result = self.ejecutar(portal)
        self.assertEqual(result.estado, Estado.REVISAR)
        self.assertEqual(result.por_acta["A1"], Estado.PRESENTADO)
        self.assertEqual(result.por_acta["A2"], Estado.REVISAR)

    def test_acta_no_elegible(self):
        portal = PortalSimulado([Acta("A1", "AA000AA", False), self.actas[1]])
        self.assertEqual(self.ejecutar(portal).estado, Estado.REVISAR)
        self.assertEqual(portal.envios, 0)

    def test_actas_en_paralelo_no_reservan_parcialmente(self):
        first = PortalSimulado(self.actas)
        self.ejecutar(first)
        second = PortalSimulado([Acta("A4", "AA000AA", True), self.actas[0]])
        self.ejecutar(second, replace(self.caso, id_caso="C2", actas=("A4", "A1")))
        self.assertIsNone(self.store.estado("A4"))
        self.assertEqual(second.envios, 0)
