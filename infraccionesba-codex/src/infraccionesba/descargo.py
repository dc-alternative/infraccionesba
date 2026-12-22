"""Selección, carga y confirmación protegida de una única acta."""
import re
from time import sleep
import unicodedata
from urllib.parse import urlsplit
from .domain import FORMATOS_ROLES_ADJUNTOS, roles_para_cantidad_adjuntos


def verificar(pagina):
    url = urlsplit(pagina.url)
    if (url.scheme, url.netloc, url.path.rstrip("/")) != (
            "https", "infraccionesba.gba.gob.ar", "/mi-web"):
        raise ValueError("ORIGEN_INESPERADO")


def objetivo(caso, multas):
    if not caso.autorizado or len(caso.actas) != 1 or not caso.patente:
        raise ValueError("SELECCION_INVALIDA")
    acta = caso.actas[0]
    coincidencias = [m for m in multas if m.acta == acta]
    if len(coincidencias) != 1 or coincidencias[0].dominio.upper() != caso.patente.upper():
        raise ValueError("ACTA_O_DOMINIO_INVALIDO")
    return acta


def pestana(pagina, cantidad):
    return pagina.get_by_text(re.compile(rf"^\s*Descargos\s*\(\s*{cantidad}\s*\)\s*$", re.I))


def _accion_descargo_habilitada(pagina, caso, multas):
    acta = objetivo(caso, multas)
    verificar(pagina)
    pestana(pagina, 0).wait_for(timeout=3000)
    fila = pagina.locator(".inf-head:visible").filter(
        has=pagina.get_by_text(acta, exact=True))
    if fila.count() != 1 or not re.search(
            rf"Dominio:\s*{re.escape(caso.patente)}\b", fila.inner_text(), re.I):
        raise ValueError("FILA_INVALIDA")
    enlace = fila.locator('a[title="Agregar a descargos"]:visible:not(.disabled):not([aria-disabled="true"]):not([disabled])')
    if enlace.count() != 1 or not enlace.is_enabled():
        raise ValueError("ACCION_NO_HABILITADA")
    return enlace


def verificar_elegibilidad(pagina, caso, multas):
    """Comprueba acta/dominio y acción activa sin alterar la selección del portal."""
    _accion_descargo_habilitada(pagina, caso, multas)
    return "DESCARGO_HABILITADO"


def agregar(pagina, caso, multas):
    _accion_descargo_habilitada(pagina, caso, multas).click(timeout=4000)


def seleccionar_o_reutilizar(pagina, caso, multas):
    """No duplica una selección exacta que quedó pendiente en Descargos."""
    verificar(pagina)
    seleccion = pestana(pagina, 1)
    if seleccion.count() == 1:
        seleccion.click(timeout=5000)
        return "SELECCION_REUTILIZADA"
    if pestana(pagina, 0).count() != 1:
        raise ValueError("ESTADO_DESCARGOS_AMBIGUO")
    agregar(pagina, caso, multas)
    seleccion.wait_for(timeout=5000)
    seleccion.click(timeout=5000)
    return "SELECCION_NUEVA"


def retirar_seleccion_pendiente(pagina, caso):
    """Quita solo la acta exacta del borrador Descargos, sin confirmar el trámite."""
    verificar(pagina)
    tab = pestana(pagina, 1)
    if tab.count() != 1:
        if pestana(pagina, 0).count() == 1:
            return "SIN_SELECCION_PENDIENTE"
        raise ValueError("ESTADO_DESCARGOS_AMBIGUO")
    tab.click(timeout=5000)
    panel = pagina.locator(".tab-pane.active:visible")
    filas = panel.locator(".inf-head:visible").filter(
        has=pagina.get_by_text(caso.actas[0], exact=True))
    if (filas.count() != 1 or not re.search(
            rf"Dominio:\s*{re.escape(caso.patente)}\b", filas.inner_text(), re.I)):
        raise ValueError("ACTA_BORRADOR_NO_COINCIDE")
    boton = filas.get_by_text("ELIMINAR", exact=True)
    if boton.count() != 1 or not boton.is_enabled():
        raise ValueError("RETIRAR_ACTA_NO_DISPONIBLE")
    boton.click(timeout=4000)
    pestana(pagina, 0).wait_for(timeout=5000)
    restante = pagina.locator(".tab-pane.active:visible .inf-head:visible").filter(
        has=pagina.get_by_text(caso.actas[0], exact=True))
    if restante.count():
        raise ValueError("ACTA_BORRADOR_SIGUE_SELECCIONADA")
    return "SELECCION_PENDIENTE_RETIRADA"


