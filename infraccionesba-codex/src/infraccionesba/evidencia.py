"""Evidencia privada y sin datos de acceso para el flujo de descargo."""
from datetime import datetime, timedelta, timezone
import base64
import html
import hashlib
import json
import os
from pathlib import Path
import re
from decimal import Decimal, InvalidOperation
from uuid import uuid4


def carpeta(base, caso_id, acta):
    referencia = hashlib.sha256(f"{caso_id}\0{acta}".encode("utf8")).hexdigest()[:20]
    ruta = Path(base) / referencia
    ruta.mkdir(parents=True, exist_ok=True)
    if ruta.is_symlink():
        raise ValueError("CARPETA_EVIDENCIA_INVALIDA")
    try:
        os.chmod(ruta, 0o700)
    except OSError:
        pass
    return ruta


def registrar(ruta, etapa, resultado, acta, archivos=(), captura=None, pdf_respaldo=None):
    ruta = Path(ruta)
    if not re.fullmatch(r"[a-z0-9_-]{2,48}", etapa):
        raise ValueError("ETAPA_EVIDENCIA_INVALIDA")
    imagen = ""
    captura_error = None
    if captura is not None:
        imagen = f"{etapa}.png"
        try:
            captura.screenshot(path=str(ruta / imagen), full_page=True)
        except Exception as exc:
            imagen = ""
            captura_error = type(exc).__name__
    manifiesto = ruta / "manifiesto.json"
    if manifiesto.is_symlink():
        raise ValueError("MANIFIESTO_INVALIDO")
    if manifiesto.is_file():
        datos = json.loads(manifiesto.read_text(encoding="utf8"))
        eventos = datos.get("eventos", [])
    else:
        eventos = []
    eventos.append({
        "etapa": etapa,
        "resultado": resultado,
        "acta": acta,
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "captura": imagen or None,
        "captura_error": captura_error,
        "documentos_sha256": [a.sha256 for a in archivos],
        "documentos": [{"rol": a.rol, "archivo": a.ruta.name, "sha256": a.sha256}
                       for a in archivos],
        "pdf_respaldo": pdf_respaldo,
    })
    temporal = manifiesto.with_suffix(".tmp")
    temporal.write_text(json.dumps({"version": 1, "eventos": eventos},
                                   ensure_ascii=True, indent=2), encoding="utf8")
    os.replace(temporal, manifiesto)
    try:
        os.chmod(manifiesto, 0o600)
        if imagen:
            os.chmod(ruta / imagen, 0o600)
    except OSError:
        pass
    return manifiesto


def nombre_pdf_respaldo(caso):
    """Builds a safe, recognizable PDF name from domain, acta, and target total."""
    dominio = re.sub(r"[^A-Z0-9-]+", "_", caso.patente.upper()).strip("_")
    acta = re.sub(r"[^A-Z0-9-]+", "_", caso.actas[0].upper()).strip("_")
    try:
        total = Decimal(caso.deuda_objetivo)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("PDF_NOMBRE_IMPORTE_INVALIDO") from None
    if (not dominio or not acta or not total.is_finite() or total < 0):
        raise ValueError("PDF_NOMBRE_DATOS_INVALIDOS")
    return f"{dominio}_{acta}_{total:.2f}.pdf"


def generar_pdf_respaldo(browser_type, pagina, caso, resultado, ruta, canal="chrome"):
    """Crea un PDF privado de la página verificada para entregar como resultado."""
    if resultado != "PRESENTADO":
        raise ValueError("PDF_REQUIERE_RESULTADO_VERIFICADO")
    ruta = Path(ruta)
    ruta.mkdir(parents=True, exist_ok=True)
    destino = ruta / nombre_pdf_respaldo(caso)
    if destino.is_symlink():
        raise ValueError("PDF_DESTINO_INVALIDO")
    try:
        captura = pagina.screenshot(type="png", full_page=True, timeout=15000)
    except Exception as exc:
        raise ValueError("PDF_CAPTURA_PORTAL_NO_DISPONIBLE") from exc
    if not isinstance(captura, bytes) or not captura.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("PDF_CAPTURA_PORTAL_INVALIDA")
    imagen = base64.b64encode(captura).decode("ascii")
    hora_argentina = timezone(timedelta(hours=-3), "ART")
    fecha = datetime.now(hora_argentina).strftime(
        "%d/%m/%Y %H:%M:%S")
    documento = f"""<!doctype html><html lang="es"><meta charset="utf-8">
<title>Resultado del trámite · InfraccionesBA</title>
<style>@page{{size:A4;margin:14mm}}body{{font:12px Arial,sans-serif;color:#18343c}}
h1{{font-size:19px;margin:0 0 8px}}.notice{{border:1px solid #9b6b00;padding:8px;margin:12px 0}}
dl{{display:grid;grid-template-columns:130px 1fr;gap:6px;margin:12px 0}}
dt{{font-weight:bold}}dd{{margin:0;overflow-wrap:anywhere}}img{{display:block;width:100%;height:auto;
max-height:235mm;object-fit:contain}}small{{color:#52666c}}</style>
<h1>Resultado del trámite · InfraccionesBA</h1>
<div class="notice">PDF guardado desde la página del portal después de verificar el estado.</div>
<dl><dt>Acta</dt><dd>{html.escape(caso.actas[0])}</dd>
<dt>Dominio</dt><dd>{html.escape(caso.patente)}</dd>
<dt>Resultado observado</dt><dd>{html.escape(resultado)}</dd>
<dt>Fecha (Argentina)</dt><dd>{html.escape(fecha)}</dd></dl>
<img alt="Captura de la página del portal" src="data:image/png;base64,{imagen}">
<p><small>La imagen reproduce la pantalla del portal observada al cerrar el trámite.</small></p>
</html>"""
    browser = None
    temporal = ruta / f".respaldo-portal-{uuid4().hex}.tmp"
    try:
        browser = browser_type.launch(channel=canal, headless=True)
        page = browser.new_page()
        page.set_content(documento, wait_until="load")
        datos = page.pdf(format="A4", print_background=True,
                         prefer_css_page_size=True)
        if (not isinstance(datos, bytes) or not datos.startswith(b"%PDF-")
                or b"%%EOF" not in datos[-2048:] or len(datos) > 20_000_000):
            raise ValueError("PDF_RESPALDO_INVALIDO")
        temporal.write_bytes(datos)
        os.replace(temporal, destino)
        try:
            os.chmod(destino, 0o600)
        except OSError:
            pass
        return {"archivo": destino.name, "sha256": hashlib.sha256(datos).hexdigest(),
                "bytes": len(datos), "fecha_argentina": fecha}
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("PDF_GENERACION_FALLIDA") from exc
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        try:
            temporal.unlink(missing_ok=True)
        except OSError:
            pass
