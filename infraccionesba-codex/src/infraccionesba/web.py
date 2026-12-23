"""Panel local de seguimiento sobre los estados persistidos."""
import html
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi import Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import HTMLResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi import Query
import secrets
from contextlib import closing
from .programacion import ProgramadorDrive, horario_configurado, ultima_ejecucion


@asynccontextmanager
async def lifespan(_app):
    hora = horario_configurado(os.environ.get("DRIVE_SYNC_AT", ""))
    programador = ProgramadorDrive(DB, DB.parent / "inbox", hora)
    programador.iniciar()
    try:
        yield
    finally:
        programador.cerrar()

app = FastAPI(title="Torre de Control · InfraccionesBA", lifespan=lifespan)
DB = Path(os.environ.get("INFRACCIONES_DB", "var/operacion.sqlite"))
EVIDENCE_DIR = Path(os.environ.get("INFRACCIONES_EVIDENCE_DIR", "var/evidencia"))
STATIC_DIR = Path(__file__).with_name("static")
app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")
security = HTTPBasic()


def autenticar(credenciales: HTTPBasicCredentials = Depends(security)):
    usuario = os.environ.get("WEB_USER", "")
    clave = os.environ.get("WEB_PASSWORD", "")
    if (not usuario or not clave or
            not secrets.compare_digest(credenciales.username, usuario) or
            not secrets.compare_digest(credenciales.password, clave)):
        raise HTTPException(status_code=401, detail="Acceso no autorizado",
                            headers={"WWW-Authenticate": "Basic"})


def registros():
    if not DB.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            columnas = {r[1] for r in con.execute("PRAGMA table_info(actas)")}
            if not {"acta", "caso", "estado", "actualizado"}.issubset(columnas):
                return []
            return [dict(r) for r in con.execute(
                "SELECT acta, caso, estado, actualizado FROM actas ORDER BY actualizado DESC")]
    except sqlite3.Error:
        return []


def transiciones():
    if not DB.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True)) as con:
            existe = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='historial'"
            ).fetchone()
            if not existe:
                return []
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(
                "SELECT acta,caso,estado,fecha FROM historial ORDER BY id")]
    except sqlite3.Error:
        return []


def validaciones_portal():
    if not DB.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True)) as con:
            existe = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='validaciones_portal'"
            ).fetchone()
            if not existe:
                return []
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(
                "SELECT caso,estado,mensaje,dominio_esperado,causas_esperadas,"
                "causas_observadas,deuda_esperada,deuda_observada,actas_esperadas,"
                "actas_observadas,actualizado FROM validaciones_portal ORDER BY actualizado DESC")]
    except sqlite3.Error:
        return []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/actas", dependencies=[Depends(autenticar)])
def api_actas():
    return {"items": registros()}


@app.post("/api/drive/sync", dependencies=[Depends(autenticar)])
def api_sincronizar_drive():
    from .sincronizacion import sincronizar_y_importar
    try:
        return sincronizar_y_importar(DB, DB.parent / "inbox")
    except (ValueError, KeyError, OSError, RuntimeError):
        raise HTTPException(status_code=503, detail="Sincronización Drive no disponible") from None


@app.get("/api/programacion", dependencies=[Depends(autenticar)])
def api_programacion():
    return {"sincronizacion_drive": horario_configurado(
                os.environ.get("DRIVE_SYNC_AT", "")),
            "zona": "America/Argentina/Buenos_Aires",
            "ultima_ejecucion": ultima_ejecucion(DB)}


@app.get("/api/drive/files", dependencies=[Depends(autenticar)])
def api_archivos_drive():
    if not DB.exists():
        return {"items": []}
    try:
        with closing(sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            existe = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='drive_files'"
            ).fetchone()
            if not existe:
                return {"items": []}
            return {"items": [dict(r) for r in con.execute(
                "SELECT file_id,name,modified,actualizado FROM drive_files "
                "ORDER BY actualizado DESC")]}
    except sqlite3.Error:
        return {"items": []}


@app.get("/api/cola", dependencies=[Depends(autenticar)])
def api_cola():
    from .cola import listar
    return {"items": listar(DB)}