def comprobar_apartado(pagina, caso, multas):
    verificar(pagina)
    acta = objetivo(caso, multas)
    pestana(pagina, 1).wait_for(timeout=5000)
    panel = pagina.locator(".tab-pane.active:visible")
    panel.locator("button:visible").filter(has_text=re.compile(r"^\s*Ingresar descargo\s*$", re.I)).wait_for(timeout=5000)
    filas = panel.locator(".inf-head:visible")
    if (filas.count() != 1 or filas.get_by_text(acta, exact=True).count() != 1
            or not re.search(rf"Dominio:\s*{re.escape(caso.patente)}\b", filas.inner_text(), re.I)):
        raise ValueError("SELECCION_FINAL_INVALIDA")
    aviso = pagina.locator(".modal:visible")
    if aviso.count():
        return "REVISAR_ADVERTENCIA"
    return "REVISAR_SELECCION"


def texto_advierte_perdida_beneficio(texto):
    normalizado = unicodedata.normalize("NFKD", texto).casefold()
    sin_marcas = "".join(c for c in normalizado if not unicodedata.combining(c))
    return all(palabra in sin_marcas for palabra in (
        "rechazado", "perdera el beneficio", "pago voluntario"))


def texto_normalizado(texto):
    normalizado = unicodedata.normalize("NFKD", texto).casefold()
    return "".join(c for c in normalizado if not unicodedata.combining(c))


def comprobar_error_carga(pagina):
    """Detecta los rechazos de tamaño observados antes de seguir el envío."""
    texto_visible = pagina.locator("body").inner_text()
    if not isinstance(texto_visible, str):
        return
    texto = texto_normalizado(texto_visible)
    if "request entity too large" in texto or re.search(r"\b413\b", texto):
        raise ValueError("PORTAL_RECHAZO_CARGA_413")
    if "no puede agregar documentos de mas de 500kb" in texto:
        raise ValueError("PORTAL_RECHAZO_DOCUMENTO_MAYOR_500KB")


def aceptar_advertencia_pago_voluntario(pagina):
    verificar(pagina)
    modal = pagina.locator(".modal:visible")
    if modal.count() != 1 or not texto_advierte_perdida_beneficio(modal.inner_text()):
        raise ValueError("ADVERTENCIA_PAGO_VOLUNTARIO_NO_CONFIRMADA")
    boton = modal.get_by_role("button", name=re.compile(r"^\s*ACEPTAR\s*$", re.I))
    if boton.count() != 1 or not boton.is_enabled():
        raise ValueError("ACEPTAR_ADVERTENCIA_NO_DISPONIBLE")
    boton.click(timeout=4000)
    modal.wait_for(state="hidden", timeout=5000)


def resolver_advertencia_pago_voluntario(pagina, caso, evidenciar=None):
    modal = pagina.locator(".modal:visible")
    if not modal.count():
        # The portal can render this warning just after the case list loads.
        # Wait longer than the covered tab's click timeout so we don't click
        # through a modal that appeared during navigation.
        try:
            modal.wait_for(state="visible", timeout=6000)
        except Exception:
            if not modal.count():
                return False
            raise
    if modal.count() != 1 or not texto_advierte_perdida_beneficio(modal.inner_text()):
        raise ValueError("ADVERTENCIA_PORTAL_DESCONOCIDA")
    if not caso.autorizado:
        raise ValueError("SIN_AUTORIZACION")
    if evidenciar:
        evidenciar("03_advertencia_pago", "PERDIDA_BENEFICIO_PAGO_VOLUNTARIO", pagina)
    # This exact warning is a documented step in the authorized descargo flow.
    # Unknown dialogs still stop before any click.
    aceptar_advertencia_pago_voluntario(pagina)
    return True


