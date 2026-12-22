"""Panel local de seguimiento sobre los estados persistidos."""
import html
import os
from pathlib import Path
import sqlite3
from fastapi import FastAPI, HTTPException
from fastapi import Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import HTMLResponse
from fastapi import Query
import secrets
from contextlib import closing

app = FastAPI(title="Seguimiento de descargos")
DB = Path(os.environ.get("INFRACCIONES_DB", "var/operacion.sqlite"))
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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/actas", dependencies=[Depends(autenticar)])
def api_actas():
    return {"items": registros()}


@app.post("/api/drive/sync", dependencies=[Depends(autenticar)])
def api_sincronizar_drive():
    from .sincronizacion import sincronizar
    try:
        return sincronizar(DB, DB.parent / "inbox")
    except (ValueError, KeyError, OSError, RuntimeError):
        raise HTTPException(status_code=503, detail="Sincronización Drive no disponible") from None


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


def agrupar_casos(trabajos, operaciones, historial=()):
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
            "dominio": fila["patente"], "actas": [], "fuentes_drive": set()})["actas"].append(item)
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
                "dominio": "", "actas": [], "fuentes_drive": set()})["actas"].append(item)
        else:
            item["estado_portal"] = fila["estado"]
            item["estado"] = fila["estado"]
            item["actualizado"] = fila["actualizado"] or item["actualizado"]
    for transicion in historial:
        item = por_clave.get((transicion["caso"], transicion["acta"]))
        if item is not None:
            item["historial"].append({"estado": transicion["estado"],
                                      "fecha": transicion["fecha"]})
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
        caso["fases"] = [
            {"nombre": "Excel y validación", "estado": fase_excel},
            {"nombre": "Adjuntos", "estado": "PENDIENTE_INTEGRACION"},
            {"nombre": "Portal", "estado": fase_portal},
            {"nombre": "Evidencia", "estado": "NO_REGISTRADA"},
        ]
        resultado.append(caso)
    return sorted(resultado, key=lambda c: (c["actualizado"], c["id_caso"]), reverse=True)


def casos_seguimiento():
    from .cola import listar
    return agrupar_casos(listar(DB), registros(), transiciones())


@app.get("/api/casos", dependencies=[Depends(autenticar)])
def api_casos():
    return {"items": casos_seguimiento()}