def agrupar_casos(trabajos, operaciones, historial=(), conciliaciones=()):
    agrupados = {}
    por_clave = {}
    for fila in trabajos:
        clave = (fila["caso"], fila["acta"])
        item = {
            "acta": fila["acta"], "estado_cola": fila["estado"],
            "estado_portal": "NO_INICIADO", "estado": fila["estado"],
            "codigo": fila["codigo"], "fuente_drive": fila["fuente"] != "LOCAL",
            "actualizado": fila["actualizado"], "historial": [],
        }
        por_clave[clave] = item
        agrupados.setdefault(fila["caso"], {"id_caso": fila["caso"],
            "dominio": fila["patente"], "actas": [], "fuentes_drive": set(),
            "deuda_objetivo": fila.get("deuda_objetivo", ""),
            "causas_esperadas_portal": fila.get("causas_esperadas_portal", ""),
            "cantidad_causas_objetivo": fila.get("cantidad_causas_objetivo", ""),
            "adjuntos_count": fila.get("adjuntos_count", 0)})["actas"].append(item)
        if fila["fuente"] != "LOCAL":
            agrupados[fila["caso"]]["fuentes_drive"].add(fila["fuente"])
    for fila in operaciones:
        clave = (fila["caso"], fila["acta"])
        item = por_clave.get(clave)
        if item is None:
            item = {"acta": fila["acta"], "estado_cola": "SIN_REGISTRO",
                    "estado_portal": fila["estado"], "estado": fila["estado"],
                    "codigo": "", "fuente_drive": False,
                    "actualizado": fila["actualizado"], "historial": []}
            por_clave[clave] = item
            agrupados.setdefault(fila["caso"], {"id_caso": fila["caso"],
                "dominio": "", "actas": [], "fuentes_drive": set(),
                "deuda_objetivo": "", "causas_esperadas_portal": "",
                "cantidad_causas_objetivo": "", "adjuntos_count": 0})["actas"].append(item)
        else:
            item["estado_portal"] = fila["estado"]
            item["estado"] = fila["estado"]
            item["actualizado"] = fila["actualizado"] or item["actualizado"]
            if fila["estado"] == "PRESENTADO":
                item["estado_cola"] = "COMPLETADO"
    for transicion in historial:
        item = por_clave.get((transicion["caso"], transicion["acta"]))
        if item is not None:
            item["historial"].append({"estado": transicion["estado"],
                                      "fecha": transicion["fecha"]})
    validacion_por_caso = {x["caso"]: x for x in conciliaciones}
    resultado = []
    for caso in agrupados.values():
        estados = [item["estado"] for item in caso["actas"]]
        if estados and all(estado == "PRESENTADO" for estado in estados):
            estado = "PRESENTADO"
        elif "BLOQUEADO" in estados:
            estado = "BLOQUEADO"
        elif "REVISAR" in estados or "PRESENTADO" in estados:
            estado = "REVISAR"
        elif "ENVIANDO" in estados:
            estado = "ENVIANDO"
        elif "PROCESANDO" in estados:
            estado = "PROCESANDO"
        elif estados and all(estado == "PENDIENTE" for estado in estados):
            estado = "PENDIENTE"
        else:
            estado = "SIN_INICIAR"
        actualizados = [x["actualizado"] for x in caso["actas"] if x["actualizado"]]
        caso["actas"].sort(key=lambda x: x["acta"])
        caso["estado"] = estado
        caso["cantidad_actas"] = len(caso["actas"])
        caso["fuentes_drive"] = len(caso["fuentes_drive"])
        caso["actualizado"] = max(actualizados, default="")
        validaciones = [item["estado_cola"] for item in caso["actas"]]
        if all(valor == "SIN_REGISTRO" for valor in validaciones):
            fase_excel = "SIN_REGISTRO"
        elif "BLOQUEADO" in validaciones:
            fase_excel = "BLOQUEADO"
        else:
            fase_excel = "VALIDADO"
        portales = [item["estado_portal"] for item in caso["actas"]]
        if all(valor == "NO_INICIADO" for valor in portales):
            fase_portal = "NO_INICIADO"
        elif len(set(portales)) == 1:
            fase_portal = portales[0]
        else:
            fase_portal = "REVISAR_ESTADOS_PARCIALES"
        if estados and all(estado == "PRESENTADO" for estado in estados):
            fase_adjuntos = "CARGADOS"
        elif "PRESENTADO" in estados:
            fase_adjuntos = "PARCIAL"
        else:
            fase_adjuntos = "PENDIENTE_INTEGRACION"
        caso["fase_adjuntos"] = fase_adjuntos
        caso["fases"] = [
            {"nombre": "Excel y validación", "estado": fase_excel},
            {"nombre": "Adjuntos", "estado": fase_adjuntos},
            {"nombre": "Portal", "estado": fase_portal},
            {"nombre": "Evidencia", "estado": "NO_REGISTRADA"},
        ]
        caso["validacion_portal"] = validacion_por_caso.get(caso["id_caso"])
        if caso["validacion_portal"]:
            validacion = caso["validacion_portal"]
            estado_operativo = caso["estado"]
            if validacion["estado"] != "COINCIDE" or estado_operativo in (
                    "REVISAR", "BLOQUEADO"):
                caso["estado"] = "REVISAR" if estado_operativo != "BLOQUEADO" else "BLOQUEADO"
            elif estado_operativo not in ("PRESENTADO", "ENVIANDO", "PROCESANDO"):
                caso["estado"] = "PREVALIDADO"
            caso["actualizado"] = max(caso["actualizado"], validacion["actualizado"])
            caso["fases"][2]["estado"] = (
                "REVISAR" if validacion["estado"] != "COINCIDE" or
                caso["estado"] in ("REVISAR", "BLOQUEADO") else
                caso["estado"] if caso["estado"] in (
                    "PRESENTADO", "ENVIANDO", "PROCESANDO") else "VALIDADO")
        resultado.append(caso)
    return sorted(resultado, key=lambda c: (c["actualizado"], c["id_caso"]), reverse=True)


