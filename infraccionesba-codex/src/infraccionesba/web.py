"""Panel local de seguimiento sobre los estados persistidos."""
import html
import os
from pathlib import Path
import sqlite3
from fastapi import FastAPI, HTTPException
from fastapi import Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import HTMLResponse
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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/actas", dependencies=[Depends(autenticar)])
def api_actas():
    return {"items": registros()}


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(autenticar)])
def inicio():
    items = registros()
    filas = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(x or ''))}</td>" for x in (
            r["caso"], r["acta"], r["estado"], r["actualizado"])) + "</tr>"
        for r in items)
    return f"""<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Seguimiento</title>
<style>body{{font:16px system-ui;margin:4vw;color:#193b51}}table{{border-collapse:collapse;width:100%}}
th{{background:#233b50;color:white;text-align:left}}td,th{{padding:12px;border-bottom:1px solid #ccd8df}}
.note{{color:#566c7b}}</style><h1>Seguimiento de descargos</h1>
<p class="note">Vista de solo lectura de SQLite. No sincroniza Google Drive ni envía descargos.</p>
<p>{len(items)} actas registradas</p>
<table><thead><tr><th>Caso</th><th>Acta</th><th>Estado</th><th>Actualizado</th></tr></thead>
<tbody>{filas or '<tr><td colspan="4">Aún no hay operaciones registradas.</td></tr>'}</tbody></table>
<p class="note">La autorización, los documentos y los comprobantes requieren configuración de producción.</p>
</html>"""