def seleccionar_motivo(pagina, caso):
    verificar(pagina)
    motivos = {"DESCARGO_GENERICO": "Genérico"}
    etiqueta = motivos.get(caso.motivo)
    if not etiqueta:
        raise ValueError("MOTIVO_NO_MAPEADO")
    controles = pagina.locator("select:visible")
    if controles.count() != 1:
        raise ValueError("MOTIVO_PORTAL_AMBIGUO")
    control = controles.first
    opciones = control.evaluate(
        "el => Array.from(el.options).map(o => ({text:o.textContent.trim(),"
        "value:o.value,disabled:o.disabled}))")
    coincidencias = [o for o in opciones
                     if o["text"] == etiqueta and not o["disabled"] and o["value"]]
    if len(coincidencias) != 1:
        raise ValueError("MOTIVO_PORTAL_NO_DISPONIBLE")
    valor = coincidencias[0]["value"]
    control.select_option(value=valor)
    if control.input_value() != valor:
        raise ValueError("MOTIVO_PORTAL_NO_SELECCIONADO")
    return etiqueta


def preparar(pagina, caso, multas, archivos=(), evidenciar=None):
    roles_esperados = caso.roles_adjuntos or roles_para_cantidad_adjuntos(len(caso.adjuntos))
    if (not caso.causas_esperadas_portal or not caso.deuda_objetivo
            or not caso.cantidad_causas_objetivo
            or roles_esperados not in FORMATOS_ROLES_ADJUNTOS):
        raise ValueError("DATOS_PRODUCCION_INCOMPLETOS")
    if len(caso.actas) != 1:
        raise ValueError("PREPARACION_ADMITE_UNA_ACTA")
    from .consulta import validar_seleccion
    if not validar_seleccion(caso, multas).startswith("Coinciden"):
        raise ValueError("SELECCION_EXCEL_NO_COINCIDE")
    if not archivos:
        raise ValueError("ADJUNTOS_NO_PREPARADOS")
    for archivo in archivos:
        archivo.verificar()
    # A warning can already be open when Mi Web loads a pending Descargos draft.
    # Resolve only this exact, operator-approved portal warning before interacting
    # with controls it would otherwise cover.
    resolver_advertencia_pago_voluntario(pagina, caso, evidenciar)
    seleccionar_o_reutilizar(pagina, caso, multas)
    # The warning may be raised by the portal after the selected acta is shown.
    # Resolve it before clicking the covered "Ingresar descargo" control.
    resolver_advertencia_pago_voluntario(pagina, caso, evidenciar)
    resultado = comprobar_apartado(pagina, caso, multas)
    if resultado == "REVISAR_ADVERTENCIA":
        resolver_advertencia_pago_voluntario(pagina, caso, evidenciar)
        resultado = comprobar_apartado(pagina, caso, multas)
        if resultado == "REVISAR_ADVERTENCIA":
            raise ValueError("ADVERTENCIA_PORTAL_REQUIERE_REVISION")
    if evidenciar:
        evidenciar("02_acta_seleccionada", resultado, pagina)
    panel = pagina.locator(".tab-pane.active:visible")
    boton = panel.locator("button:visible").filter(
        has_text=re.compile(r"^\s*Ingresar descargo\s*$", re.I))
    if boton.count() != 1 or not boton.is_enabled():
        raise ValueError("INGRESAR_DESCARGO_NO_DISPONIBLE")
    boton.click(timeout=5000)
    resolver_advertencia_pago_voluntario(pagina, caso, evidenciar)
    controles = pagina.locator('input[type="file"]')
    controles.first.wait_for(state="attached", timeout=5000)
    seleccionar_motivo(pagina, caso)
    if evidenciar:
        evidenciar("03_descargo_abierto", "FORMULARIO_ABIERTO", pagina)
    return "FORMULARIO_DESCARGO_ABIERTO"