def casos_seguimiento():
    from .cola import listar
    casos = agrupar_casos(listar(DB), registros(), transiciones(), validaciones_portal())
    for caso in casos:
        for acta in caso["actas"]:
            acta["diagnostico"] = diagnostico_acta(caso["id_caso"], acta["acta"])
            acta["respaldo_pdf"] = respaldo_pdf_acta(caso["id_caso"], acta["acta"])
        presentadas = [a for a in caso["actas"] if a["estado"] == "PRESENTADO"]
        if presentadas:
            caso["fases"][3]["estado"] = (
                "REGISTRADA" if all(a["respaldo_pdf"] and
                                    a["respaldo_pdf"]["estado"] == "GENERADO"
                                    for a in presentadas) else "EVIDENCIA_PENDIENTE")
    return casos


def diagnostico_acta(caso_id, acta):
    """Lee el último bloqueo guardado y solo expone capturas del área privada."""
    import hashlib
    referencia = hashlib.sha256(f"{caso_id}\0{acta}".encode("utf8")).hexdigest()[:20]
    carpeta = EVIDENCE_DIR / referencia
    manifiesto = carpeta / "manifiesto.json"
    if carpeta.is_symlink() or manifiesto.is_symlink() or not manifiesto.is_file():
        return None
    try:
        eventos = json.loads(manifiesto.read_text(encoding="utf8")).get("eventos", [])
    except (OSError, ValueError, TypeError):
        return None
    if not eventos:
        return None
    evento = eventos[-1]
    if evento.get("etapa") != "99_diagnostico" or evento.get("acta") != acta:
        return None
    captura = evento.get("captura")
    archivo = None
    if isinstance(captura, str) and captura and Path(captura).name == captura:
        candidato = carpeta / captura
        if not candidato.is_symlink() and candidato.is_file():
            archivo = f"/api/evidencia/{referencia}/{captura}"
    return {"motivo": str(evento.get("resultado", "Error sin detalle")),
            "captura": archivo, "captura_error": evento.get("captura_error"),
            "fecha": str(evento.get("fecha_utc", ""))}


def respaldo_pdf_acta(caso_id, acta):
    """Verifica el archivo y la huella del respaldo privado ligado al acta."""
    referencia = hashlib.sha256(f"{caso_id}\0{acta}".encode("utf8")).hexdigest()[:20]
    carpeta = EVIDENCE_DIR / referencia
    manifiesto = carpeta / "manifiesto.json"
    if carpeta.is_symlink() or manifiesto.is_symlink() or not manifiesto.is_file():
        return None
    try:
        eventos = json.loads(manifiesto.read_text(encoding="utf8")).get("eventos", [])
    except (OSError, ValueError, TypeError):
        return None
    evento = next((e for e in reversed(eventos)
                   if e.get("etapa") == "08_pdf_respaldo" and e.get("acta") == acta), None)
    if not evento:
        return None
    meta = evento.get("pdf_respaldo") or {}
    nombre = meta.get("archivo")
    if (not isinstance(nombre, str) or not re.fullmatch(
            r"[A-Z0-9-]+_[A-Z0-9-]+_[0-9]+\.[0-9]{2}\.pdf", nombre)):
        return None
    archivo = carpeta / nombre
    try:
        valido = (nombre == archivo.name and not archivo.is_symlink() and archivo.is_file()
                  and archivo.stat().st_size == meta.get("bytes")
                  and hashlib.sha256(archivo.read_bytes()).hexdigest() == meta.get("sha256"))
    except (OSError, TypeError):
        valido = False
    if valido:
        return {"estado": "GENERADO", "archivo":
                f"/api/evidencia/{referencia}/{nombre}",
                "fecha": str(meta.get("fecha_argentina", ""))}
    return {"estado": "PENDIENTE", "motivo": str(evento.get("resultado", "PDF pendiente"))}


def formato_importe(valor):
    try:
        numero = Decimal(valor)
        return "$ " + f"{numero:,.2f}".translate(str.maketrans(",.", ".,"))
    except (InvalidOperation, TypeError, ValueError):
        return "No informado"


def formato_hora_argentina(valor):
    if not valor:
        return "Fecha no registrada"
    try:
        instante = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        if instante.tzinfo is None:
            instante = instante.replace(tzinfo=timezone.utc)
        argentina = timezone(timedelta(hours=-3), "ART")
        return instante.astimezone(argentina).strftime("%d/%m/%Y %H:%M ART")
    except (TypeError, ValueError, OverflowError):
        return str(valor)


@app.get("/api/casos", dependencies=[Depends(autenticar)])
def api_casos():
    return {"items": casos_seguimiento()}


