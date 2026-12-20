from dataclasses import dataclass
from .domain import Caso, Estado, Portal
from .store import Store


@dataclass(frozen=True)
class Resultado:
    estado: Estado
    codigo: str
    por_acta: dict[str, Estado]


def procesar(caso: Caso, portal: Portal, store: Store, *, habilitar_envio: bool = False) -> Resultado:
    """Núcleo de ejecución. El modo por defecto nunca presenta."""
    def resultado(estado: Estado, codigo: str, *, persistir: bool = False) -> Resultado:
        estados = dict.fromkeys(caso.actas, estado)
        if persistir:
            store.marcar(caso, estados)
        return Resultado(estado, codigo, estados)

    errores = caso.errores()
    if errores:
        return resultado(Estado.BLOQUEADO, errores[0])
    if not habilitar_envio:
        return resultado(Estado.BLOQUEADO, "ENVIO_DESHABILITADO")
    if not store.reservar(caso):
        return Resultado(Estado.REVISAR, "ACTA_REGISTRADA_NO_REENVIAR",
                         {a: Estado(store.estado(a)) if store.estado(a) else Estado.REVISAR for a in caso.actas})
    en_envio = False
    try:
        actas = portal.consultar(caso)
        matches = {a.id_acta: a for a in actas if a.id_acta in caso.actas}
        if (set(matches) != set(caso.actas)
                or sum(a.id_acta in caso.actas for a in actas) != len(caso.actas)
                or any(a.patente.upper() != caso.patente.upper() or not a.elegible
                       for a in matches.values())):
            return resultado(Estado.REVISAR, "SELECCION_NO_ELEGIBLE", persistir=True)
        portal.preparar(caso)
        store.marcar(caso, dict.fromkeys(caso.actas, Estado.ENVIANDO))
        en_envio = True
        portal.enviar(caso)
        verificacion = portal.verificar(caso)
        estados = {a: Estado.PRESENTADO if verificacion.get(a) is True else Estado.REVISAR
                   for a in caso.actas}
        store.marcar(caso, estados)
        completo = all(e == Estado.PRESENTADO for e in estados.values())
        return Resultado(Estado.PRESENTADO if completo else Estado.REVISAR,
                         "VERIFICADO" if completo else "VERIFICACION_INCOMPLETA", estados)
    except Exception:
        return resultado(Estado.REVISAR if en_envio else Estado.ERROR,
                         "ENVIO_INCIERTO" if en_envio else "FALLO_PREVIO_AL_ENVIO",
                         persistir=True)
    finally:
        try:
            portal.cerrar()
        except Exception:
            pass  # No alterar el resultado ya persistido por fallo de cierre.
