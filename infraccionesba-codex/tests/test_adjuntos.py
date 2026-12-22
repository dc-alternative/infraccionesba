import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from infraccionesba.adjuntos import comprimir_jpeg, preparar_archivos
from infraccionesba.descargo import cargar_en_control
from infraccionesba.domain import Caso, ROLES_ADJUNTOS_CARAS, ROLES_ADJUNTOS_IDENTIDAD_COMBINADA


class AdjuntosTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.docs = self.base / "documentos"
        self.docs.mkdir()
        self.caso = Caso("TEST", "AA000AA", "00000000", "00000000000", "F",
                         ("A1",), "FICTICIO", ("escrito.pdf", "frente.jpg"), True)
        (self.docs / "escrito.pdf").write_bytes(b"%PDF-ficticio")
        Image.new("RGB", (12, 12), "white").save(self.docs / "frente.jpg")
        self.salida = self.base / "salida"

    def preparar(self, formato="jpg"):
        return preparar_archivos(self.base, self.caso, formato, self.salida)

    @staticmethod
    def render(programa, *args):
        if programa == "pdfinfo":
            return "Pages: 10\nEncrypted: no\n"
        for n in reversed(range(1, 11)):
            Image.new("RGB", (10, 10), "blue").save(f"{args[-1]}-{n}.jpg")

    @patch("infraccionesba.adjuntos.poppler")
    def test_orden_y_carga(self, poppler):
        poppler.side_effect = self.render
        archivos = self.preparar()
        self.assertEqual([a.ruta.name for a in archivos],
                         [f"doc-0001-{i}.jpg" for i in range(1, 11)] + ["doc-0002.jpg"])
        control = MagicMock()
        control.page.url = "https://infraccionesba.gba.gob.ar/mi-web"
        control.count.return_value = 1
        control.get_attribute.side_effect = {"accept": "image/jpeg", "type": "file", "multiple": ""}.get
        cargar_en_control(control, archivos, lambda enviados: enviados == archivos)
        control.set_input_files.assert_called_once_with([a.ruta.resolve() for a in archivos])
        archivos[0].ruta.write_bytes(b"cambio")
        with self.assertRaisesRegex(ValueError, "ADJUNTO_MODIFICADO"):
            cargar_en_control(control, archivos, lambda _: True)
        control.set_input_files.assert_called_once()

    @patch("infraccionesba.adjuntos.poppler")
    def test_original_e_incompleto(self, poppler):
        poppler.return_value = "Pages: 2\nEncrypted: no\n"
        with self.assertRaisesRegex(ValueError, "CONVERSION_INCOMPLETA"):
            self.preparar()
        self.assertEqual(list(self.salida.iterdir()), [])
        originales = self.preparar("original")
        self.assertEqual(originales[0].ruta.read_bytes(), (self.docs / "escrito.pdf").read_bytes())
        self.assertEqual(len(originales), 2)

    def test_rechaza_ruta_externa_y_falta_de_permiso(self):
        for cambios in (dict(autorizado=False), dict(adjuntos=("../otro.pdf",)), dict(adjuntos=())):
            with self.assertRaises(ValueError):
                preparar_archivos(self.base, replace(self.caso, **cambios), salida=self.salida)

    def test_prepara_cuatro_fotos_individuales_en_orden_de_caras(self):
        nombres = ("descargo.jpg", "dni-frente.jpg", "dni-dorso.jpg",
                   "cedula-frente.jpg", "cedula-dorso.jpg")
        for index, nombre in enumerate(nombres):
            Image.new("RGB", (12, 12), (index * 37, 120, 220 - index * 29)).save(
                self.docs / nombre)
        caso = replace(self.caso, adjuntos=nombres, roles_adjuntos=ROLES_ADJUNTOS_CARAS)
        archivos = preparar_archivos(self.base, caso, "original", self.salida)
        self.assertEqual(tuple(a.rol for a in archivos), ROLES_ADJUNTOS_CARAS)
        self.assertEqual(tuple(a.ruta.name for a in archivos), tuple(
            f"doc-{index:04d}.jpg" for index in range(1, 6)))

    def test_admite_dos_imagenes_combinadas_y_rechaza_pdf_en_cara_identidad(self):
        for index, nombre in enumerate(("descargo.jpg", "frente-combinado.jpg",
                                        "dorso-combinado.jpg")):
            Image.new("RGB", (12, 12), (index * 53, 100, 200 - index * 41)).save(
                self.docs / nombre)
        caso = replace(self.caso,
                       adjuntos=("descargo.jpg", "frente-combinado.jpg", "dorso-combinado.jpg"),
                       roles_adjuntos=ROLES_ADJUNTOS_IDENTIDAD_COMBINADA)
        archivos = preparar_archivos(self.base, caso, "original", self.salida)
        self.assertEqual(tuple(a.rol for a in archivos), ROLES_ADJUNTOS_IDENTIDAD_COMBINADA)

        (self.docs / "frente-combinado.jpg").rename(self.docs / "frente-combinado.pdf")
        invalid = replace(caso, adjuntos=("descargo.jpg", "frente-combinado.pdf",
                                          "dorso-combinado.jpg"))
        with self.assertRaisesRegex(ValueError, "FOTO_IDENTIDAD_DEBE_SER_JPEG"):
            preparar_archivos(self.base, invalid, "original", self.salida)

    def test_comprime_jpeg_bajo_limite_del_portal_sin_tocar_original(self):
        origen = self.docs / "grande.jpg"
        Image.effect_noise((3000, 2000), 80).convert("RGB").save(
            origen, quality=95)
        bytes_originales = origen.read_bytes()
        destino = self.docs / "copia.jpg"
        destino.write_bytes(bytes_originales)
        comprimir_jpeg(destino)
        self.assertLessEqual(destino.stat().st_size, 480_000)
        self.assertEqual(origen.read_bytes(), bytes_originales)
        with Image.open(destino) as imagen:
            imagen.verify()
            self.assertLessEqual(max(imagen.size), 1600)

    @patch("infraccionesba.adjuntos.poppler")
    @patch("infraccionesba.adjuntos.MAX_PAQUETE_PORTAL_BYTES", 1)
    def test_paquete_demasiado_grande_se_rechaza_antes_de_publicarlo(self, poppler):
        poppler.side_effect = self.render
        with self.assertRaisesRegex(ValueError, "PAQUETE_SUPERA_LIMITE_PREVENTIVO"):
            self.preparar()
        self.assertEqual(list(self.salida.iterdir()), [])