@app.get("/api/casos/{caso_id}", dependencies=[Depends(autenticar)])
def api_detalle_caso(caso_id: str):
    caso = next((x for x in casos_seguimiento() if x["id_caso"] == caso_id), None)
    if caso is None:
        raise HTTPException(status_code=404, detail="Caso no encontrado")
    return caso


@app.get("/api/evidencia/{referencia}/{nombre}", dependencies=[Depends(autenticar)])
def api_evidencia(referencia: str, nombre: str):
    import re
    if not re.fullmatch(r"[a-f0-9]{20}", referencia) or not re.fullmatch(
            r"(?:99_diagnostico\.png|[A-Z0-9-]+_[A-Z0-9-]+_[0-9]+\.[0-9]{2}\.pdf)", nombre):
        raise HTTPException(status_code=404, detail="Evidencia no encontrada")
    carpeta = EVIDENCE_DIR / referencia
    archivo = carpeta / nombre
    try:
        if (carpeta.is_symlink() or archivo.is_symlink() or not archivo.is_file()
                or archivo.resolve().parent != carpeta.resolve()):
            raise HTTPException(status_code=404, detail="Evidencia no encontrada")
        if nombre.endswith(".pdf"):
            datos = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf8"))
            eventos = datos.get("eventos", [])
            evento = next((e for e in reversed(eventos)
                           if e.get("etapa") == "08_pdf_respaldo"), None)
            meta = (evento or {}).get("pdf_respaldo") or {}
            if (meta.get("archivo") != nombre or meta.get("bytes") != archivo.stat().st_size
                    or meta.get("sha256") != hashlib.sha256(
                        archivo.read_bytes()).hexdigest()):
                raise HTTPException(status_code=404, detail="Evidencia no encontrada")
    except (OSError, ValueError, TypeError):
        raise HTTPException(status_code=404, detail="Evidencia no encontrada") from None
    tipo = "application/pdf" if nombre.endswith(".pdf") else "image/png"
    return FileResponse(archivo, media_type=tipo, filename=nombre)


