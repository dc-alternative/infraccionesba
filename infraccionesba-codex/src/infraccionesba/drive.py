"""Adaptador de solo lectura para una carpeta Drive configurada."""
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

SCOPE = ["https://www.googleapis.com/auth/drive.readonly"]


def cliente():
    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
    except ImportError:
        raise RuntimeError("Instalá la opción integrations del paquete") from None
    archivo = Path(os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
    if archivo.is_symlink() or not archivo.is_file():
        raise ValueError("CREDENCIAL_DRIVE_INVALIDA")
    return build("drive", "v3", credentials=Credentials.from_service_account_file(
        str(archivo), scopes=SCOPE), cache_discovery=False)


def listar(servicio, folder_id=None):
    folder_id = folder_id or os.environ.get("DRIVE_FOLDER_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", folder_id):
        raise ValueError("DRIVE_FOLDER_ID_INVALIDO")
    token, salida = None, []
    while True:
        pagina = servicio.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            pageSize=100, pageToken=token, spaces="drive",
            includeItemsFromAllDrives=True, supportsAllDrives=True,
            fields="nextPageToken,files(id,name,mimeType,size,modifiedTime,md5Checksum,parents)"
        ).execute()
        salida.extend(pagina.get("files", []))
        token = pagina.get("nextPageToken")
        if not token:
            return salida


def descargar(servicio, file_id, carpeta, max_bytes=50_000_000):
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", file_id):
        raise ValueError("DRIVE_FILE_ID_INVALIDO")
    folder_id = os.environ.get("DRIVE_FOLDER_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", folder_id):
        raise ValueError("DRIVE_FOLDER_ID_INVALIDO")
    meta = servicio.files().get(
        fileId=file_id, supportsAllDrives=True,
        fields="id,name,mimeType,size,md5Checksum,parents").execute()
    nombre = Path(meta["name"]).name
    tipos = {".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
             ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    if (nombre != meta["name"] or nombre in ("", ".", "..")
            or meta.get("mimeType") != tipos.get(Path(nombre).suffix.lower())
            or folder_id not in meta.get("parents", [])):
        raise ValueError("DRIVE_ARCHIVO_INVALIDO")
    size = int(meta.get("size", 0))
    if not size or size > max_bytes:
        raise ValueError("DRIVE_TAMANO_INVALIDO")
    from googleapiclient.http import MediaIoBaseDownload
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / nombre
    if destino.exists() or destino.is_symlink():
        raise FileExistsError("DESTINO_EXISTENTE")
    request = servicio.files().get_media(fileId=file_id, supportsAllDrives=True)
    with NamedTemporaryFile(dir=carpeta, delete=False) as temporal:
        try:
            downloader = MediaIoBaseDownload(temporal, request, chunksize=1024 * 1024)
            terminado = False
            while not terminado:
                _, terminado = downloader.next_chunk()
                if temporal.tell() > max_bytes:
                    raise ValueError("DRIVE_TAMANO_INVALIDO")
            temporal.flush()
            os.fsync(temporal.fileno())
            if temporal.tell() != size:
                raise ValueError("DRIVE_DESCARGA_INCOMPLETA")
            temporal.close()
            os.replace(temporal.name, destino)
        except Exception:
            Path(temporal.name).unlink(missing_ok=True)
            raise
    return destino, meta


def exportar_google_sheet(servicio, file_id, carpeta, max_bytes=50_000_000):
    """Exports one native Google Sheet in the configured folder as an XLSX cache."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", file_id):
        raise ValueError("DRIVE_FILE_ID_INVALIDO")
    folder_id = os.environ.get("DRIVE_FOLDER_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", folder_id):
        raise ValueError("DRIVE_FOLDER_ID_INVALIDO")
    meta = servicio.files().get(
        fileId=file_id, supportsAllDrives=True,
        fields="id,name,mimeType,modifiedTime,parents").execute()
    if (meta.get("mimeType") != "application/vnd.google-apps.spreadsheet"
            or folder_id not in meta.get("parents", [])):
        raise ValueError("DRIVE_ARCHIVO_INVALIDO")
    exportado = servicio.files().export(
        fileId=file_id,
        mimeType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ).execute()
    if not isinstance(exportado, bytes) or not exportado or len(exportado) > max_bytes:
        raise ValueError("DRIVE_EXPORTACION_INVALIDA")
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"{file_id}.xlsx"
    if destino.exists() or destino.is_symlink():
        raise FileExistsError("DESTINO_EXISTENTE")
    with NamedTemporaryFile(dir=carpeta, delete=False) as temporal:
        try:
            temporal.write(exportado)
            temporal.flush()
            os.fsync(temporal.fileno())
            temporal.close()
            os.replace(temporal.name, destino)
        except Exception:
            Path(temporal.name).unlink(missing_ok=True)
            raise
    return destino, meta
