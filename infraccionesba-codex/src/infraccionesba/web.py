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
<h2>{html.escape(caso['dominio'] or 'Dominio sin informar')}</h2><p class="domain">{len(caso['actas'])} actas seleccionadas para descargo</p></div>
<div class="case-status">{chip(caso['estado'])}<small>Último cambio · {html.escape(formato_hora_argentina(caso['actualizado']))}</small></div></header>
<div class="case-facts"><div><span>Actas objetivo</span><strong>{caso['cantidad_actas']} / {html.escape(str(caso.get('cantidad_causas_objetivo') or '—'))}</strong></div>
<div><span>Causas esperadas en portal</span><strong>{html.escape(str(caso.get('causas_esperadas_portal') or '—'))}</strong></div>
<div><span>Deuda objetivo</span><strong>{html.escape(formato_importe(caso.get('deuda_objetivo')))}</strong></div>
<div><span>Origen</span><strong>{'Drive' if caso['fuentes_drive'] else 'Local'}</strong></div></div>{conciliacion_html}
<section class="journey"><div class="section-heading"><div><span class="eyebrow">RECORRIDO DEL TRÁMITE</span>
<h3>De la planilla al comprobante</h3></div><span class="subtle">Estado por etapa</span></div><ol class="phase-track">{phases}</ol></section>
<section class="actas-section"><div class="section-heading"><div><span class="eyebrow">SEGUIMIENTO INDIVIDUAL</span>
<h3>Historial de cada acta</h3></div><span class="actas-count">Solo las actas seleccionadas</span></div>
<div class="acta-grid">{''.join(actas)}</div></section></article>"""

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
:root{{--ink:#18343c;--muted:#667b80;--line:#dce7e5;--paper:#f4f8f7;--surface:#fff;--teal:#176b66;--green:#27764f;--green-bg:#e8f4ec;--amber:#8d5f0b;--amber-bg:#fff2d5;--red:#a0443e;--red-bg:#f9eae8;--blue:#366b8d;--blue-bg:#e9f2f8;--gray-bg:#edf2f1;--shadow:0 9px 25px rgba(25,60,61,.055)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:14px/1.5 "Segoe UI",system-ui,sans-serif}}
.shell{{max-width:1220px;margin:auto;padding:28px 32px 54px}}.topbar{{display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:34px}}
.brand{{display:flex;align-items:center;gap:11px}}.brand-icon{{display:grid;place-items:center;width:42px;height:42px;border-radius:13px;background:var(--teal);color:#fff;font-weight:750;letter-spacing:-.05em}}
.brand-name{{font-weight:700}}.brand-sub{{display:block;color:var(--muted);font-size:11px}}.sync-btn{{border:1px solid #c9dad7;border-radius:10px;background:var(--surface);padding:10px 14px;color:var(--teal);font:600 12px "Segoe UI",system-ui,sans-serif;cursor:pointer}}
.sync-actions{{display:grid;justify-items:end;gap:5px}}.sync-actions small{{color:var(--muted);font-size:10px;text-align:right}}.sync-btn:disabled{{opacity:.65;cursor:wait}}
.sync-btn:hover{{background:#edf7f4}}.intro{{margin-bottom:20px}}.intro h1{{margin:0;font-size:clamp(28px,3vw,35px);line-height:1.16;letter-spacing:-.035em}}
.intro p{{max-width:720px;margin:7px 0 0;color:var(--muted)}}.demo-banner{{display:flex;gap:12px;align-items:center;margin:0 0 22px;padding:13px 16px;border:1px solid #e7d5a8;border-radius:12px;background:#fff8e9;color:#654d19}}
.demo-banner>b{{display:grid;place-items:center;flex:none;width:25px;height:25px;border-radius:50%;background:#eedfb8}}.demo-banner strong,.demo-banner span{{display:block}}.demo-banner span{{margin-top:2px;color:#78643a;font-size:12px}}
.metrics{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px;margin-bottom:29px}}.metric{{padding:16px 18px;border:1px solid var(--line);border-radius:13px;background:var(--surface);box-shadow:var(--shadow)}}
.metric span,.metric small{{display:block;color:var(--muted)}}.metric strong{{display:block;margin:4px 0 1px;font-size:28px;line-height:1.2;font-variant-numeric:tabular-nums;letter-spacing:-.04em}}.metric small{{font-size:11px}}
.listing-head,.section-heading{{display:flex;justify-content:space-between;align-items:end;gap:18px}}.listing-head{{margin-bottom:12px}}.listing-head h2,.section-heading h3{{margin:2px 0 0;letter-spacing:-.02em}}.listing-head h2{{font-size:19px}}.section-heading h3{{font-size:16px}}.listing-head p{{margin:3px 0 0;color:var(--muted);font-size:12px}}
.eyebrow{{display:block;color:#728588;font-size:9px;font-weight:750;letter-spacing:.12em}}.search label{{display:block;color:var(--muted);font-size:11px;font-weight:600;margin-bottom:4px}}.search input{{width:min(320px,60vw);height:40px;padding:0 12px;border:1px solid #cbd9d7;border-radius:9px;background:var(--surface);font:inherit;color:var(--ink);outline:none}}
.search input:focus{{border-color:var(--teal);box-shadow:0 0 0 3px rgba(23,107,102,.13)}}#countline{{margin:0 0 8px;color:var(--muted);font-size:11px}}.case-list{{display:grid;gap:15px}}
.case-card{{overflow:hidden;border:1px solid var(--line);border-radius:15px;background:var(--surface);box-shadow:var(--shadow);animation:arrive .28s ease-out both}}
.case-heading{{display:flex;justify-content:space-between;align-items:center;gap:20px;padding:20px 22px 16px}}.case-heading h2{{margin:3px 0 0;font-size:22px;letter-spacing:-.03em}}.domain{{margin:2px 0 0;color:var(--muted);font-size:12px}}.domain strong{{margin-left:5px;color:var(--ink);font-size:14px;letter-spacing:.04em}}
.case-status{{display:flex;flex-direction:column;align-items:flex-end;gap:5px}}.case-status small{{color:var(--muted);font-size:10px}}
.chip{{display:inline-flex;align-items:center;gap:6px;width:max-content;max-width:100%;padding:5px 9px;border-radius:999px;font-size:10px;font-weight:700;line-height:1.15;white-space:nowrap}}
.chip-dot{{width:7px;height:7px;flex:none;border-radius:50%;background:currentColor}}.chip.ok{{background:var(--green-bg);color:var(--green)}}.chip.attention{{background:var(--amber-bg);color:var(--amber)}}.chip.blocked{{background:var(--red-bg);color:var(--red)}}.chip.running{{background:var(--blue-bg);color:var(--blue)}}.chip.waiting{{background:var(--gray-bg);color:#5e7476}}.chip.quiet{{background:#f0f3f2;color:#637475}}
.case-facts{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));padding:13px 22px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);background:#fafcfb}}
.case-facts>div{{padding-left:14px;border-left:1px solid var(--line)}}.case-facts>div:first-child{{padding-left:0;border-left:0}}.case-facts span,.case-facts strong{{display:block}}.case-facts span{{color:var(--muted);font-size:10px}}.case-facts strong{{margin-top:3px;font-size:13px;font-variant-numeric:tabular-nums}}
.journey,.actas-section{{padding:18px 22px 20px}}.actas-section{{border-top:1px solid var(--line);background:#fbfcfc}}.section-heading{{margin-bottom:12px}}.subtle,.actas-count{{color:var(--muted);font-size:10px}}
.phase-track{{position:relative;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px;list-style:none;margin:0;padding:0}}.phase{{position:relative;display:flex;align-items:flex-start;gap:8px;min-height:79px;padding:10px 10px 27px;border:1px solid var(--line);border-radius:10px;background:#f7faf9}}
.phase:not(:last-child)::after{{content:"";position:absolute;top:18px;right:-10px;width:10px;height:2px;background:#cad7d5}}.phase-number{{display:grid;place-items:center;flex:none;width:23px;height:23px;border-radius:8px;background:#e8efed;color:#526b69;font-size:9px;font-weight:750}}
.phase.ok .phase-number{{background:var(--green-bg);color:var(--green)}}.phase.attention .phase-number{{background:var(--amber-bg);color:var(--amber)}}.phase.running .phase-number{{background:var(--blue-bg);color:var(--blue)}}.phase-label{{min-width:0}}.phase-label strong,.phase-label small{{display:block}}.phase-label strong{{font-size:11px;line-height:1.25}}.phase-label small{{margin-top:4px;color:var(--muted);font-size:9px;line-height:1.3}}
.phase>.chip{{position:absolute;left:10px;bottom:7px;padding:3px 7px;font-size:9px}}
.acta-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:11px}}.acta-card{{min-width:0;padding:14px 15px 12px;border:1px solid var(--line);border-radius:11px;background:var(--surface)}}.acta-title{{display:flex;justify-content:space-between;align-items:center;gap:10px}}
.acta-title h4{{margin:3px 0 0;font-size:14px;letter-spacing:.015em;overflow-wrap:anywhere}}.acta-badges{{display:flex;flex-wrap:wrap;gap:8px;margin:11px 0 13px;padding-bottom:11px;border-bottom:1px solid #edf1f0}}
.acta-badges>span{{display:flex;align-items:center;gap:4px;color:var(--muted);font-size:9px}}.acta-badges .chip{{font-size:9px}}.acta-card h5{{margin:0 0 7px;color:#64787b;font-size:9px;letter-spacing:.09em;text-transform:uppercase}}
.timeline{{position:relative;list-style:none;padding:0 0 0 3px;margin:0}}.timeline::before{{content:"";position:absolute;left:7px;top:8px;bottom:8px;width:2px;background:#e1e9e7}}.event{{position:relative;display:flex;gap:10px;padding:4px 0 7px}}
.event-dot{{z-index:1;display:block;flex:none;width:10px;height:10px;margin-top:3px;border:2px solid #a5b3b2;border-radius:50%;background:var(--surface)}}.event.ok .event-dot{{border-color:var(--green);background:var(--green)}}.event.attention .event-dot{{border-color:#cf9a36;background:var(--amber-bg)}}.event.blocked .event-dot{{border-color:var(--red);background:var(--red)}}.event.running .event-dot{{border-color:var(--blue);background:var(--blue)}}
.event-body{{display:flex;flex:1;justify-content:space-between;align-items:baseline;gap:8px}}.event-body strong{{font-size:11px}}.event-body time{{color:var(--muted);font-size:9px;font-variant-numeric:tabular-nums}}.event-empty{{padding:3px 0 3px 20px;color:var(--muted);font-size:11px}}.reason{{margin:7px 0 0;padding:7px 9px;border-radius:7px;background:#f6f8f7;color:var(--muted);font-size:10px;overflow-wrap:anywhere}}
.drive-section{{margin-top:25px;padding:16px 18px;border:1px solid var(--line);border-radius:13px;background:var(--surface)}}.drive-section h2{{margin:0 0 3px;font-size:15px}}.drive-section>p{{margin:0 0 11px;color:var(--muted);font-size:11px}}.drive-list{{display:grid;gap:7px;list-style:none;padding:0;margin:0}}.drive-item{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:9px 10px;border-radius:8px;background:#f7faf9;font-size:11px}}.drive-item strong,.drive-item small{{display:block}}.drive-item small{{margin-top:2px;color:var(--muted);font-size:9px}}.drive-item button{{border:1px solid #c9dad7;border-radius:8px;padding:7px 10px;background:var(--surface);color:var(--teal);font:600 10px "Segoe UI",system-ui,sans-serif;cursor:pointer}}.drive-item button:hover{{background:#edf7f4}}
.empty{{padding:27px 18px;border:1px dashed #b9c9c6;border-radius:12px;color:var(--muted);text-align:center}}.footer-note{{margin:17px 0 0;color:var(--muted);font-size:10px}}[hidden]{{display:none!important}}
@keyframes arrive{{from{{opacity:0;transform:translateY(5px)}}to{{opacity:1;transform:translateY(0)}}}}@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{animation-duration:.01ms!important;scroll-behavior:auto!important}}}}
@media(max-width:760px){{.shell{{padding:21px 17px 42px}}.phase-track{{grid-template-columns:repeat(2,minmax(0,1fr))}}.phase:nth-child(2)::after{{display:none}}.case-facts{{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.case-facts>div:nth-child(3){{padding-left:0;border-left:0}}}}
@media(max-width:520px){{.topbar{{align-items:flex-start}}.metrics{{gap:8px}}.metric{{padding:12px}}.metric strong{{font-size:24px}}.metric small{{font-size:9px}}.listing-head,.section-heading{{align-items:stretch;flex-direction:column}}.search input{{width:100%}}.case-heading{{align-items:flex-start;padding:16px}}.case-facts,.journey,.actas-section{{padding-left:15px;padding-right:15px}}.case-facts span{{font-size:9px}}.case-facts strong{{font-size:11px}}.phase{{display:block;min-height:96px;padding:9px 8px 27px}}.phase-number{{margin-bottom:6px}}.phase>.chip{{left:8px}}.phase:not(:last-child)::after{{right:-9px}}.phase:nth-child(2)::after{{display:none}}.acta-grid{{grid-template-columns:1fr}}.acta-card{{padding:12px}}.event-body{{display:block}}.event-body time{{display:block;margin-top:2px}}.drive-item{{align-items:flex-start;flex-direction:column}}}}
</style><style>
:root{{--navy:#142c2d;--navy-2:#203b3b;--mint:#d8f3e8;--lime:#bce67b;--page:#f5f7f3;--line:#e2e8e1;--text:#1e3330;--sub:#74827b}}
body{{background:var(--page);color:var(--text);font-family:Inter,"Segoe UI",system-ui,sans-serif}}
.shell{{display:grid;grid-template-columns:244px minmax(0,1fr);gap:0;max-width:none;min-height:100vh;margin:0;padding:0}}
.sidebar{{position:sticky;top:0;display:flex;height:100vh;flex-direction:column;padding:27px 18px;background:var(--navy);color:#fff}}
.side-brand{{display:flex;align-items:center;gap:12px;padding:0 9px 34px}}.side-brand .brand-icon{{width:39px;height:39px;border-radius:12px;background:var(--lime);color:var(--navy)}}
.side-brand .brand-name{{font-size:14px;letter-spacing:-.02em}}.side-brand .brand-sub{{color:#9cb0a8;font-size:10px}}
.nav-caption{{margin:6px 11px 9px;color:#829b91;font-size:9px;font-weight:750;letter-spacing:.14em}}
.side-nav{{display:grid;gap:5px}}.side-nav a{{display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:9px;color:#bdcbc5;text-decoration:none;font-size:12px}}
.side-nav a::before{{content:"";width:7px;height:7px;border:1.5px solid currentColor;border-radius:2px}}.side-nav a.active{{background:#294543;color:#fff}}.side-nav a.active::before{{background:var(--lime);border-color:var(--lime)}}
.sidebar-foot{{margin-top:auto;padding:14px 12px;border:1px solid #35504a;border-radius:11px;color:#dce8e2;font-size:11px}}
.sidebar-foot strong,.sidebar-foot span{{display:block}}.sidebar-foot span{{margin-top:4px;color:#9cb0a8;font-size:10px;line-height:1.4}}
.workspace{{min-width:0;padding:25px clamp(22px,4vw,58px) 48px}}.topbar{{margin:0 0 38px;padding-bottom:17px;border-bottom:1px solid var(--line)}}
.brand{{display:none}}.sync-btn{{border:0;border-radius:9px;background:var(--navy);color:#fff;padding:11px 15px;font-weight:650}}.sync-btn:hover{{background:#294543}}
.intro{{margin-bottom:22px}}.intro .eyebrow{{color:#668274}}.intro h1{{font-size:clamp(30px,3vw,40px);letter-spacing:-.055em}}.intro p{{color:var(--sub);font-size:13px}}
.demo-banner{{margin:0 0 19px;padding:10px 14px;border:1px solid #e7d8aa;border-radius:9px;font-size:11px}}.demo-banner>b{{width:20px;height:20px}}
.metrics{{grid-template-columns:repeat(3,minmax(0,1fr));gap:0;margin-bottom:32px;border:1px solid var(--line);border-radius:12px;background:#fff;box-shadow:0 4px 16px #17362a08}}
.metric{{min-height:83px;padding:14px 19px;border:0;border-right:1px solid var(--line);border-radius:0;background:transparent;box-shadow:none}}.metric:last-child{{border:0}}
.metric span{{font-size:10px;font-weight:650;letter-spacing:.03em}}.metric strong{{font-size:26px}}.metric small{{font-size:10px}}
.listing-head{{margin-bottom:10px}}.listing-head h2{{font-size:21px;letter-spacing:-.04em}}.listing-head p{{font-size:11px}}.eyebrow{{color:#819087;font-size:9px}}
.search label{{font-size:10px}}.search input{{height:38px;border-color:#dbe3dc;border-radius:8px;font-size:12px}}
.case-list{{gap:17px}}.case-card{{border:1px solid #dce5dc;border-radius:13px;box-shadow:0 5px 18px #16362b0a;animation:none}}
.case-heading{{align-items:flex-start;padding:19px 22px 17px;border-bottom:1px solid var(--line)}}.case-identity .eyebrow{{color:#72877b}}
.case-heading h2{{margin:5px 0 0;font-size:24px;letter-spacing:-.04em}}.case-heading .domain{{margin:4px 0 0;color:var(--sub)}}
.case-status{{padding-top:2px}}.case-status small{{font-size:10px}}.chip{{padding:6px 10px;font-size:10px}}
.case-facts{{padding:12px 22px;border:0;border-bottom:1px solid var(--line);background:#f8faf7}}
.case-facts>div{{padding-left:15px}}.case-facts span{{font-size:9px;letter-spacing:.02em}}.case-facts strong{{font-size:12px}}
.journey,.actas-section{{padding:17px 22px 19px}}.actas-section{{border-top:1px solid var(--line);background:#fff}}
.section-heading{{margin-bottom:14px}}.section-heading h3{{font-size:16px;letter-spacing:-.035em}}.actas-count,.subtle{{font-size:10px}}
.phase-track{{gap:0;counter-reset:stage}}.phase{{display:block;min-height:66px;padding:2px 12px 21px 0;border:0;border-radius:0;background:transparent}}
.phase-number{{position:relative;width:25px;height:25px;margin-bottom:8px;border-radius:50%;background:#e8ede8;font-size:9px}}
.phase:not(:last-child)::after{{top:12px;right:auto;left:28px;width:calc(100% - 28px);height:1px;background:#d7dfd8}}
.phase-label strong{{font-size:11px}}.phase-label small{{max-width:210px;font-size:9px}}
.phase>.chip{{left:0;bottom:0;padding:2px 7px;font-size:9px}}
.acta-grid{{grid-template-columns:1fr;gap:0}}.acta-card{{display:grid;grid-template-columns:minmax(190px,.85fr) minmax(0,1.6fr);column-gap:22px;align-items:start;padding:14px 0;border:0;border-top:1px solid #edf1eb;border-radius:0;background:transparent}}
.acta-title{{grid-column:1;grid-row:1;align-items:flex-start;flex-direction:column;gap:8px}}.acta-title h4{{font-size:13px;line-height:1.4}}
.acta-badges{{grid-column:1;grid-row:2;display:grid;gap:5px;margin:10px 0 0;padding:0;border:0}}
.acta-badges>span{{justify-content:space-between;font-size:10px}}.acta-card h5{{grid-column:2;grid-row:1;margin:0 0 11px;font-size:9px;letter-spacing:.1em}}
.timeline{{grid-column:2;grid-row:2;display:grid;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));gap:8px;padding:0}}
.timeline::before{{display:none}}.event{{display:flex;min-height:51px;gap:8px;padding:9px 10px;border:1px solid #e4ebe3;border-radius:8px;background:#fff}}
.event-dot{{width:9px;height:9px;margin-top:3px}}.event-body{{display:block}}.event-body strong{{display:block;font-size:10px}}.event-body time{{display:block;margin-top:3px;font-size:9px}}
.event-empty{{grid-column:1/-1;padding:10px 12px;border:1px dashed #d7e0d8;border-radius:8px;font-size:10px}}
.reason{{grid-column:1/-1;margin-top:9px}}.drive-section{{margin-top:24px;padding:17px 19px;border-color:var(--line);border-radius:12px;box-shadow:0 4px 16px #17362a08}}
.drive-section h2{{font-size:15px}}.drive-section>p{{font-size:10px}}.drive-item{{padding:11px 12px;border:1px solid #e9eee8;border-radius:8px;background:#fff;font-size:11px}}
.drive-item button{{border-color:#cfdbd0;border-radius:7px;padding:8px 11px;font-size:10px}}.footer-note{{font-size:10px}}
@media(max-width:850px){{.shell{{grid-template-columns:68px minmax(0,1fr)}}.sidebar{{align-items:center;padding:20px 8px}}.side-brand{{padding:0 0 28px}}.side-brand>div:last-child,.nav-caption,.side-nav a span,.sidebar-foot{{display:none}}.side-nav a{{justify-content:center;width:44px;height:44px;padding:0;font-size:0}}.side-nav a::before{{width:9px;height:9px}}.workspace{{padding:22px 24px 40px}}}}
@media(max-width:600px){{.shell{{display:block}}.sidebar{{position:static;width:100%;height:auto;flex-direction:row;justify-content:space-between;padding:10px 15px}}.side-brand{{padding:0}}.side-brand .brand-icon{{width:34px;height:34px}}.side-nav{{display:flex}}.side-nav a{{width:36px;height:36px}}.side-nav a:not(.active){{display:none}}.workspace{{padding:17px 15px 34px}}.topbar{{margin-bottom:25px}}.sync-btn{{padding:9px 10px;font-size:10px}}.metrics{{margin-bottom:24px}}.metric{{min-height:72px;padding:11px 9px}}.metric strong{{font-size:22px}}.metric small{{font-size:8px}}.metric span{{font-size:9px}}.listing-head,.section-heading{{align-items:stretch;flex-direction:column}}.search input{{width:100%}}.case-heading{{padding:16px}}.case-heading h2{{font-size:21px}}.case-facts{{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;padding:12px 15px}}.case-facts>div:nth-child(3){{padding-left:0;border-left:0}}.journey,.actas-section{{padding:15px}}.phase-track{{grid-template-columns:repeat(4,minmax(0,1fr));gap:5px}}.phase{{padding-right:3px}}.phase-label strong{{font-size:9px}}.phase-label small{{display:none}}.phase:not(:last-child)::after{{left:25px;width:calc(100% - 25px)}}.acta-card{{grid-template-columns:1fr;gap:11px}}.acta-title,.acta-badges,.acta-card h5,.timeline{{grid-column:1;grid-row:auto}}.acta-title{{flex-direction:row;align-items:center}}.acta-badges{{margin-top:0}}.timeline{{grid-template-columns:1fr}}.event{{min-height:auto}}.drive-item{{align-items:flex-start;flex-direction:column}}}}
.portal-check{{margin:12px 22px 0;padding:13px 15px;border:1px solid #e5d29f;border-radius:10px;background:#fff8e9;color:#554719}}.portal-check.match{{border-color:#c8e0cf;background:#f1f8f2;color:#244b35}}.portal-check-head{{display:flex;justify-content:space-between;gap:12px;align-items:center}}.portal-check-head .eyebrow{{margin-bottom:3px}}.portal-check-head strong{{font-size:12px}}.portal-check-head time{{color:var(--sub);font-size:9px}}.portal-check-grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:10px;padding-top:10px;border-top:1px solid #dfd9c5}}.portal-check.match .portal-check-grid{{border-color:#d7e8da}}.portal-check-grid span,.portal-check-grid strong,.portal-actas span,.portal-actas strong{{display:block}}.portal-check-grid span,.portal-actas span{{color:var(--sub);font-size:9px}}.portal-check-grid strong,.portal-actas strong{{margin-top:3px;color:var(--text);font-size:10px;overflow-wrap:anywhere}}.portal-actas{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:10px;padding-top:9px;border-top:1px solid #dfd9c5}}@media(max-width:600px){{.portal-check{{margin:10px 15px 0}}.portal-check-grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}.portal-check-head{{align-items:flex-start;flex-direction:column}}}}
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
<section class="drive-section" id="drive-title"><h2>Excel en Drive</h2><p>La sincronización importa planillas. Los adjuntos referenciados aún no se descargan automáticamente.</p>
<ul class="drive-list">{excel_items or '<li class="empty">No hay Excel sincronizados.</li>'}</ul></section>
<p class="footer-note">Torre de Control · InfraccionesBA. Consulta estados y evidencias registradas.</p></main></div>
<script src="/assets/torre-motion.js" defer></script>
<script>async function importar(id){{const r=await fetch('/api/cola/importar?file_id='+encodeURIComponent(id),{{method:'POST'}});alert(JSON.stringify(await r.json()));location.reload()}}
async function sincronizarDrive(){{const boton=document.getElementById('sync-drive');const estado=document.getElementById('sync-status');boton.disabled=true;estado.textContent='Actualizando Drive y validando planillas…';try{{const respuesta=await fetch('/api/drive/sync',{{method:'POST',headers:{{Accept:'application/json'}}}});if(!respuesta.ok)throw new Error();const datos=await respuesta.json();estado.textContent=`${{datos.archivos_procesados}} Excel · ${{datos.casos_importados}} actas nuevas · ${{datos.casos_bloqueados}} bloqueadas · ${{datos.filas_requieren_revision}} para revisar`;window.setTimeout(()=>location.reload(),1800)}}catch{{estado.textContent='No se pudo sincronizar. Revisá Drive, su configuración y los registros.';boton.disabled=false}}}}</script>
</html>"""