def cargar_en_control(control, archivos, verificar_carga):
    """Adjunta el paquete completo a un control múltiple y verifica sus nombres."""
    verificar(control.page)
    if not callable(verificar_carga):
        raise ValueError("FALTA_VERIFICACION")
    if not archivos or control.count() != 1 or not control.is_enabled():
        raise ValueError("CONTROL_NO_DISPONIBLE")
    if control.get_attribute("type") != "file":
        raise ValueError("CONTROL_INVALIDO")
    if len(archivos) > 1 and control.get_attribute("multiple") is None:
        raise ValueError("REVISAR_CARGA_MULTIPLE")
    aceptados = {v.strip().lower() for v in (control.get_attribute("accept") or "").split(",")}
    for archivo in archivos:
        archivo.verificar()
        extension = archivo.ruta.suffix.lower()
        tipos = {".pdf": {"application/pdf"}, ".jpg": {"image/jpeg", "image/*"},
                 ".jpeg": {"image/jpeg", "image/*"}}
        if extension not in tipos or not aceptados.intersection(tipos[extension] | {extension}):
            raise ValueError("FORMATO_NO_CONFIRMADO")
    verificar(control.page)
    control.set_input_files([archivo.ruta.resolve() for archivo in archivos])
    for intento in range(25):
        try:
            comprobar_error_carga(control.page)
            if verificar_carga(archivos) is True:
                return
        except ValueError:
            raise
        except Exception:
            if intento == 24:
                raise ValueError("CARGA_NO_VERIFICADA") from None
        sleep(0.2)
    raise ValueError("CARGA_NO_VERIFICADA")


def adjuntar_archivos(pagina, caso, archivos):
    verificar(pagina)
    roles_esperados = caso.roles_adjuntos or roles_para_cantidad_adjuntos(len(caso.adjuntos))
    if not archivos or not roles_esperados:
        raise ValueError("PAQUETE_DOCUMENTAL_INVALIDO")
    roles = [getattr(archivo, "rol", "") for archivo in archivos]
    secuencia = tuple(rol for indice, rol in enumerate(roles)
                      if indice == 0 or rol != roles[indice - 1])
    if secuencia != tuple(roles_esperados):
        raise ValueError("ROLES_ADJUNTOS_INVALIDOS")
    controles = pagina.locator('input[type="file"]')
    if controles.count() != 1:
        raise ValueError("CONTROL_ADJUNTOS_AMBIGUO")
    control = controles.first

    esperados = []

    def verificar_nombres(elegidos):
        comprobar_error_carga(pagina)
        esperados.extend(archivo.ruta.name for archivo in elegidos
                         if archivo.ruta.name not in esperados)
        texto = pagina.locator("body").inner_text()
        return all(nombre in texto for nombre in esperados)

    cargar_en_control(control, archivos, verificar_nombres)
    comprobar_error_carga(pagina)
    texto = pagina.locator("body").inner_text()
    if len(esperados) != len(archivos) or not all(nombre in texto for nombre in esperados):
        raise ValueError("PAQUETE_ADJUNTOS_INCOMPLETO")