@app.get("/api/casos/{caso_id}", dependencies=[Depends(autenticar)])
def api_detalle_caso(caso_id: str):
    caso = next((x for x in casos_seguimiento() if x["id_caso"] == caso_id), None)
    if caso is None:
        raise HTTPException(status_code=404, detail="Caso no encontrado")
    return caso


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
    items = registros()
    demo_banner = ("<p class='warning'><strong>DEMO LOCAL · DATOS FICTICIOS.</strong> "
                   "Los estados que ves son simulados y no tienen valor oficial.</p>"
                   if os.environ.get("INFRACCIONES_DEMO") == "1" else "")
    filas = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(x or ''))}</td>" for x in (
            r["caso"], r["acta"], r["estado"], r["actualizado"])) + "</tr>"
        for r in items)
    archivos = api_archivos_drive()["items"]
    drive_rows = "".join("<li>" + html.escape(str(r["name"])) + " " +
                         html.escape(str(r.get("modified") or "")) + "</li>"
                         for r in archivos)
    import_buttons = "".join(
        f'<li>{html.escape(str(r["name"]))} '
        f'<button type="button" data-file="{html.escape(str(r["file_id"]), quote=True)}" '
        'onclick="importar(this.dataset.file)">'
        "Validar y poner en cola</button></li>" for r in archivos)
    casos = casos_seguimiento()
    case_cards = []
    for caso in casos:
        acta_rows = "".join(
            "<tr>" + "".join(f"<td>{html.escape(str(acta.get(k) or ''))}</td>"
                              for k in ("acta", "estado_cola", "estado_portal", "estado", "codigo"))
            + f'<td><details><summary>{len(acta["historial"])} cambios</summary><ol>'
            + "".join(f'<li>{html.escape(str(h["estado"]))} · '
                      f'{html.escape(str(h["fecha"] or ""))}</li>' for h in acta["historial"])
            + "</ol></details></td>"
            + "</tr>" for acta in caso["actas"])
        fase_items = "".join(
            f'<li><strong>{html.escape(fase["nombre"])}</strong> '
            f'{html.escape(fase["estado"])}</li>' for fase in caso["fases"])
        case_cards.append(f"""<details class="case" data-search="{html.escape(
            (caso['id_caso']+' '+caso['dominio']).lower(), quote=True)}">
<summary><span><strong>{html.escape(caso['id_caso'])}</strong> · Dominio
{html.escape(caso['dominio'] or '—')}</span><span>{caso['cantidad_actas']} actas ·
<b>{html.escape(caso['estado'])}</b></span></summary>
<p>Último movimiento: {html.escape(caso['actualizado'] or 'Sin fecha registrada')} ·
Fuentes Drive: {caso['fuentes_drive']}</p><h3>Avance por fase</h3><ol>{fase_items}</ol>
<h3>Actas de este caso</h3><div class="scroll"><table><thead><tr><th>Acta objetivo</th>
<th>Validación/cola</th><th>Portal</th><th>Estado visible</th><th>Motivo</th><th>Transiciones</th></tr></thead>
<tbody>{acta_rows}</tbody></table></div></details>""")
    return f"""<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Seguimiento</title>
<style>body{{font:16px system-ui;margin:4vw;color:#193b51}}table{{border-collapse:collapse;width:100%}}
th{{background:#233b50;color:white;text-align:left}}td,th{{padding:12px;border-bottom:1px solid #ccd8df}}
.note{{color:#566c7b}}.case{{border:1px solid #ccd8df;border-radius:10px;padding:12px 18px;margin:12px 0}}
.case summary{{display:flex;justify-content:space-between;gap:20px;cursor:pointer}}
.scroll{{overflow-x:auto}}input{{padding:10px;min-width:260px}}.warning{{background:#fff5d6;padding:14px}}
</style><h1>Seguimiento por caso</h1>
{demo_banner}
<p class="note">Vista de seguimiento. No procesa lotes ni envía descargos.</p>
<p class="warning">El estado de adjuntos, portal y evidencia solo se completa cuando esa fase queda integrada y registrada. Una fase pendiente no significa que se haya ejecutado.</p>
<form method="post" action="/api/drive/sync"><button>Sincronizar Excel desde Drive</button></form>
<h2>Casos</h2><label for="buscar">Buscar caso o dominio</label>
<input id="buscar" type="search" placeholder="ID de caso o dominio">
<p id="conteo">{len(casos)} casos · {sum(c['cantidad_actas'] for c in casos)} actas objetivo</p>
{''.join(case_cards) or '<p>No hay casos importados a la cola.</p>'}
<h2>Actividad registrada por el worker</h2><p>{len(items)} actas con movimiento operativo</p>
<table><thead><tr><th>Caso</th><th>Acta</th><th>Estado</th><th>Actualizado</th></tr></thead>
<tbody>{filas or '<tr><td colspan="4">Aún no hay operaciones registradas.</td></tr>'}</tbody></table>
<h2>Excel descargados de Drive</h2><ul>{drive_rows or '<li>Aún no se sincronizaron archivos.</li>'}</ul>
<h2>Importar a la cola</h2><ul>{import_buttons or '<li>No hay Excel sincronizados.</li>'}</ul>
<script>async function importar(id){{const r=await fetch('/api/cola/importar?file_id='+encodeURIComponent(id),{{method:'POST'}});alert(JSON.stringify(await r.json()));location.reload()}}
document.getElementById('buscar').addEventListener('input',e=>{{const q=e.target.value.toLowerCase();let n=0;document.querySelectorAll('.case').forEach(x=>{{x.hidden=!x.dataset.search.includes(q);if(!x.hidden)n++}});document.getElementById('conteo').textContent=n+' casos visibles'}})</script>
<p class="note">La autorización, los documentos y los comprobantes requieren configuración de producción.</p>
</html>"""
