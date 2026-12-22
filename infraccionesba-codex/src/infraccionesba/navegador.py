"""Consulta y preparación opcional de un descargo sin presentación."""
from urllib.parse import urlsplit
import re
import os
from pathlib import Path
from time import sleep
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


def solicitar_confirmacion_operador(acta, accion, entrada=None):
    if accion not in ("CARGAR", "ENVIAR", "CONFIRMAR"):
        raise ValueError("ACCION_CONFIRMACION_INVALIDA")
    frase = f"{accion} {acta}"
    entrada = entrada or input
    instrucciones = {
        "CARGAR": ("Antes de cargar, revisá visualmente el descargo, DNI y cédula, "
                   "su legibilidad y correspondencia con el titular y el dominio. "
                   "Confirmá además que acta, importe y autorización son correctos. "),
        "ENVIAR": "Los documentos requeridos ya están cargados. ",
        "CONFIRMAR": "Revisá el mensaje de confirmación del portal. ",
    }
    try:
        respuesta = entrada(
            f"{instrucciones[accion]}Escribí exactamente '{frase}' para continuar: ")
    except EOFError as exc:
        raise ValueError(f"CONFIRMACION_{accion}_REQUIERE_OPERADOR") from exc
    if respuesta.strip() != frase:
        raise ValueError(f"CONFIRMACION_{accion}_NO_COINCIDE")


def consultar_con_revision_operador(pagina, consultar, entrada=None):
    """Pausa ante el requisito y reanuda solo si el navegador ya avanzó."""
    try:
        return consultar(pagina)
    except ValueError as exc:
        if str(exc) != "PORTAL_REQUIERE_DOMICILIO_VIAL":
            raise
    print("El portal pide constituir el Domicilio Vial Electrónico. "
          "La aplicación no lo registra. Revisá la autorización y el navegador. "
          "Continuá solo después de resolverlo manualmente; Ctrl+C cancela.",
          flush=True)
    entrada = entrada or input
    try:
        entrada("Cuando el navegador ya muestre Mi Web, presioná Enter para verificar: ")
    except EOFError as exc:
        raise ValueError("DOMICILIO_VIAL_REQUIERE_OPERADOR") from exc
    try:
        return consultar(pagina)
    except ValueError as exc:
        if str(exc) == "PORTAL_REQUIERE_DOMICILIO_VIAL":
            raise ValueError("DOMICILIO_VIAL_SIGUE_PENDIENTE") from None
        raise


