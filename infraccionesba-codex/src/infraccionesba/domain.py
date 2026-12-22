from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


ROLES_ADJUNTOS_DOCUMENTOS = ("descargo", "dni", "cedula")
ROLES_ADJUNTOS_IDENTIDAD_COMBINADA = (
    "descargo", "dni_cedula_frente", "dni_cedula_dorso")
ROLES_ADJUNTOS_CARAS = (
    "descargo", "dni_frente", "dni_dorso", "cedula_frente", "cedula_dorso")
ROLES_IMAGEN_IDENTIDAD = frozenset((
    "dni_cedula_frente", "dni_cedula_dorso", "dni_frente", "dni_dorso",
    "cedula_frente", "cedula_dorso"))
FORMATOS_ROLES_ADJUNTOS = (
    ROLES_ADJUNTOS_DOCUMENTOS,
    ROLES_ADJUNTOS_IDENTIDAD_COMBINADA,
    ROLES_ADJUNTOS_CARAS,
)


def roles_para_cantidad_adjuntos(cantidad: int) -> tuple[str, ...]:
    """Infers only the established 3-document or 5-side ordering."""
    if cantidad == len(ROLES_ADJUNTOS_DOCUMENTOS):
        return ROLES_ADJUNTOS_DOCUMENTOS
    if cantidad == len(ROLES_ADJUNTOS_CARAS):
        return ROLES_ADJUNTOS_CARAS
    return ()


class Estado(StrEnum):
    PROCESANDO = "PROCESANDO"
    ENVIANDO = "ENVIANDO"
    PRESENTADO = "PRESENTADO"
    REVISAR = "REVISAR"
    ERROR = "ERROR"
    BLOQUEADO = "BLOQUEADO"


@dataclass(frozen=True)
class Caso:
    id_caso: str
    patente: str
    dni: str = field(repr=False)
    numero_tramite: str = field(repr=False)
    sexo: str = field(repr=False)
    actas: tuple[str, ...] = field(repr=False)
    motivo: str = field(repr=False)
    adjuntos: tuple[str, ...] = field(repr=False)
    autorizado: bool = False
    causas_esperadas_portal: str = ""
    deuda_objetivo: str = ""
    cantidad_causas_objetivo: str = ""
    roles_adjuntos: tuple[str, ...] = field(default=(), repr=False)

    def errores(self) -> tuple[str, ...]:
        errors = []
        if not all((self.id_caso, self.patente, self.dni, self.numero_tramite,
                    self.sexo, self.actas, self.motivo, self.adjuntos)):
            errors.append("DATOS_FALTANTES")
        if not all(v.isascii() and v.isdigit() for v in (self.dni, self.numero_tramite)):
            errors.append("DOCUMENTO_FORMATO")
        if len(set(self.actas)) != len(self.actas) or any(not a for a in self.actas):
            errors.append("ACTAS_INVALIDAS")
        if len(set(self.adjuntos)) != len(self.adjuntos):
            errors.append("ADJUNTOS_DUPLICADOS")
        if (self.roles_adjuntos and
                (self.roles_adjuntos not in FORMATOS_ROLES_ADJUNTOS or
                 len(self.roles_adjuntos) != len(self.adjuntos))):
            errors.append("ADJUNTOS_INVALIDOS")
        if not self.autorizado:
            errors.append("SIN_AUTORIZACION")
        return tuple(errors)


@dataclass(frozen=True)
class Acta:
    id_acta: str
    patente: str
    elegible: bool


class Portal(Protocol):
    def consultar(self, caso: Caso) -> list[Acta]: ...
    def preparar(self, caso: Caso) -> None: ...
    def enviar(self, caso: Caso) -> None: ...
    def verificar(self, caso: Caso) -> dict[str, bool]: ...
    def cerrar(self) -> None: ...
