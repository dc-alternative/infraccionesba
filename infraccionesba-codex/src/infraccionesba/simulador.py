from .domain import Acta, Caso


class PortalSimulado:
    def __init__(self, actas: list[Acta], *, fallo_envio: bool = False,
                 verificadas: set[str] | None = None):
        self.actas = actas
        self.fallo_envio = fallo_envio
        self.verificadas = verificadas
        self.envios = 0
        self.preparado = False

    def consultar(self, caso: Caso) -> list[Acta]:
        return self.actas

    def preparar(self, caso: Caso) -> None:
        self.preparado = True

    def enviar(self, caso: Caso) -> None:
        if not self.preparado:
            raise RuntimeError("NO_PREPARADO")
        self.envios += 1
        if self.fallo_envio:
            raise TimeoutError("SIMULADO")

    def verificar(self, caso: Caso) -> dict[str, bool]:
        confirmadas = set(caso.actas) if self.verificadas is None else self.verificadas
        return {a: a in confirmadas for a in caso.actas}

    def cerrar(self) -> None:
        self.preparado = False