def abrir(caso=None, iniciar=False, preparar_acta=False, archivos=(), *,
          enviar=False, confirmar_final=False):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise SystemExit("Falta Playwright. Consultá la guía de instalación.")
    canal = os.environ.get("INFRACCIONES_BROWSER_CHANNEL", "chrome").strip().lower()
    if canal not in ("chrome", "msedge"):
        raise SystemExit("INFRACCIONES_BROWSER_CHANNEL debe ser chrome o msedge.")
    headless = os.environ.get("INFRACCIONES_HEADLESS", "0").strip().lower() in (
        "1", "true", "yes", "si")
    with sync_playwright() as motor:
        try:
            navegador = motor.chromium.launch(channel=canal, headless=headless)
        except Error:
            raise SystemExit(f"No se pudo abrir {canal}.")
        try:
            contexto = navegador.new_context(accept_downloads=True)
            pagina = contexto.new_page()
            fase = "INGRESO_PORTAL"
            try:
                ingresar(pagina)
                if caso:
                    fase = "FORMULARIO_RENAPER"
                    completar(pagina, caso, iniciar)
                if caso and iniciar:
                    from .consulta import consultar, informe
                    fase = "CONSULTA_LISTADO"
                    multas = consultar_con_revision_operador(pagina, consultar)
                    ruta = informe(multas, caso)
                    from .store import Store
                    store = Store(Path(os.environ.get("INFRACCIONES_DB", "var/operacion.sqlite")))
                    try:
                        from .consulta import validar_seleccion
                        conciliacion = validar_seleccion(caso, multas)
                        store.guardar_validacion_portal(caso, multas, conciliacion)
                    finally:
                        store.cerrar()
                    print(f"Consulta completa. Actas: {len(multas)}. Informe: {ruta}", flush=True)
                    if preparar_acta:
                        fase = "SELECCION_ACTA"
                        from .descargo import preparar
                        from .evidencia import carpeta, registrar
                        evidencia = carpeta(
                            Path(os.environ.get("INFRACCIONES_EVIDENCE_DIR", "var/evidencia")),
                            caso.id_caso, caso.actas[0])
                        registrar(evidencia, "01_consulta_listado", conciliacion,
                                  caso.actas[0], captura=pagina)
                        evidenciar = lambda etapa, resultado, page: registrar(
                            evidencia, etapa, resultado, caso.actas[0], captura=page)
                        estado = preparar(pagina, caso, multas, archivos, evidenciar)
                        print(estado, flush=True)
                        if enviar:
                            fase = "ADJUNTAR_DOCUMENTOS"
                            from .descargo import adjuntar_archivos
                            from .adjuntos import digest
                            print("REVISIÓN PREVIA A LA CARGA", flush=True)
                            print(f"Acta: {caso.actas[0]} | dominio: {caso.patente} | "
                                  f"causas esperadas: {caso.cantidad_causas_objetivo} | "
                                  f"deuda objetivo: {caso.deuda_objetivo}", flush=True)
                            for archivo in archivos:
                                archivo.verificar()
                                print(f"{archivo.rol}: {archivo.ruta.name} | "
                                      f"{archivo.ruta.stat().st_size} bytes | "
                                      f"SHA-256 {digest(archivo.ruta)}", flush=True)
                            if confirmar_final:
                                from .store import Store
                                comprobacion_store = Store(Path(os.environ.get(
                                    "INFRACCIONES_DB", "var/operacion.sqlite")))
                                disponible = comprobacion_store.puede_reservar(
                                    caso, permitir_reintento_revisar=True)
                                comprobacion_store.cerrar()
                                if not disponible:
                                    raise ValueError("ACTA_YA_REGISTRADA_NO_REENVIAR")
                            solicitar_confirmacion_operador(caso.actas[0], "CARGAR")
                            registrar(evidencia, "04_revision_pre_carga",
                                      "PAQUETE_VERIFICADO_Y_APROBADO", caso.actas[0],
                                      archivos, pagina)
                            adjuntar_archivos(pagina, caso, archivos)
                            registrar(evidencia, "05_adjuntos_cargados", "VERIFICADOS",
                                      caso.actas[0], archivos, pagina)
                            if not confirmar_final:
                                print("ADJUNTOS_VERIFICADOS: no se pulsó el primer botón de "
                                      "confirmación. Revisá descargo, DNI y cédula en el navegador.", flush=True)
                            else:
                                from .descargo import (iniciar_confirmacion,
                                                       aceptar_segunda_confirmacion,
                                                       cancelar_segunda_confirmacion,
                                                       comprobar_resultado)
                                solicitar_confirmacion_operador(caso.actas[0], "ENVIAR")
                                from .domain import Estado
                                from .store import Store
                                store = Store(Path(os.environ.get(
                                    "INFRACCIONES_DB", "var/operacion.sqlite")))
                                reservado = store.reservar(
                                    caso, permitir_reintento_revisar=True)
                                if not reservado:
                                    store.cerrar()
                                    raise ValueError("ACTA_YA_REGISTRADA_NO_REENVIAR")
                                store.marcar(caso, {caso.actas[0]: Estado.ENVIANDO})
                                resultado_verificado = False
                                try:
                                    fase = "PRIMERA_CONFIRMACION"
                                    pendiente = iniciar_confirmacion(pagina)
                                    registrar(evidencia, "06_confirmacion_pendiente",
                                              "SEGUNDA_BARRERA_ABIERTA", caso.actas[0], archivos)
                                    fase = "SEGUNDA_CONFIRMACION"
                                    try:
                                        solicitar_confirmacion_operador(caso.actas[0], "CONFIRMAR")
                                    except ValueError:
                                        cancelar_segunda_confirmacion(pagina, pendiente)
                                        raise
                                    aceptar_segunda_confirmacion(pagina, pendiente)
                                    fase = "VERIFICAR_RESULTADO"
                                    resultado = comprobar_resultado(pagina, caso)
                                    if resultado == "PRESENTADO":
                                        store.marcar(caso, {caso.actas[0]: Estado.PRESENTADO})
                                        resultado_verificado = True
                                    registrar(evidencia, "07_resultado_portal", resultado,
                                              caso.actas[0], archivos, pagina)
                                    if resultado == "PRESENTADO":
                                        try:
                                            from .evidencia import generar_pdf_respaldo
                                            respaldo = generar_pdf_respaldo(
                                                motor.chromium, pagina, caso, resultado,
                                                evidencia, canal)
                                            registrar(evidencia, "08_pdf_respaldo",
                                                      "PDF_RESPALDO_GENERADO", caso.actas[0],
                                                      archivos, pdf_respaldo=respaldo)
                                            print("PRESENTADO | PDF_RESPALDO_GENERADO | "
                                                  f"{evidencia / respaldo['archivo']}",
                                                  flush=True)
                                        except Exception as pdf_error:
                                            codigo_pdf = (str(pdf_error)
                                                if isinstance(pdf_error, ValueError)
                                                else type(pdf_error).__name__)
                                            try:
                                                registrar(evidencia, "08_pdf_respaldo",
                                                          f"PDF_RESPALDO_PENDIENTE:{codigo_pdf}",
                                                          caso.actas[0], archivos, pagina)
                                            except Exception:
                                                pass
                                            print("PRESENTADO | PDF_RESPALDO_PENDIENTE | "
                                                  f"{codigo_pdf} | no reintentar presentación",
                                                  flush=True)
                                    else:
                                        store.marcar(caso, {caso.actas[0]: Estado.REVISAR})
                                        print(resultado, flush=True)
                                except Exception as flujo_error:
                                    if resultado_verificado:
                                        try:
                                            from .evidencia import generar_pdf_respaldo
                                            respaldo = generar_pdf_respaldo(
                                                motor.chromium, pagina, caso, "PRESENTADO",
                                                evidencia, canal)
                                            registrar(evidencia, "08_pdf_respaldo",
                                                      "PDF_RESPALDO_GENERADO", caso.actas[0],
                                                      archivos, pdf_respaldo=respaldo)
                                            print("PRESENTADO | PDF_RESPALDO_GENERADO | "
                                                  f"{evidencia / respaldo['archivo']}",
                                                  flush=True)
                                        except Exception as pdf_error:
                                            codigo_pdf = (str(pdf_error)
                                                if isinstance(pdf_error, ValueError)
                                                else type(pdf_error).__name__)
                                            try:
                                                registrar(evidencia, "08_pdf_respaldo",
                                                          f"PDF_RESPALDO_PENDIENTE:{codigo_pdf}",
                                                          caso.actas[0], archivos, pagina)
                                            except Exception:
                                                pass
                                            print("PRESENTADO | PDF_RESPALDO_PENDIENTE | "
                                                  f"{codigo_pdf} | no reintentar presentación",
                                                  flush=True)
                                    else:
                                        store.marcar(caso, {caso.actas[0]: Estado.REVISAR})
                                        registrar(evidencia, "07_error_flujo", "REVISAR",
                                                  caso.actas[0], archivos)
                                        raise
                                finally:
                                    store.cerrar()
                    else:
                        contexto.new_page().goto(ruta.resolve().as_uri())
                else:
                    print(f"Revisá RENAPER en {canal}. Cerrá la ventana al terminar.", flush=True)
            except Exception as exc:
                codigo = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                print(f"Flujo detenido en {fase} ({codigo}). Revisá {canal} antes de repetir.",
                      flush=True)
                if caso and caso.actas:
                    try:
                        from .evidencia import carpeta, registrar
                        destino = carpeta(
                            Path(os.environ.get("INFRACCIONES_EVIDENCE_DIR", "var/evidencia")),
                            caso.id_caso, caso.actas[0])
                        registrar(destino, "99_diagnostico", f"{fase}:{codigo}",
                                  caso.actas[0], captura=pagina)
                    except (Error, OSError, ValueError):
                        pass
            while navegador.is_connected() and contexto.pages:
                sleep(0.5)
        finally:
            navegador.close()
