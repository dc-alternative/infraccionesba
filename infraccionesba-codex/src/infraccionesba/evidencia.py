"""Evidencia privada y sin datos de acceso para el flujo de descargo."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re


def carpeta(base, caso_id, acta):
    referencia = hashlib.sha256(f"{caso_id}\0{acta}".encode("utf8")).hexdigest()[:20]
    ruta = Path(base) / referencia
    ruta.mkdir(parents=True, exist_ok=True)
    if ruta.is_symlink():
        raise ValueError("CARPETA_EVIDENCIA_INVALIDA")
    return ruta


def registrar(ruta, etapa, resultado, acta, archivos=(), captura=None):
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
