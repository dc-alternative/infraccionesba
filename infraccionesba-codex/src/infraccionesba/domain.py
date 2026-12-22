from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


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

    def errores(self) -> tuple[str, ...]:
        errors = []
        if not all((self.id_caso, self.patente, self.dni, self.numero_tramite,
                    self.sexo, self.actas, self.motivo, self.adjuntos)):
            errors.append("DATOS_FALTANTES")
        if not all(v.isascii() and v.isdigit() for v in (self.dni, self.numero_tramite)):
            errors.append("DOCUMENTO_FORMATO")
        if len(set(self.actas)) != len(self.actas) or any(not a for a in self.actas):
            errors.append("ACTAS_INVALIDAS")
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
