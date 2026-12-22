import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import tempfile

from infraccionesba.descargo import (aceptar_segunda_confirmacion, adjuntar_archivos,
                                     aceptar_advertencia_pago_voluntario,
                                     cancelar_segunda_confirmacion,
                                     agregar, cargar_en_control, comprobar_resultado,
                                     iniciar_confirmacion,
                                     objetivo, preparar, seleccionar_o_reutilizar,
                                     seleccionar_motivo,
                                     retirar_seleccion_pendiente,
                                     resolver_advertencia_pago_voluntario,
                                     texto_advierte_perdida_beneficio, verificar_elegibilidad)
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
        self.p.locator.return_value.inner_text.return_value = ""
        self.fila = self.p.locator.return_value.filter.return_value
        self.fila.count.return_value = 1
        self.fila.inner_text.return_value = "Dominio: AA000AA"
        self.enlace = self.fila.locator.return_value
        self.enlace.count.return_value = 1
        self.caso_produccion = replace(
            self.caso, motivo="DESCARGO_GENERICO",
            adjuntos=("descargo", "dni", "cedula"),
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

    def test_acuse_explicito_de_presentacion_cuenta_aunque_la_fila_desaparezca(self):
        modal = MagicMock()
        modal.count.return_value = 1
        modal.inner_text.return_value = (
            "Su descargo fue debidamente presentado y toda resolución se comunicará")
        self.p.locator.side_effect = lambda selector: (
            modal if selector == ".modal:visible" else MagicMock())
        with patch("infraccionesba.descargo.comprobar_error_carga"):
            resultado = comprobar_resultado(self.p, self.caso_produccion)
        self.assertEqual(resultado, "PRESENTADO")

    def test_reutiliza_acta_que_ya_quedo_en_descargos_sin_agregar_otra(self):
        tab = MagicMock()
        tab.count.return_value = 1
        self.p.get_by_text.return_value = tab
        with patch("infraccionesba.descargo.agregar") as agregar_mock:
            self.assertEqual(seleccionar_o_reutilizar(self.p, self.caso, self.listado),
                             "SELECCION_REUTILIZADA")
        tab.click.assert_called_once_with(timeout=5000)
        agregar_mock.assert_not_called()

    def test_rechaza_estado_descargos_ambiguo(self):
        tab = MagicMock()
        tab.count.return_value = 0
        self.p.get_by_text.return_value = tab
        with self.assertRaisesRegex(ValueError, "ESTADO_DESCARGOS_AMBIGUO"):
            seleccionar_o_reutilizar(self.p, self.caso, self.listado)

    def test_retiro_borrador_exige_acta_y_dominio_exactos(self):
        tab1, tab0, panel, filas, retirar = (MagicMock() for _ in range(5))
        tab1.count.return_value = 1
        tab0.count.return_value = 1
        filas.count.return_value = 1
        filas.inner_text.return_value = "Dominio: AA000AA"
        filas.get_by_text.return_value = retirar
        retirar.count.return_value = 1
        retirar.is_enabled.return_value = True
        restante = MagicMock()
        restante.filter.return_value.count.return_value = 0
        def get_by_text(texto, exact=False):
            return tab1 if "1" in getattr(texto, "pattern", "") else tab0
        self.p.get_by_text.side_effect = get_by_text
        def locator(selector):
            if selector == ".tab-pane.active:visible":
                return panel
            if selector == ".tab-pane.active:visible .inf-head:visible":
                return restante
            return MagicMock()
        self.p.locator.side_effect = locator
        panel.locator.return_value.filter.return_value = filas
        self.assertEqual(retirar_seleccion_pendiente(self.p, self.caso),
                         "SELECCION_PENDIENTE_RETIRADA")
        retirar.click.assert_called_once_with(timeout=4000)

    def test_retiro_borrador_no_quita_acta_con_dominio_distinto(self):
        tab1, tab0, panel = MagicMock(), MagicMock(), MagicMock()
        tab1.count.return_value = 1
        tab0.count.return_value = 1
        self.p.get_by_text.side_effect = lambda texto, **_kwargs: (
            tab1 if "1" in getattr(texto, "pattern", "") else tab0)
        filas = panel.locator.return_value.filter.return_value
        filas.count.return_value = 1
        filas.inner_text.return_value = "Dominio: BB000BB"
        self.p.locator.side_effect = lambda selector: panel
        with self.assertRaisesRegex(ValueError, "ACTA_BORRADOR_NO_COINCIDE"):
            retirar_seleccion_pendiente(self.p, self.caso)
        filas.get_by_text.assert_not_called()

    def test_inhabilitada(self):
        self.enlace.count.return_value = 0
        with self.assertRaisesRegex(ValueError, "ACCION_NO_HABILITADA"):
            agregar(self.p, self.caso, self.listado)
        self.enlace.click.assert_not_called()

    def test_advertencia_preexistente_autorizada_se_acepta(self):
        modal = self.p.locator.return_value
        modal.count.return_value = 1
        modal.inner_text.return_value = (
            "Si es rechazado perderá el beneficio del pago voluntario")
        boton = modal.get_by_role.return_value
        boton.count.return_value = 1
        boton.is_enabled.return_value = True
        self.assertTrue(resolver_advertencia_pago_voluntario(
            self.p, self.caso_produccion))
        boton.click.assert_called_once_with(timeout=4000)

    def test_motivo_generico_selecciona_y_verifica_opcion_exacta(self):
        control = self.p.locator.return_value
        control.count.return_value = 1
        control.evaluate.return_value = [
            {"text": "Seleccione", "value": "-1", "disabled": False},
            {"text": "Genérico", "value": "7", "disabled": False}]
        control.input_value.return_value = "7"
        control.first = control
        self.assertEqual(seleccionar_motivo(self.p, self.caso_produccion), "Genérico")
        control.select_option.assert_called_once_with(value="7")

    def test_reconoce_advertencia_de_perdida_de_pago_voluntario(self):
        texto = ("Al continuar con el ingreso y envío del descargo, y en caso de ser "
                 "rechazado el mismo, se perderá el beneficio del pago voluntario.")
        self.assertTrue(texto_advierte_perdida_beneficio(texto))
        self.assertFalse(texto_advierte_perdida_beneficio(
            "No se pudo adjuntar el documento. Vuelva a intentar."))

    def test_no_acepta_modal_desconocido_ni_advertencia_sin_boton_unico(self):
        modal = self.p.locator.return_value
        modal.count.return_value = 1
        modal.inner_text.return_value = "Aviso distinto"
        with self.assertRaisesRegex(ValueError, "ADVERTENCIA_PAGO_VOLUNTARIO_NO_CONFIRMADA"):
            aceptar_advertencia_pago_voluntario(self.p)
        modal.get_by_role.assert_not_called()

    def test_acepta_advertencia_solo_con_texto_conocido_y_boton_unico(self):
        modal = self.p.locator.return_value
        modal.count.return_value = 1
        modal.inner_text.return_value = (
            "Si es rechazado perderá el beneficio del pago voluntario")
        button = modal.get_by_role.return_value
        button.count.return_value = 1
        button.is_enabled.return_value = True
        aceptar_advertencia_pago_voluntario(self.p)
        button.click.assert_called_once_with(timeout=4000)
        modal.wait_for.assert_called_once_with(state="hidden", timeout=5000)

    def test_advertencia_desconocida_no_se_acepta(self):
        modal = self.p.locator.return_value
        modal.count.return_value = 1
        modal.inner_text.return_value = "Aviso distinto"
        button = modal.get_by_role.return_value
        button.count.return_value = 1
        button.is_enabled.return_value = True
        with self.assertRaisesRegex(ValueError, "ADVERTENCIA_PORTAL_DESCONOCIDA"):
            resolver_advertencia_pago_voluntario(self.p, self.caso_produccion)
        button.click.assert_not_called()

    def test_advertencia_estandar_autorizada_se_cierra(self):
        modal = self.p.locator.return_value
        modal.count.return_value = 1
        modal.inner_text.return_value = (
            "Si es rechazado perderá el beneficio del pago voluntario")
        button = modal.get_by_role.return_value
        button.count.return_value = 1
        button.is_enabled.return_value = True
        resultado = resolver_advertencia_pago_voluntario(
            self.p, self.caso_produccion)
        self.assertTrue(resultado)
        button.click.assert_called_once_with(timeout=4000)

    def test_preparar_resuelve_modal_existente_antes_de_abrir_borrador(self):
        orden = []
        with patch("infraccionesba.descargo.resolver_advertencia_pago_voluntario",
                   side_effect=lambda *_args, **_kwargs: orden.append("advertencia")), \
             patch("infraccionesba.descargo.seleccionar_o_reutilizar",
                   side_effect=lambda *_args: orden.append("seleccion")), \
             patch("infraccionesba.descargo.seleccionar_motivo"), \
             patch("infraccionesba.descargo.comprobar_apartado",
                   return_value="REVISAR_SELECCION"):
            panel = self.p.locator.return_value
            boton = panel.locator.return_value.filter.return_value
            boton.count.return_value = 1
            boton.is_enabled.return_value = True
            controles = self.p.locator.return_value
            controles.first.wait_for.return_value = None
            preparar(self.p, self.caso_produccion, self.listado_importes,
                     self.archivos)
        self.assertEqual(orden[:2], ["advertencia", "seleccion"])
        self.assertEqual(orden[2], "advertencia")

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
            control.evaluate.return_value=[p.ruta.name for p in reversed(paths)]
            self.p.locator.return_value.count.return_value=1
            self.p.locator.return_value.first=control
            self.p.locator.return_value.inner_text.return_value=" ".join(
                p.ruta.name for p in paths)
            adjuntar_archivos(self.p,self.caso_produccion,tuple(paths))
            control.set_input_files.assert_called_once_with(
                [p.ruta.resolve() for p in paths])

    def test_adjuntar_conserva_las_dos_caras_de_dni_y_cedula(self):
        with tempfile.TemporaryDirectory() as temp:
            paths=[]
            for index, rol in enumerate(("descargo", "dni", "dni", "cedula", "cedula"),1):
                path=Path(temp)/f"doc-{index}.jpg"
                path.write_bytes(path.name.encode())
                paths.append(Archivo(path,digest(path),rol))
            control=MagicMock()
            control.page.url=self.p.url
            control.count.return_value=1
            control.is_enabled.return_value=True
            control.get_attribute.side_effect=lambda key: {
                "type":"file","multiple":"multiple","accept":".jpg,.jpeg"}[key]
            control.evaluate.return_value=[p.ruta.name for p in paths]
            self.p.locator.return_value.count.return_value=1
            self.p.locator.return_value.first=control
            self.p.locator.return_value.inner_text.return_value=" ".join(
                p.ruta.name for p in paths)
            adjuntar_archivos(self.p,self.caso_produccion,tuple(paths))
            control.set_input_files.assert_called_once_with(
                [p.ruta.resolve() for p in paths])

    def test_adjuntar_admite_dos_fotos_combinadas_frente_y_dorso(self):
        with tempfile.TemporaryDirectory() as temp:
            roles = ("descargo", "dni_cedula_frente", "dni_cedula_dorso")
            caso = replace(self.caso_produccion,
                           adjuntos=("descargo", "frente", "dorso"),
                           roles_adjuntos=roles)
            paths = []
            for index, rol in enumerate(roles, 1):
                path = Path(temp) / f"doc-{index}.jpg"
                path.write_bytes(path.name.encode())
                paths.append(Archivo(path, digest(path), rol))
            control = MagicMock()
            control.page.url = self.p.url
            control.count.return_value = 1
            control.is_enabled.return_value = True
            control.get_attribute.side_effect = lambda key: {
                "type": "file", "multiple": "multiple", "accept": ".jpg,.jpeg"}[key]
            control.evaluate.return_value = [p.ruta.name for p in paths]
            self.p.locator.return_value.count.return_value = 1
            self.p.locator.return_value.first = control
            self.p.locator.return_value.inner_text.return_value = " ".join(
                p.ruta.name for p in paths)
            adjuntar_archivos(self.p, caso, tuple(paths))
            control.set_input_files.assert_called_once_with([p.ruta.resolve() for p in paths])

    def test_adjuntar_admite_cuatro_fotos_separadas_y_exige_orden(self):
        with tempfile.TemporaryDirectory() as temp:
            roles = ("descargo", "dni_frente", "dni_dorso", "cedula_frente", "cedula_dorso")
            caso = replace(self.caso_produccion,
                           adjuntos=("D", "DF", "DD", "CF", "CD"),
                           roles_adjuntos=roles)
            paths = []
            for index, rol in enumerate(roles, 1):
                path = Path(temp) / f"doc-{index}.jpg"
                path.write_bytes(path.name.encode())
                paths.append(Archivo(path, digest(path), rol))
            control = MagicMock()
            control.page.url = self.p.url
            control.count.return_value = 1
            control.is_enabled.return_value = True
            control.get_attribute.side_effect = lambda key: {
                "type": "file", "multiple": "multiple", "accept": ".jpg,.jpeg"}[key]
            control.evaluate.return_value = [p.ruta.name for p in paths]
            self.p.locator.return_value.count.return_value = 1
            self.p.locator.return_value.first = control
            self.p.locator.return_value.inner_text.return_value = " ".join(
                p.ruta.name for p in paths)
            adjuntar_archivos(self.p, caso, tuple(paths))
            control.set_input_files.assert_called_once_with([p.ruta.resolve() for p in paths])
            with self.assertRaisesRegex(ValueError, "ROLES_ADJUNTOS_INVALIDOS"):
                adjuntar_archivos(self.p, caso, tuple(reversed(paths)))

    def test_adjuntar_espera_a_que_el_portal_refleje_los_archivos(self):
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
                "type":"file","multiple":"multiple","accept":".jpg,.jpeg"}[key]
            self.p.locator.return_value.count.return_value=1
            self.p.locator.return_value.first=control
            verificacion=MagicMock(side_effect=(False,False,True))
            with patch("infraccionesba.descargo.sleep") as pausa:
                cargar_en_control(control,tuple(paths[:1]),verificacion)
            self.assertEqual(verificacion.call_count,3)
            self.assertEqual(pausa.call_count,2)

    def test_rechazo_413_detiene_la_carga(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "descargo.jpg"
            path.write_bytes(b"imagen")
            archivo = Archivo(path, digest(path), "descargo")
            control = MagicMock()
            control.page = self.p
            control.count.return_value = 1
            control.is_enabled.return_value = True
            control.get_attribute.side_effect = lambda key: {
                "type": "file", "multiple": "multiple", "accept": ".jpg"}[key]
            self.p.locator.return_value.inner_text.return_value = (
                "Request Entity Too Large")
            with self.assertRaisesRegex(ValueError, "PORTAL_RECHAZO_CARGA_413"):
                cargar_en_control(control, (archivo,), lambda _: True)
            control.set_input_files.assert_called_once_with([path.resolve()])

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
            "Acta 01-001. Dominio: AA000AA. Descargo pendiente de resolución")
        self.assertEqual(comprobar_resultado(self.p,self.caso),"PRESENTADO")

    def test_rechazo_413_no_se_confunde_con_resultado_presentado(self):
        self.p.locator.return_value.inner_text.return_value = "HTTP 413 Request Entity Too Large"
        with self.assertRaisesRegex(ValueError, "PORTAL_RECHAZO_CARGA_413"):
            comprobar_resultado(self.p, self.caso, timeout_ms=0)