def iniciar_confirmacion(pagina):
    """Pulsa una vez el botón de envío y retiene la segunda barrera."""
    verificar(pagina)
    botones = pagina.get_by_role("button", name=re.compile(r"^\s*Enviar descargo\s*$", re.I))
    comprobar_error_carga(pagina)
    if botones.count() != 1 or not botones.is_enabled():
        raise ValueError("BOTON_ENVIO_NO_DISPONIBLE")
    pendientes = []

    def retener(dialogo):
        pendientes.append(dialogo)

    pagina.on("dialog", retener)
    botones.click(no_wait_after=True)
    comprobar_error_carga(pagina)
    if pendientes:
        dialogo = pendientes[0]
        if dialogo.type != "confirm":
            raise ValueError("SEGUNDA_BARRERA_NO_ES_CONFIRMACION")
        return {"tipo": "dialog", "objeto": dialogo, "handler": retener,
                "mensaje": dialogo.message}
    modal = pagina.locator(".modal:visible")
    try:
        modal.wait_for(state="visible", timeout=2000)
    except Exception:
        raise ValueError("SEGUNDA_CONFIRMACION_NO_DETECTADA") from None
    if modal.count() == 1:
        mensaje = modal.inner_text()
        if not re.search(r"descargo|enviar|presentar", mensaje, re.I):
            raise ValueError("TEXTO_CONFIRMACION_INESPERADO")
        return {"tipo": "modal", "objeto": modal, "mensaje": mensaje}
    raise ValueError("SEGUNDA_CONFIRMACION_NO_DETECTADA")


def cancelar_segunda_confirmacion(pagina, pendiente):
    """Cierra la barrera pendiente sin enviar si el operador no autoriza."""
    verificar(pagina)
    if pendiente["tipo"] == "dialog":
        pendiente["objeto"].dismiss()
        pagina.remove_listener("dialog", pendiente["handler"])
        return
    modal = pendiente["objeto"]
    botones = modal.get_by_role(
        "button", name=re.compile(r"^\s*(Cancelar|Volver)\s*$", re.I))
    if botones.count() != 1 or not botones.is_enabled():
        raise ValueError("CANCELAR_SEGUNDA_CONFIRMACION_NO_DISPONIBLE")
    botones.click()


def aceptar_segunda_confirmacion(pagina, pendiente):
    """Acepta solo la confirmación de descargo que quedó retenida."""
    verificar(pagina)
    if pendiente["tipo"] == "dialog":
        dialogo = pendiente["objeto"]
        mensaje = unicodedata.normalize("NFKD", pendiente["mensaje"]).casefold()
        if not any(palabra in mensaje for palabra in ("descargo", "enviar", "presentar")):
            raise ValueError("TEXTO_CONFIRMACION_INESPERADO")
        dialogo.accept()
        pagina.remove_listener("dialog", pendiente["handler"])
        return
    modal = pendiente["objeto"]
    botones = modal.get_by_role(
        "button", name=re.compile(r"^\s*(Aceptar|Confirmar)\s*$", re.I))
    if botones.count() != 1 or not botones.is_enabled():
        raise ValueError("BOTON_SEGUNDA_CONFIRMACION_NO_DISPONIBLE")
    botones.click()


def comprobar_resultado(pagina, caso, timeout_ms=12000):
    """Nunca declara presentado si el portal no muestra acta y acuse compatibles."""
    verificar(pagina)
    pagina.wait_for_timeout(timeout_ms)
    comprobar_error_carga(pagina)
    modal = pagina.locator(".modal:visible")
    if modal.count() == 1:
        acuse = texto_normalizado(modal.inner_text())
        if "su descargo fue debidamente presentado" in acuse:
            return "PRESENTADO"
    filas = pagina.locator(".inf-head:visible").filter(
        has=pagina.get_by_text(caso.actas[0], exact=True))
    if filas.count() != 1:
        return "REVISAR_RESULTADO_NO_VERIFICADO"
    texto_fila = filas.inner_text()
    if not re.search(rf"\bDominio:\s*{re.escape(caso.patente)}\b",
                     texto_fila, re.I):
        return "REVISAR_RESULTADO_NO_VERIFICADO"
    estado = texto_normalizado(texto_fila)
    estados_positivos_observados = (
        "descargo pendiente de resolucion",
        "descargo presentado",
        "descargo registrado",
    )
    return ("PRESENTADO" if any(positivo in estado
                                 for positivo in estados_positivos_observados)
            else "REVISAR_RESULTADO_NO_VERIFICADO")
