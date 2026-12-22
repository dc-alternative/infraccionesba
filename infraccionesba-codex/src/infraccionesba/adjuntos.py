"""Preparación local de documentos. Sin acceso al navegador ni a la red."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from PIL import Image

from .lote import documentos


@dataclass(frozen=True, repr=False)
class Archivo:
    ruta: Path
    sha256: str
    rol: str = ""

    def verificar(self):
        if self.ruta.is_symlink() or digest(self.ruta) != self.sha256:
            raise ValueError("ADJUNTO_MODIFICADO")


def digest(ruta):
    with ruta.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def poppler(programa, *args):
    ejecutable = shutil.which(programa)
    if not ejecutable:
        raise ValueError("FALTA_POPPLER")
    try:
        return subprocess.run(
            [ejecutable, *args], check=True, timeout=120, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout.decode("utf8", errors="replace")
    except subprocess.TimeoutExpired:
        raise ValueError("PDF_TIEMPO_AGOTADO") from None
    except subprocess.CalledProcessError:
        raise ValueError("PDF_INVALIDO_O_PROTEGIDO") from None


def paginas(pdf):
    info = poppler("pdfinfo", pdf)
    cantidad = re.search(r"^Pages:\s+(\d+)\s*$", info, re.M)
    if not cantidad or not int(cantidad[1]) or not re.search(r"^Encrypted:\s+no\b", info, re.M):
        raise ValueError("PDF_INVALIDO_O_PROTEGIDO")
    return int(cantidad[1])


def validar_jpg(ruta):
    try:
        with Image.open(ruta) as imagen:
            if imagen.format != "JPEG":
                raise ValueError("IMAGEN_NO_JPEG")
            imagen.load()
    except (OSError, Image.DecompressionBombError):
        raise ValueError("JPEG_INVALIDO") from None


def convertir(pdf, destino, prefijo, cantidad):
    poppler("pdftoppm", "-jpeg", "-jpegopt", "quality=94", "-scale-to", "3508",
            pdf, destino / prefijo)
    por_numero = {}
    for imagen in destino.glob(f"{prefijo}-*.jpg"):
        numero = int(imagen.stem.rsplit("-", 1)[1])
        if numero in por_numero:
            raise ValueError("PAGINA_DUPLICADA")
        por_numero[numero] = imagen
    if sorted(por_numero) != list(range(1, cantidad + 1)):
        raise ValueError("CONVERSION_INCOMPLETA")
    for numero in sorted(por_numero):
        imagen = por_numero[numero]
        validar_jpg(imagen)
        yield imagen


def preparar_archivos(base, caso, formato="jpg", salida=Path("var/adjuntos")):
    if formato not in ("jpg", "original"):
        raise ValueError("FORMATO_INVALIDO")
    if not caso.autorizado or len(caso.actas) != 1 or not caso.patente:
        raise ValueError("SELECCION_INVALIDA")
    if not caso.adjuntos:
        raise ValueError("FALTAN_ADJUNTOS")
    fuentes = list(documentos(base, caso))
    salida.mkdir(parents=True, exist_ok=True)
    final = salida / uuid4().hex
    resultado = []
    roles = ("descargo", "dni", "cedula") if len(fuentes) == 3 else ()
    with TemporaryDirectory(dir=salida) as temporal:
        raiz = Path(temporal)
        paquete = raiz / "paquete"
        paquete.mkdir(mode=0o700)
        vistos = set()
        for indice, fuente in enumerate(fuentes, 1):
            rol = roles[indice - 1] if roles else f"adjunto_{indice}"
            extension = fuente.suffix.lower()
            if extension not in (".jpg", ".jpeg", ".pdf"):
                raise ValueError("FORMATO_INVALIDO")
            prefijo = f"doc-{indice:04d}"
            copia = raiz / (prefijo + extension)
            shutil.copyfile(fuente, copia)
            firma = digest(copia)
            if firma in vistos:
                raise ValueError("DOCUMENTO_DUPLICADO")
            vistos.add(firma)
            if extension == ".pdf":
                cantidad = paginas(copia)
                if formato == "jpg":
                    for jpg in convertir(copia, paquete, prefijo, cantidad):
                        resultado.append(Archivo(final / jpg.name, digest(jpg), rol))
                    continue
            else:
                validar_jpg(copia)
            copia.rename(paquete / copia.name)
            resultado.append(Archivo(final / copia.name, firma, rol))
        paquete.rename(final)
    return tuple(resultado)