@app.post("/api/cola/importar", dependencies=[Depends(autenticar)])
def api_importar_cola(file_id: str = Query(min_length=10, max_length=200)):
    from .cola import importar
    if not DB.exists():
        raise HTTPException(status_code=404, detail="Archivo no sincronizado")
    try:
        with closing(sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True)) as con:
            existe = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='drive_files'"
            ).fetchone()
            if not existe:
                raise HTTPException(status_code=404, detail="Archivo no sincronizado")
            fila = con.execute(
                "SELECT local_path FROM drive_files WHERE file_id=?", (file_id,)).fetchone()
        if not fila:
            raise HTTPException(status_code=404, detail="Archivo no sincronizado")
        return importar(DB, fila[0], file_id)
    except HTTPException:
        raise
    except (ValueError, OSError, sqlite3.Error):
        raise HTTPException(status_code=400, detail="Excel no importado") from None


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(autenticar)])
def inicio():
    casos = casos_seguimiento()
    hora_sync = horario_configurado(os.environ.get("DRIVE_SYNC_AT", ""))
    ultima_sync = ultima_ejecucion(DB)
    label = {
        "PRESENTADO": "Presentado", "REVISAR": "Revisar", "BLOQUEADO": "Bloqueado",
        "REGISTRADA": "PDF disponible", "EVIDENCIA_PENDIENTE": "PDF pendiente",
        "PENDIENTE": "En cola", "PROCESANDO": "Procesando", "ENVIANDO": "En portal",
        "COMPLETADO": "Completado",
        "CARGADOS": "Adjuntos verificados", "PARCIAL": "Parcial",
        "VALIDADO": "Validado", "NO_INICIADO": "No iniciado",
        "PENDIENTE_INTEGRACION": "Pendiente", "NO_REGISTRADA": "Sin comprobante",
        "SIN_REGISTRO": "Sin registro", "REVISAR_ESTADOS_PARCIALES": "Parcial",
        "PREVALIDADO": "Prevalidado",
    }
    tone = {
        "PRESENTADO": "ok", "VALIDADO": "ok", "REVISAR": "attention",
        "COMPLETADO": "ok",
        "REVISAR_ESTADOS_PARCIALES": "attention", "BLOQUEADO": "blocked",
        "PROCESANDO": "running", "ENVIANDO": "running", "PENDIENTE": "waiting",
        "PENDIENTE_INTEGRACION": "waiting", "NO_INICIADO": "waiting",
        "CARGADOS": "ok", "PARCIAL": "attention",
        "NO_REGISTRADA": "waiting", "EVIDENCIA_PENDIENTE": "attention",
        "REGISTRADA": "ok", "SIN_REGISTRO": "quiet", "PREVALIDADO": "ok",
    }

    def chip(state):
        return (f'<span class="chip {tone.get(state, "quiet")}" data-state="{html.escape(state, quote=True)}" role="status">'
                f'<span class="chip-dot" aria-hidden="true"></span>'
                f'{html.escape(label.get(state, state.replace("_", " ").title()))}</span>')

    def case_card(caso):
        estado_evidencia = next((fase["estado"] for fase in caso["fases"]
                                 if fase["nombre"] == "Evidencia"), "NO_REGISTRADA")
        fase_desc = {
            "Excel y validación": "Fila y actas de este encargo",
            "Adjuntos": ("Descargo, DNI y cédula verificados en portal"
                         if caso.get("fase_adjuntos") == "CARGADOS" else
                         "Presentación parcial, revisar actas"
                         if caso.get("fase_adjuntos") == "PARCIAL" else
                         f'{caso.get("adjuntos_count", 0)} referencias esperadas · '
                         "descarga aún pendiente"),
            "Portal": "Último estado persistido por acta",
            "Evidencia": ("PDF de respaldo privado disponible"
                          if estado_evidencia == "REGISTRADA" else
                          "PDF pendiente tras presentación verificada"
                          if estado_evidencia == "EVIDENCIA_PENDIENTE" else
                          "Sin respaldo PDF registrado"),
        }
        phases = "".join(f"""<li class="phase {tone.get(fase['estado'], 'quiet')}" data-phase="{html.escape(fase['nombre'], quote=True)}">
<span class="phase-number">{i:02}</span><div class="phase-label"><strong>{html.escape(fase['nombre'])}</strong>
<small>{html.escape(fase_desc.get(fase['nombre'], ''))}</small></div>{chip(fase['estado'])}</li>"""
            for i, fase in enumerate(caso["fases"], 1))
        actas = []
        for i, acta in enumerate(caso["actas"], 1):
            events = "".join(f"""<li class="event {tone.get(item['estado'], 'quiet')}" data-event-id="{html.escape(str(item['estado']) + '|' + str(item['fecha']), quote=True)}">
<span class="event-dot" aria-hidden="true"></span><div class="event-body">
<strong>{html.escape(label.get(item['estado'], item['estado'].replace('_', ' ').title()))}</strong>
<time>{html.escape(formato_hora_argentina(item['fecha']))}</time></div></li>"""
                for item in acta["historial"])
            if not events:
                events = '<li class="event-empty">Sin transiciones registradas</li>'
            diagnostico = acta.get("diagnostico")
            diagnostico_html = ""
            if diagnostico:
                link = ""
                if diagnostico.get("captura"):
                    link = (f'<a href="{html.escape(diagnostico["captura"], quote=True)}" '
                            'target="_blank" rel="noopener">Ver captura del portal</a>')
                elif diagnostico.get("captura_error"):
                    link = '<small>Captura no disponible en esta ejecución</small>'
                diagnostico_html = (
                    '<section class="reason" aria-label="Motivo de detención">'
                    f'<strong>No procesado</strong><p>{html.escape(diagnostico["motivo"])}</p>'
                    f'{link}</section>')
            pdf = acta.get("respaldo_pdf")
            pdf_html = ""
            if pdf and pdf.get("estado") == "GENERADO":
                pdf_html = (f'<p class="reason"><a href="{html.escape(pdf["archivo"], quote=True)}">'
                            'Descargar PDF de respaldo</a></p>')
            elif pdf and pdf.get("estado") == "PENDIENTE":
                pdf_html = (f'<p class="reason">Presentación verificada. PDF pendiente · '
                            f'{html.escape(pdf.get("motivo", ""))}</p>')
            actas.append(f"""<article class="acta-card" data-acta="{html.escape(acta['acta'], quote=True)}" data-state="{html.escape(acta['estado'], quote=True)}"><div class="acta-title">
<div><span class="eyebrow">ACTA OBJETIVO {i:02}</span><h4>{html.escape(acta['acta'])}</h4></div>
{chip(acta['estado'])}</div><div class="acta-badges"><span>Cola {chip(acta['estado_cola'])}</span>
<span>Portal {chip(acta['estado_portal'])}</span></div><h5>Historial</h5>
<ol class="timeline">{events}</ol>
{f'<p class="reason">{html.escape(acta["codigo"])}</p>' if acta['codigo'] and acta['codigo'] != 'VALIDADO' else ''}
{diagnostico_html}
{pdf_html}
</article>""")
        search = html.escape((caso["id_caso"] + " " + caso["dominio"] + " " +
                              " ".join(a["acta"] for a in caso["actas"])).lower(), quote=True)
        conciliacion = caso.get("validacion_portal")
        conciliacion_html = ""
        if conciliacion:
            portal_tone = "match" if conciliacion["estado"] == "COINCIDE" else "mismatch"
            try:
                actas_esperadas = ", ".join(json.loads(conciliacion["actas_esperadas"])) or "—"
                actas_observadas = ", ".join(json.loads(conciliacion["actas_observadas"])) or "—"
            except (TypeError, ValueError):
                actas_esperadas = actas_observadas = "—"
            conciliacion_html = f"""<section class="portal-check {portal_tone}" aria-label="Conciliación con el portal">
<div class="portal-check-head"><div><span class="eyebrow">CONSULTA DEL PORTAL</span>
<strong>{'Coincide con el encargo' if portal_tone == 'match' else 'Detenido para revisión'}</strong></div>
<time>{html.escape(formato_hora_argentina(conciliacion['actualizado']))}</time></div>
<div class="portal-check-grid"><div><span>Dominio esperado</span><strong>{html.escape(str(conciliacion['dominio_esperado']))}</strong></div>
<div><span>Causas · esperadas / vistas</span><strong>{html.escape(str(conciliacion['causas_esperadas'] or '—'))} / {html.escape(str(conciliacion['causas_observadas']))}</strong></div>
<div><span>Deuda objetivo / actas elegidas</span><strong>{html.escape(formato_importe(conciliacion['deuda_esperada']))} / {html.escape(formato_importe(conciliacion['deuda_observada']))}</strong></div>
<div><span>Resultado</span><strong>{html.escape(str(conciliacion['mensaje']))}</strong></div></div>
<div class="portal-actas"><div><span>Actas elegidas</span><strong>{html.escape(actas_esperadas)}</strong></div>
<div><span>Actas vistas en el portal para el dominio</span><strong>{html.escape(actas_observadas)}</strong></div></div></section>"""
        return f"""<article class="case-card" data-case-id="{html.escape(caso['id_caso'], quote=True)}" data-state="{html.escape(caso['estado'], quote=True)}" data-search="{search}">
<header class="case-heading"><div class="case-identity"><span class="eyebrow">CASO · {html.escape(caso['id_caso'])}</span>
<h2>{html.escape(caso['dominio'] or 'Dominio sin informar')}</h2><p class="domain">{len(caso['actas'])} actas · {html.escape(formato_importe(caso.get('deuda_objetivo')))}</p></div>
<div class="case-status">{chip(caso['estado'])}<small>Último cambio · {html.escape(formato_hora_argentina(caso['actualizado']))}</small></div></header>
<div class="case-facts"><div><span>Actas elegidas</span><strong>{caso['cantidad_actas']}</strong></div>
<div><span>Causas esperadas</span><strong>{html.escape(str(caso.get('causas_esperadas_portal') or '—'))}</strong></div>
<div><span>Origen</span><strong>{'Google Drive' if caso['fuentes_drive'] else 'Local'}</strong></div></div>
<details class="case-details"><summary>Ver validaciones y actividad</summary><div class="case-expanded">{conciliacion_html}
<section class="journey"><div class="section-heading"><div><span class="eyebrow">PROGRESO</span><h3>Etapas del caso</h3></div></div><ol class="phase-track">{phases}</ol></section>
<section class="actas-section"><div class="section-heading"><div><span class="eyebrow">DETALLE</span><h3>Actas y actividad</h3></div></div>
<div class="acta-grid">{''.join(actas)}</div></section></div></details></article>"""

    cards = "".join(case_card(caso) for caso in casos)
    archivos = api_archivos_drive()["items"]
    excel_items = "".join(f"""<li class="drive-item"><div><strong>{html.escape(str(f['name']))}</strong>
<small>Modificado {html.escape(str(f.get('modified') or 'sin fecha'))}</small></div>
<button type="button" data-file="{html.escape(str(f['file_id']), quote=True)}" onclick="importar(this.dataset.file)">
Validar Excel</button></li>""" for f in archivos)
    metrics = (("Casos", len(casos), "en seguimiento"),
               ("Actas objetivo", sum(c["cantidad_actas"] for c in casos), "seleccionadas"),
               ("Para revisar", sum(c["estado"] in ("REVISAR", "BLOQUEADO") for c in casos),
                "bloqueadas o parciales"))
    metric_html = "".join(f"<article class='metric'><span>{name}</span><strong>{value}</strong>"
                          f"<small>{detail}</small></article>" for name, value, detail in metrics)
    banner = ("<aside class='demo-banner'><b aria-hidden='true'>i</b><div>"
              "<strong>DEMO LOCAL · DATOS FICTICIOS</strong><span>Estados simulados, sin valor oficial y sin conexión al portal.</span></div></aside>"
              if os.environ.get("INFRACCIONES_DEMO") == "1" else "")
    return f"""<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Torre de Control · InfraccionesBA</title>
<style>
:root{{--ink:#202a31;--muted:#68747c;--line:#e3e8eb;--paper:#f7f8fa;--surface:#fff;--teal:#167568;--green:#167568;--green-bg:#e9f5f1;--amber:#946200;--amber-bg:#fff5dc;--red:#a33e3e;--red-bg:#faeceb;--blue:#3a6f99;--blue-bg:#edf4fa;--gray-bg:#f0f2f4;--shadow:0 2px 8px rgba(23,40,52,.035)}}
body{{background:var(--paper);color:var(--ink);font:14px/1.45 "Segoe UI",system-ui,sans-serif}}
.shell{{display:block;max-width:1040px;margin:0 auto;padding:24px 28px 48px}}.sidebar{{display:none}}.workspace{{padding:0;min-width:0}}
.topbar{{margin:0 0 24px;padding:0 0 16px;border-bottom:1px solid var(--line)}}.brand-icon{{width:34px;height:34px;border-radius:9px;background:#e5f3ef;color:var(--teal)}}
.brand-name{{font-size:14px}}.brand-sub{{font-size:11px}}.sync-btn{{border:0;border-radius:7px;background:var(--teal);padding:10px 14px;color:white;font-size:12px}}
.sync-btn:hover{{background:#105f55}}.sync-actions{{gap:4px}}.sync-actions small{{max-width:360px;font-size:10px}}
.intro{{margin-bottom:18px}}.intro h1{{font-size:25px;letter-spacing:-.025em}}.intro p{{margin-top:4px;font-size:13px}}
.metrics{{gap:9px;margin-bottom:24px}}.metric{{padding:12px 15px;border-radius:9px;box-shadow:none}}.metric strong{{font-size:23px}}.metric small{{font-size:10px}}
.listing-head{{align-items:center;margin-bottom:11px}}.listing-head h2{{font-size:17px}}.listing-head p{{font-size:11px}}.search input{{width:min(280px,50vw);height:36px;border-radius:7px;font-size:12px}}
#countline{{margin-bottom:8px;font-size:10px}}.case-list{{gap:10px}}.case-card{{border-radius:10px;box-shadow:none;animation:arrive .2s ease-out both}}
.case-heading{{padding:15px 17px 12px}}.case-heading h2{{font-size:20px}}.domain{{font-size:12px}}.case-status small{{font-size:9px}}
.chip{{padding:4px 8px;font-size:9px}}.case-facts{{grid-template-columns:repeat(3,minmax(0,1fr));padding:10px 17px;background:#fff}}
.case-facts>div{{padding-left:12px}}.case-facts span{{font-size:9px}}.case-facts strong{{font-size:11px}}
.case-details{{border-top:1px solid var(--line)}}.case-details>summary{{display:flex;justify-content:space-between;align-items:center;padding:10px 17px;color:var(--teal);font-size:11px;font-weight:650;cursor:pointer;list-style:none}}
.case-details>summary::-webkit-details-marker{{display:none}}.case-details>summary::after{{content:"＋";font-size:14px;font-weight:400}}.case-details[open]>summary::after{{content:"−"}}
.case-expanded{{padding:0 0 12px}}.portal-check{{margin:0 17px 10px;padding:11px 12px;border-radius:8px}}.portal-check-head strong{{font-size:11px}}.portal-check-grid{{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}}
.journey,.actas-section{{padding:12px 17px}}.journey{{border-top:1px solid var(--line)}}.actas-section{{border-top:1px solid var(--line);background:#fff}}
.section-heading{{margin-bottom:8px}}.section-heading h3{{font-size:13px}}.eyebrow{{font-size:8px}}.phase-track{{gap:8px}}.phase{{min-height:0;padding:7px 4px 21px;border:0;border-radius:0;background:transparent}}
.phase:not(:last-child)::after{{top:11px;right:-4px;width:8px;height:1px;background:#d9e0e4}}.phase-number{{width:18px;height:18px;border-radius:50%;font-size:8px}}
.phase-label strong{{font-size:10px}}.phase-label small{{display:none}}.phase>.chip{{left:0;bottom:0;padding:2px 6px;font-size:8px}}
.acta-grid{{grid-template-columns:1fr;gap:0}}.acta-card{{display:grid;grid-template-columns:minmax(150px,.8fr) minmax(0,1.2fr);gap:8px 16px;padding:10px 0;border:0;border-top:1px solid var(--line);border-radius:0;background:transparent}}
.acta-title{{grid-column:1;grid-row:1;align-items:flex-start;flex-direction:column;gap:5px}}.acta-title h4{{font-size:12px}}.acta-badges{{grid-column:1;grid-row:2;display:flex;gap:5px;margin:0;padding:0;border:0}}
.acta-badges>span{{font-size:8px}}.acta-card h5{{grid-column:2;grid-row:1;margin:0;font-size:8px}}.timeline{{grid-column:2;grid-row:2;display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:5px;padding:0}}
.timeline::before{{display:none}}.event{{gap:6px;padding:6px 7px;border:1px solid var(--line);border-radius:6px;background:#fff}}.event-dot{{width:8px;height:8px}}.event-body{{display:block}}.event-body strong{{display:block;font-size:9px}}.event-body time{{display:block;font-size:8px}}
.reason{{font-size:9px}}.drive-section{{margin-top:20px;padding:14px 16px;border-radius:9px;box-shadow:none}}.drive-section h2{{font-size:13px}}.drive-section>p{{font-size:10px}}
.drive-item{{padding:8px 9px;font-size:10px}}.drive-item button{{font-size:9px}}.footer-note{{font-size:9px}}
@media(max-width:640px){{.shell{{padding:17px 14px 32px}}.topbar{{align-items:flex-start;margin-bottom:18px}}.sync-btn{{padding:9px 10px;font-size:10px}}.sync-actions small{{max-width:180px;text-align:right}}.intro h1{{font-size:22px}}.metrics{{gap:6px}}.metric{{padding:10px 8px}}.metric span{{font-size:8px}}.metric strong{{font-size:19px}}.metric small{{font-size:8px}}.listing-head{{align-items:stretch;flex-direction:column}}.search input{{width:100%}}.case-heading{{padding:13px}}.case-heading h2{{font-size:18px}}.case-facts{{padding:9px 13px}}.case-facts>div{{padding-left:8px}}.case-details>summary{{padding:10px 13px}}.portal-check{{margin-left:13px;margin-right:13px}}.journey,.actas-section{{padding:11px 13px}}.phase-track{{gap:3px}}.phase{{padding-right:1px}}.phase-label strong{{font-size:9px}}.acta-card{{grid-template-columns:1fr;gap:8px}}.acta-title,.acta-badges,.acta-card h5,.timeline{{grid-column:1;grid-row:auto}}.acta-title{{flex-direction:row;align-items:center}}.acta-card h5{{margin-top:4px}}.timeline{{grid-template-columns:repeat(2,minmax(0,1fr))}}.drive-item{{align-items:flex-start;flex-direction:column}}}}
</style><div class="shell"><aside class="sidebar"><div class="side-brand"><div class="brand-icon" aria-hidden="true">IB</div><div><span class="brand-name">InfraccionesBA</span><small class="brand-sub">Torre de Control</small></div></div>
<span class="nav-caption">GESTIÓN</span><nav class="side-nav" aria-label="Navegación"><a class="active" href="#cases-title"><span>Seguimiento</span></a><a href="#drive-title"><span>Excel en Drive</span></a></nav>
<div class="sidebar-foot"><strong>Torre de Control</strong><span>Los estados reflejan lo registrado para cada acta.</span></div></aside><main class="workspace"><header class="topbar"><div class="brand"><div class="brand-icon" aria-hidden="true">IB</div>
<div><span class="brand-name">InfraccionesBA</span><small class="brand-sub">Operaciones de descargos</small></div></div>
<div class="sync-actions"><button class="sync-btn" id="sync-drive" type="button" onclick="sincronizarDrive()">Sincronizar y validar Excel</button>
<small id="sync-status" role="status">{'Automática · ' + html.escape(hora_sync) + ' ART' if hora_sync else 'Sincronización automática desactivada'}
{' · Última ' + html.escape(str(ultima_sync.get('estado'))) + ' ' + html.escape(str(ultima_sync.get('fin') or ultima_sync.get('inicio'))) if ultima_sync else ''}</small></div></header>
{banner}<section class="intro"><span class="eyebrow">OPERACIONES · DESCARGOS</span><h1>Torre de Control</h1><p>Seguimiento de actas, presentaciones y respaldos.</p></section>
<section class="metrics" aria-label="Resumen">{metric_html}</section><section id="cases" aria-labelledby="cases-title">
<div class="listing-head"><div><h2 id="cases-title">Casos en seguimiento</h2><p>El recorrido de cada acta se muestra dentro de su encargo.</p></div>
<div class="search"><label for="search-case">Buscar caso, dominio o acta</label><input id="search-case" type="search" placeholder="Ej. DEMO-001 o ZZ000ZZ"></div></div>
<p id="countline" aria-live="polite">{len(casos)} casos · {sum(c['cantidad_actas'] for c in casos)} actas objetivo</p>
<div class="case-list">{cards or '<div class="empty">Todavía no hay casos importados para mostrar.</div>'}</div></section>
<section class="drive-section" id="drive-title"><h2>Planillas de Drive</h2><p>Actualizá la lista y validá las planillas de origen desde el botón superior.</p>
<ul class="drive-list">{excel_items or '<li class="empty">No hay Excel sincronizados.</li>'}</ul></section>
<p class="footer-note">Torre de Control · InfraccionesBA. Consulta estados y evidencias registradas.</p></main></div>
<script src="/assets/torre-motion.js" defer></script>
<script>async function importar(id){{const r=await fetch('/api/cola/importar?file_id='+encodeURIComponent(id),{{method:'POST'}});alert(JSON.stringify(await r.json()));location.reload()}}
async function sincronizarDrive(){{const boton=document.getElementById('sync-drive');const estado=document.getElementById('sync-status');boton.disabled=true;estado.textContent='Actualizando Drive y validando planillas…';try{{const respuesta=await fetch('/api/drive/sync',{{method:'POST',headers:{{Accept:'application/json'}}}});if(!respuesta.ok)throw new Error();const datos=await respuesta.json();estado.textContent=`${{datos.archivos_procesados}} Excel · ${{datos.casos_importados}} actas nuevas · ${{datos.casos_bloqueados}} bloqueadas · ${{datos.filas_requieren_revision}} para revisar`;window.setTimeout(()=>location.reload(),1800)}}catch{{estado.textContent='No se pudo sincronizar. Revisá Drive, su configuración y los registros.';boton.disabled=false}}}}</script>
</html>"""
