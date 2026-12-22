import os
import sys
import tempfile
import types
import unittest
from decimal import Decimal
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from infraccionesba import consulta, descargo, evidencia, navegador
from infraccionesba.domain import Caso, Estado
from infraccionesba.store import Store


class NavegadorSupervisadoTest(unittest.TestCase):
    def setUp(self):
        self.caso = Caso("C-TEST", "AA000AA", "12345678", "00112233445", "M",
                         ("01-001",), "MOTIVO", ("descargo", "dni", "cedula"), True,
                         "1", "123.45", "1")
        self.multas = [SimpleNamespace(acta="01-001", dominio="AA000AA",
                                       importe=Decimal("123.45"))]

    def ejecutar(self, root, answers, enviar=True, confirmar_final=False, falla_pdf=False,
                 falla_evidencia_resultado=False):
        page = MagicMock(url="https://infraccionesba.gba.gob.ar/mi-web")
        context = MagicMock()
        context.pages = [page]
        context.new_page.return_value = page
        browser = MagicMock()
        browser.new_context.return_value = context
        browser.is_connected.return_value = False
        motor = MagicMock()
        motor.chromium.launch.return_value = browser
        manager = MagicMock()
        manager.__enter__.return_value = motor
        manager.__exit__.return_value = False
        playwright = types.ModuleType("playwright")
        sync_api = types.ModuleType("playwright.sync_api")
        sync_api.Error = type("PlaywrightError", (Exception,), {})
        sync_api.sync_playwright = lambda: manager
        playwright.sync_api = sync_api
        prepared = root / "prepared"
        prepared.mkdir(exist_ok=True)
        adjuntos = []
        for rol in ("descargo", "dni", "cedula"):
            ruta = prepared / f"{rol}.pdf"
            ruta.write_bytes(b"test")
            adjunto = MagicMock(rol=rol, ruta=ruta)
            adjunto.verificar.return_value = None
            adjuntos.append(adjunto)
        adjuntos = tuple(adjuntos)
        pendiente = {"tipo": "dialog", "objeto": MagicMock(), "handler": lambda _: None,
                     "mensaje": "¿Confirma enviar el descargo?"}
        def registrar_falso(*args, **kwargs):
            if falla_evidencia_resultado and args[1] == "07_resultado_portal":
                raise OSError("DISCO_NO_DISPONIBLE")
        registrar = MagicMock(side_effect=registrar_falso)
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {
                "INFRACCIONES_DB": str(root / "state.sqlite"),
                "INFRACCIONES_EVIDENCE_DIR": str(root / "evidence"),
                "INFRACCIONES_BROWSER_CHANNEL": "chrome",
                "INFRACCIONES_HEADLESS": "0",
            }))
            stack.enter_context(patch.dict(sys.modules, {
                "playwright": playwright, "playwright.sync_api": sync_api,
            }))
            stack.enter_context(patch.object(navegador, "ingresar"))
            stack.enter_context(patch.object(navegador, "completar"))
            stack.enter_context(patch.object(consulta, "consultar", return_value=self.multas))
            stack.enter_context(patch.object(consulta, "informe", return_value=root / "report.html"))
            stack.enter_context(patch.object(consulta, "validar_seleccion",
                                             return_value="Coinciden actas y dominio"))
            stack.enter_context(patch.object(descargo, "preparar", return_value="FORMULARIO"))
            adjuntar = stack.enter_context(patch.object(descargo, "adjuntar_archivos"))
            primera = stack.enter_context(patch.object(descargo, "iniciar_confirmacion",
                                                       return_value=pendiente))
            aceptar = stack.enter_context(patch.object(descargo, "aceptar_segunda_confirmacion"))
            cancelar = stack.enter_context(patch.object(descargo, "cancelar_segunda_confirmacion"))
            stack.enter_context(patch.object(descargo, "comprobar_resultado",
                                             return_value="PRESENTADO"))
            respaldo = stack.enter_context(patch.object(
                evidencia, "generar_pdf_respaldo",
                side_effect=ValueError("PDF_GENERACION_FALLIDA") if falla_pdf else None,
                return_value={"archivo":"AA000AA_01-001_123.45.pdf","sha256":"a"*64,
                              "bytes":32,"fecha_utc":"2026-12-22T00:00:00+00:00"}))
            stack.enter_context(patch.object(evidencia, "registrar", registrar))
            stack.enter_context(patch("builtins.input", side_effect=answers))
            navegador.abrir(self.caso, iniciar=True, preparar_acta=True, archivos=adjuntos,
                            enviar=enviar, confirmar_final=confirmar_final)
        store = Store(root / "state.sqlite")
        estado = store.estado("01-001")
        store.cerrar()
        return adjuntar, primera, aceptar, cancelar, estado, browser, motor, respaldo, registrar

    def test_requisito_domicilio_pausa_y_solo_reanuda_si_listado_avanza(self):
        with patch("builtins.input", return_value=""):
            consultar = MagicMock(side_effect=[
                ValueError("PORTAL_REQUIERE_DOMICILIO_VIAL"), ["listado validado"]])
            self.assertEqual(navegador.consultar_con_revision_operador(
                MagicMock(), consultar), ["listado validado"])
            self.assertEqual(consultar.call_count, 2)

    def test_domicilio_sin_resolver_no_avanza(self):
        with patch("builtins.input", return_value=""):
            consultar = MagicMock(side_effect=[
                ValueError("PORTAL_REQUIERE_DOMICILIO_VIAL"),
                ValueError("PORTAL_REQUIERE_DOMICILIO_VIAL")])
            with self.assertRaisesRegex(ValueError, "DOMICILIO_VIAL_SIGUE_PENDIENTE"):
                navegador.consultar_con_revision_operador(MagicMock(), consultar)

    def test_domicilio_sin_terminal_se_detiene(self):
        consultar = MagicMock(side_effect=ValueError("PORTAL_REQUIERE_DOMICILIO_VIAL"))
        with patch("builtins.input", side_effect=EOFError()):
            with self.assertRaisesRegex(ValueError, "DOMICILIO_VIAL_REQUIERE_OPERADOR"):
                navegador.consultar_con_revision_operador(MagicMock(), consultar)

    def test_solo_enviar_carga_documentos_sin_confirmar_ni_reservar(self):
        with tempfile.TemporaryDirectory() as temp:
            adjuntar, primera, aceptar, cancelar, estado, browser, motor, _pdf, _register = self.ejecutar(
                Path(temp), ["CARGAR 01-001"], enviar=True, confirmar_final=False)
            adjuntar.assert_called_once()
            primera.assert_not_called()
            aceptar.assert_not_called()
            cancelar.assert_not_called()
            self.assertIsNone(estado)
            browser.close.assert_called_once()
            motor.chromium.launch.assert_called_once_with(channel="chrome", headless=False)

    def test_envio_completo_exige_dos_frases_y_verifica_resultado(self):
        with tempfile.TemporaryDirectory() as temp:
            adjuntar, primera, aceptar, cancelar, estado, _, _motor, pdf, registrar = self.ejecutar(
                Path(temp), ["CARGAR 01-001", "ENVIAR 01-001", "CONFIRMAR 01-001"],
                enviar=True, confirmar_final=True)
            adjuntar.assert_called_once()
            primera.assert_called_once()
            aceptar.assert_called_once()
            cancelar.assert_not_called()
            self.assertEqual(estado, Estado.PRESENTADO.value)
            pdf.assert_called_once()
            self.assertTrue(any(call.args[1] == "08_pdf_respaldo"
                                for call in registrar.call_args_list))

    def test_rechazo_de_primera_frase_no_reserva_ni_pulsa(self):
        with tempfile.TemporaryDirectory() as temp:
            adjuntar, primera, aceptar, cancelar, estado, _, _motor, _pdf, _register = self.ejecutar(
                Path(temp), ["CARGAR 01-001", "ENVIAR 01-002"],
                enviar=True, confirmar_final=True)
            adjuntar.assert_called_once()
            primera.assert_not_called()
            aceptar.assert_not_called()
            cancelar.assert_not_called()
            self.assertIsNone(estado)

    def test_rechazo_de_segunda_frase_cancela_y_marca_revision(self):
        with tempfile.TemporaryDirectory() as temp:
            _, primera, aceptar, cancelar, estado, _, _motor, _pdf, _register = self.ejecutar(
                Path(temp), ["CARGAR 01-001", "ENVIAR 01-001", "CONFIRMAR 01-002"],
                enviar=True, confirmar_final=True)
            primera.assert_called_once()
            cancelar.assert_called_once()
            aceptar.assert_not_called()
            self.assertEqual(estado, Estado.REVISAR.value)

    def test_fallo_de_pdf_no_revierte_presentacion_ni_reintenta(self):
        with tempfile.TemporaryDirectory() as temp:
            _adjuntar, primera, aceptar, cancelar, estado, _, _, pdf, registrar = self.ejecutar(
                Path(temp), ["CARGAR 01-001", "ENVIAR 01-001", "CONFIRMAR 01-001"],
                enviar=True, confirmar_final=True, falla_pdf=True)
            self.assertEqual(estado, Estado.PRESENTADO.value)
            primera.assert_called_once()
            aceptar.assert_called_once()
            cancelar.assert_not_called()
            pdf.assert_called_once()
            self.assertTrue(any(call.args[1] == "08_pdf_respaldo"
                                and str(call.args[2]).startswith("PDF_RESPALDO_PENDIENTE")
                                for call in registrar.call_args_list))

    def test_fallo_al_archivar_resultado_no_revierte_presentacion(self):
        with tempfile.TemporaryDirectory() as temp:
            _adjuntar, primera, aceptar, cancelar, estado, _, _, pdf, registrar = self.ejecutar(
                Path(temp), ["CARGAR 01-001", "ENVIAR 01-001", "CONFIRMAR 01-001"],
                enviar=True, confirmar_final=True, falla_evidencia_resultado=True)
            self.assertEqual(estado, Estado.PRESENTADO.value)
            primera.assert_called_once()
            aceptar.assert_called_once()
            cancelar.assert_not_called()
            pdf.assert_called_once()
            self.assertTrue(any(call.args[1] == "08_pdf_respaldo"
                                for call in registrar.call_args_list))

    def test_rechazo_revision_previa_no_carga_ni_reserva(self):
        with tempfile.TemporaryDirectory() as temp:
            adjuntar, primera, _aceptar, _cancelar, estado, _, _, _pdf, _register = self.ejecutar(
                Path(temp), ["CARGAR 01-002"], enviar=True, confirmar_final=True)
            adjuntar.assert_not_called()
            primera.assert_not_called()
            self.assertIsNone(estado)


if __name__ == "__main__":
    unittest.main()
