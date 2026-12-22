import argparse
import sqlite3
from zipfile import BadZipFile
from .lote import generar, aprobar, simular
from pathlib import Path
from openpyxl import Workbook
from .domain import Acta
from .excel import CAMPOS, leer_casos
from .simulador import PortalSimulado
from .store import Store
from .worker import procesar


def demo(work_dir: Path) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    excel = work_dir / "entrada_simulada.xlsx"
    db = work_dir / "simulacion.sqlite"
    book = Workbook()
    hoja = book.active
    hoja.title = "Casos"
    hoja.append(CAMPOS)
    hoja.append(("DEMO-001", "AA000AA", "00000000", "00000000000", "F",
                 "ACTA-DEMO-01;ACTA-DEMO-02", "MOTIVO-FICTICIO", "DOC-FICTICIO", "SI"))
    book.save(excel)
    book.close()
    store = Store(db)
    try:
        for caso in leer_casos(excel):
            portal = PortalSimulado([Acta(a, caso.patente, True) for a in caso.actas])
            # Solo el adaptador simulado se habilita desde la CLI.
            result = procesar(caso, portal, store, habilitar_envio=True)
            print(f"SIMULACIÓN: {result.estado} / {result.codigo}; envíos virtuales={portal.envios}")
    finally:
        store.cerrar()


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulador local y acceso interactivo a InfraccionesBA")
    acciones = {"demo": demo, "generar": generar, "aprobar": aprobar, "simular": simular}
    parser.add_argument("comando", choices=[*acciones, "portal", "adjuntos"])
    parser.add_argument("--formato", choices=["jpg", "original"])
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--excel", type=Path)
    parser.add_argument("--caso")
    parser.add_argument("--iniciar-sesion", action="store_true")
    parser.add_argument("--preparar", action="store_true", help="Agregar una sola acta y detenerse en Descargos")
    parser.add_argument("--enviar", action="store_true",
                        help="Adjuntar y verificar documentos, detenerse antes de confirmar")
    parser.add_argument("--confirmar-final", action="store_true",
                        help="Hacer las dos confirmaciones interactivas, solo con --enviar")
    args = parser.parse_args()
    if args.preparar and not (args.comando == "portal" and args.excel and args.iniciar_sesion):
        parser.error("--preparar requiere portal, --excel e --iniciar-sesion.")
    if args.enviar and not (args.preparar and args.comando == "portal"):
        parser.error("--enviar requiere portal --preparar.")
    if args.confirmar_final and not args.enviar:
        parser.error("--confirmar-final requiere --enviar.")
    if args.formato and not (args.comando == "adjuntos" or args.preparar):
        parser.error("--formato requiere adjuntos o portal --preparar.")
    if args.comando == "adjuntos" and (not args.excel or args.iniciar_sesion):
        parser.error("adjuntos requiere --excel y funciona sin iniciar sesión.")
    if args.comando not in ("portal", "adjuntos") and (args.excel or args.caso or args.iniciar_sesion):
        parser.error("Las opciones de acceso requieren el comando portal.")
    base = args.work_dir or Path("var/demo" if args.comando == "demo" else "var/lote")
    try:
        if args.comando == "adjuntos":
            from .adjuntos import preparar_archivos
            identificador = (args.caso or input("ID del caso: ")).strip()
            caso = next((c for c in leer_casos(args.excel)
                         if c.id_caso and c.id_caso == identificador), None)
            if caso is None:
                raise ValueError("CASO_NO_ENCONTRADO")
            archivos = preparar_archivos(args.excel.parent, caso, args.formato or "jpg",
                                          args.work_dir or Path("var/adjuntos"))
            print(f"Preparados {len(archivos)} archivos. Carpeta: {archivos[0].ruta.parent}")
            return
        if args.comando == "portal":
            from .navegador import abrir, seleccionar_acceso
            if args.excel is None and (args.caso is not None or args.iniciar_sesion):
                parser.error("Falta --excel.")
            caso = None
            if args.excel:
                identificador = args.caso or input("ID del caso: ")
                caso = seleccionar_acceso(args.excel, identificador)
            if args.preparar and (len(caso.actas) != 1 or not caso.patente):
                parser.error("La preparación requiere una sola acta y su patente.")
            if args.preparar and (not caso.causas_esperadas_portal or not caso.deuda_objetivo
                                  or not caso.cantidad_causas_objetivo
                                  or not caso.roles_adjuntos):
                parser.error("La preparación requiere conteos, deuda objetivo y un paquete documental admitido.")
            archivos = ()
            if args.preparar and (caso.adjuntos or args.formato):
                from .adjuntos import preparar_archivos
                archivos = preparar_archivos(args.excel.parent, caso, args.formato or "jpg")
                print(f"Preparados {len(archivos)} archivos en {archivos[0].ruta.parent}")
            abrir(caso, args.iniciar_sesion, args.preparar, archivos,
                  enviar=args.enviar, confirmar_final=args.confirmar_final)
            return
        acciones[args.comando](base)
    except FileExistsError:
        parser.error("Ya existe el lote o su aprobación. Usá simular para repetir.")
    except ValueError as exc:
        import re
        mensaje = str(exc)
        parser.error(mensaje if re.fullmatch(r"[A-Z_]+( fila [0-9]+( campo [a-z_]+)?)?", mensaje)
                     else "DATOS_INVALIDOS")
    except (OSError, sqlite3.Error, BadZipFile, KeyError, AttributeError):
        parser.error("Revisá archivos, permisos y formato. Cerrá el Excel de resultados si está abierto.")


if __name__ == "__main__":
    main()
