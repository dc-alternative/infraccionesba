import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from infraccionesba.evidencia import carpeta, registrar


class EvidenciaTest(unittest.TestCase):
    def test_guarda_captura_y_manifiesto_sin_identidad(self):
        with tempfile.TemporaryDirectory() as temp:
            destino=carpeta(Path(temp),"CASO-INTERNO","ACTA-TEST-001")
            self.assertNotIn("CASO-INTERNO",str(destino))
            pagina=MagicMock()
            manifiesto=registrar(destino,"02_acta_seleccionada","VALIDADA",
                                 "ACTA-TEST-001",captura=pagina)
            pagina.screenshot.assert_called_once()
            datos=json.loads(manifiesto.read_text(encoding="utf8"))
            self.assertEqual(datos["eventos"][0]["resultado"],"VALIDADA")
            self.assertEqual(datos["eventos"][0]["captura"],"02_acta_seleccionada.png")
            texto=manifiesto.read_text(encoding="utf8")
            self.assertNotIn("numero_tramite",texto)
            self.assertNotIn("dni",texto)

    def test_rechaza_etapa_fuera_del_esquema(self):
        with tempfile.TemporaryDirectory() as temp:
            destino=carpeta(Path(temp),"CASO","ACTA")
            with self.assertRaisesRegex(ValueError,"ETAPA_EVIDENCIA_INVALIDA"):
                registrar(destino,"ruta/con-datos","OK","ACTA")


if __name__ == "__main__":
    unittest.main()
