import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import tempfile

from infraccionesba.descargo import (aceptar_segunda_confirmacion, adjuntar_archivos,
                                     cancelar_segunda_confirmacion,
                                     agregar, comprobar_resultado, iniciar_confirmacion,
                                     objetivo, preparar, verificar_elegibilidad)
from infraccionesba.adjuntos import Archivo, digest
from infraccionesba.domain import Acta, Caso
from infraccionesba.navegador import solicitar_confirmacion_operador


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

    def test_verificar_elegibilidad_no_modifica_la_seleccion(self):
        self.assertEqual(verificar_elegibilidad(self.p, self.caso, self.listado),
                         "DESCARGO_HABILITADO")
        self.enlace.click.assert_not_called()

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
        with self.assertRaisesRegex(ValueError,"ADVERTENCIA_PORTAL_REQUIERE_REVISION"):
            preparar(self.p, self.caso_produccion, self.listado_importes, self.archivos)
        self.enlace.click.assert_called_once()
        self.p.get_by_text.return_value.click.assert_called_once()
        self.p.locator.return_value.click.assert_not_called()

    def test_preparar_bloquea_deuda_distinta_antes_de_seleccionar(self):
        caso=replace(self.caso_produccion,deuda_objetivo="124.00")
        with self.assertRaisesRegex(ValueError,"SELECCION_EXCEL_NO_COINCIDE"):
            preparar(self.p,caso,self.listado_importes,self.archivos)
        self.enlace.click.assert_not_called()

    def test_preparar_bloquea_si_acta_del_portal_tiene_otro_dominio(self):
        portal = [SimpleNamespace(acta="01-001", dominio="BB000BB",
                                  importe=Decimal("123.45"))]
        with self.assertRaisesRegex(ValueError, "SELECCION_EXCEL_NO_COINCIDE"):
            preparar(self.p, self.caso_produccion, portal, self.archivos)
        self.enlace.click.assert_not_called()

    def test_preparar_bloquea_sin_los_tres_adjuntos(self):
        caso=replace(self.caso_produccion,adjuntos=("descargo",))
        with self.assertRaisesRegex(ValueError,"DATOS_PRODUCCION_INCOMPLETOS"):
            preparar(self.p,caso,self.listado_importes,self.archivos)
        self.enlace.click.assert_not_called()

    def test_adjuntar_exige_tres_archivos_verificados_en_el_control(self):
        with tempfile.TemporaryDirectory() as temp:
            paths=[]
            for name, rol in zip(("doc-0001.jpg","doc-0002.jpg","doc-0003.jpg"),
                                 ("descargo","dni","cedula")):
                path=Path(temp)/name
                path.write_bytes(name.encode())
                paths.append(Archivo(path,digest(path),rol))
            control=MagicMock()
            control.page.url=self.p.url
            control.count.return_value=1
            control.is_enabled.return_value=True
            control.get_attribute.side_effect=lambda key: {
                "type":"file","multiple":"multiple","accept":".jpg,.jpeg,.pdf"}[key]
            control.evaluate.return_value=[p.ruta.name for p in paths]
            self.p.locator.return_value.count.return_value=1
            self.p.locator.return_value.first=control
            self.p.locator.return_value.inner_text.return_value=" ".join(
                p.ruta.name for p in paths)
            adjuntar_archivos(self.p,self.caso_produccion,tuple(paths))
            control.set_input_files.assert_called_once()

    def test_adjuntar_bloquea_roles_incorrectos_antes_de_cargar(self):
        with tempfile.TemporaryDirectory() as temp:
            paths=[]
            for name, rol in zip(("doc-0001.jpg","doc-0002.jpg","doc-0003.jpg"),
                                 ("descargo","cedula","dni")):
                path=Path(temp)/name
                path.write_bytes(name.encode())
                paths.append(Archivo(path,digest(path),rol))
            self.p.locator.return_value.count.return_value=1
            with self.assertRaisesRegex(ValueError,"ROLES_ADJUNTOS_INVALIDOS"):
                adjuntar_archivos(self.p,self.caso_produccion,tuple(paths))
            self.p.locator.return_value.first.set_input_files.assert_not_called()

    def test_dos_barreras_dejan_dialogo_retenido_hasta_aceptacion_explicita(self):
        dialogo=MagicMock(type="confirm",message="¿Confirma enviar el descargo?")
        handler={}
        self.p.on.side_effect=lambda evento, callback: handler.update({evento:callback})
        boton=MagicMock()
        boton.count.return_value=1
        boton.is_enabled.return_value=True
        boton.click.side_effect=lambda **_: handler["dialog"](dialogo)
        self.p.get_by_role.return_value=boton
        pendiente=iniciar_confirmacion(self.p)
        self.assertEqual(pendiente["tipo"],"dialog")
        boton.click.assert_called_once_with(no_wait_after=True)
        dialogo.accept.assert_not_called()
        aceptar_segunda_confirmacion(self.p,pendiente)
        dialogo.accept.assert_called_once_with()

    def test_confirmacion_operador_exige_etapa_y_acta_exactas(self):
        solicitar_confirmacion_operador("01-001", "ENVIAR",
                                        lambda _: "ENVIAR 01-001")
        solicitar_confirmacion_operador("01-001", "CONFIRMAR",
                                        lambda _: "CONFIRMAR 01-001")
        for accion, respuesta in (("ENVIAR", "ENVIAR 01-002"),
                                  ("CONFIRMAR", "si")):
            with self.assertRaisesRegex(ValueError, f"CONFIRMACION_{accion}_NO_COINCIDE"):
                solicitar_confirmacion_operador("01-001", accion, lambda _: respuesta)
        with self.assertRaisesRegex(ValueError, "CONFIRMACION_CONFIRMAR_REQUIERE_OPERADOR"):
            solicitar_confirmacion_operador(
                "01-001", "CONFIRMAR", lambda _: (_ for _ in ()).throw(EOFError()))

    def test_cancelar_segunda_barrera_no_acepta_el_envio(self):
        dialogo = MagicMock(type="confirm", message="¿Confirma enviar el descargo?")
        manejador = lambda _: None
        pendiente = {"tipo": "dialog", "objeto": dialogo, "handler": manejador}
        cancelar_segunda_confirmacion(self.p, pendiente)
        dialogo.dismiss.assert_called_once_with()
        self.p.remove_listener.assert_called_once_with("dialog", manejador)
        dialogo.accept.assert_not_called()

    def test_resultado_exige_dominio_y_estado_positivo_explicito(self):
        self.fila.count.return_value = 1
        self.fila.inner_text.return_value = (
            "Acta 01-001. Dominio: BB000BB. Descargo presentado correctamente")
        self.assertEqual(comprobar_resultado(self.p, self.caso),
                         "REVISAR_RESULTADO_NO_VERIFICADO")
        self.fila.inner_text.return_value = (
            "Acta 01-001. Dominio: AA000AA. Descargo no presentado")
        self.assertEqual(comprobar_resultado(self.p, self.caso),
                         "REVISAR_RESULTADO_NO_VERIFICADO")

    def test_no_marca_presentado_sin_acta_y_acuse(self):
        self.fila.count.return_value=0
        self.assertEqual(comprobar_resultado(self.p,self.caso),
                         "REVISAR_RESULTADO_NO_VERIFICADO")
        self.fila.count.return_value=1
        self.fila.inner_text.return_value=(
            "Acta 01-001. Dominio: AA000AA. Descargo presentado correctamente")
        self.assertEqual(comprobar_resultado(self.p,self.caso),"PRESENTADO")
