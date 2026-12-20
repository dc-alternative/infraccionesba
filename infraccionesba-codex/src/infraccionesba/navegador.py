"""Acceso interactivo al portal público, sin leer la sesión privada."""
from urllib.parse import urlsplit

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


def abrir():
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
                print("RENAPER seleccionado. Continuá en el navegador. Cerralo al terminar.", flush=True)
            except (Error, ValueError):
                print("Navegación detenida. Revisá la página y su dominio manualmente.", flush=True)
            while navegador.is_connected() and contexto.pages:
                try:
                    contexto.pages[0].wait_for_timeout(500)
                except Error:
                    break
        finally:
            navegador.close()
