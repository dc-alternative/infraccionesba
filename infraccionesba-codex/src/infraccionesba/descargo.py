"""Preparación de una única acta sin presentar."""
import re
from urllib.parse import urlsplit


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


def agregar(pagina, caso, multas):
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
    enlace.click(timeout=4000)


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


def preparar(pagina, caso, multas, archivos=()):
    if (not caso.causas_esperadas_portal or not caso.deuda_objetivo
            or not caso.cantidad_causas_objetivo or len(caso.adjuntos) != 3):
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
    agregar(pagina, caso, multas)
    verificar(pagina)
    pestana(pagina, 1).click(timeout=5000)
    return comprobar_apartado(pagina, caso, multas)


def cargar_en_control(control, archivos, verificar_carga):
    """Adaptador pendiente de conectar al formulario verificado tras la advertencia."""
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
    control.set_input_files([a.ruta.resolve() for a in archivos])
    if verificar_carga(archivos) is not True:
        raise ValueError("CARGA_NO_VERIFICADA")
