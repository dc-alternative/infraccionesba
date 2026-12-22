"""Consulta y preparación opcional de un descargo sin presentación."""
from urllib.parse import urlsplit
import re
import os
from pathlib import Path
from .excel import leer_casos

INICIO = "https://infraccionesba.gba.gob.ar/"


def validar_origen(url, dominio):
    origen = urlsplit(url)
    if origen.scheme != "https" or origen.netloc != dominio:
        raise ValueError("ORIGEN_INESPERADO")


def ingresar(pagina):
    pagina.set_default_timeout(20000)
    pagina.goto(INICIO, wait_until="domcontentloaded")
    validar_origen(pagina.url, "infraccionesba.gba.gob.ar")
    destino = pagina.locator("#mi-web a").evaluate("a => a.href")
    if destino != INICIO + "rest/redirect-sso":
        raise ValueError("ENLACE_MI_WEB_CAMBIO")
    pagina.goto(destino, wait_until="domcontentloaded")
    validar_origen(pagina.url, "sso.gba.gob.ar")
    pagina.get_by_text("Web del Infractor", exact=False).first.wait_for()
    pagina.get_by_alt_text("RENAPER", exact=True).click()
    pagina.wait_for_url("https://sso-renaper.gba.gob.ar/**", wait_until="domcontentloaded")
    validar_origen(pagina.url, "sso-renaper.gba.gob.ar")
    pagina.locator("input:visible").first.wait_for()


OPCIONES = {"F": "Femenino", "M": "Masculino", "X": "No Binario"}


def seleccionar_acceso(archivo, identificador):
    casos = leer_casos(archivo)
    caso = next((c for c in casos if c.id_caso == identificador.strip()), None)
    if not caso or not caso.id_caso:
        raise ValueError("CASO_NO_ENCONTRADO")
    if not caso.autorizado:
        raise ValueError("SIN_AUTORIZACION")
    if (not re.fullmatch(r"[0-9]{7,8}", caso.dni)
            or not re.fullmatch(r"[0-9]{11}", caso.numero_tramite)
            or not int(caso.dni) or not int(caso.numero_tramite)):
        raise ValueError("DOCUMENTO_FORMATO")
    if caso.sexo.upper() not in OPCIONES:
        raise ValueError("SEXO_INVALIDO")
    return caso


def completar(pagina, caso, iniciar=False):
    dominio = "sso-renaper.gba.gob.ar"
    validar_origen(pagina.url, dominio)
    dni = pagina.locator("#dni")
    tramite = pagina.locator("#nroTramite")
    dni.fill(caso.dni)
    pagina.get_by_role("button", name=OPCIONES[caso.sexo.upper()], exact=True).click()
    validar_origen(pagina.url, dominio)
    tramite.fill(caso.numero_tramite)
    if (dni.input_value() != caso.dni or tramite.input_value() != caso.numero_tramite
            or pagina.locator("#sexo").input_value().upper() != caso.sexo.upper()):
        raise ValueError("FORMULARIO_NO_COINCIDE")
    if iniciar:
        validar_origen(pagina.url, dominio)
        pagina.locator('button[type="submit"]:enabled').click(timeout=4000)


def abrir(caso=None, iniciar=False, preparar_acta=False, archivos=()):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise SystemExit("Falta Playwright. Consultá la guía de instalación.")
    with sync_playwright() as motor:
        try:
            navegador = motor.chromium.launch(channel="msedge", headless=False)
        except Error:
            raise SystemExit("No se pudo abrir Microsoft Edge.")
        try:
            contexto = navegador.new_context(accept_downloads=False)
            pagina = contexto.new_page()
            try:
                ingresar(pagina)
                if caso:
                    completar(pagina, caso, iniciar)
                if caso and iniciar:
                    from .consulta import consultar, informe
                    multas = consultar(pagina)
                    ruta = informe(multas, caso)
                    from .store import Store
                    store = Store(Path(os.environ.get("INFRACCIONES_DB", "var/operacion.sqlite")))
                    try:
                        from .consulta import validar_seleccion
                        store.guardar_validacion_portal(
                            caso, multas, validar_seleccion(caso, multas))
                    finally:
                        store.cerrar()
                    print(f"Consulta completa. Actas: {len(multas)}. Informe: {ruta}", flush=True)
                    if preparar_acta:
                        from .descargo import preparar
                        estado = preparar(pagina, caso, multas, archivos)
                        print(estado, flush=True)
                    else:
                        contexto.new_page().goto(ruta.resolve().as_uri())
                else:
                    print("Revisá RENAPER en Edge. Cerrá la ventana al terminar.", flush=True)
            except (Error, ValueError):
                print("Flujo detenido. Revisá la selección en Edge antes de repetir.", flush=True)
            while navegador.is_connected() and contexto.pages:
                try:
                    contexto.pages[0].wait_for_timeout(500)
                except Error:
                    break
        finally:
            navegador.close()
