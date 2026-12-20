import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.security import HTTPBasicCredentials
from fastapi import HTTPException
from infraccionesba import web, drive
from infraccionesba.sincronizacion import sincronizar
from infraccionesba.cola import importar, listar
from openpyxl import Workbook


class WebTest(unittest.TestCase):
    def test_auth_required(self):
        with patch.dict(os.environ, {"WEB_USER": "agent", "WEB_PASSWORD": "long-secret"}):
            web.autenticar(HTTPBasicCredentials(username="agent", password="long-secret"))
            with self.assertRaises(HTTPException) as error:
                web.autenticar(HTTPBasicCredentials(username="agent", password="bad"))
            self.assertEqual(error.exception.status_code, 401)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException):
                web.autenticar(HTTPBasicCredentials(username="agent", password="long-secret"))

    def test_api_sanitizes_html_and_reads_db(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "status.sqlite"
            con = __import__("sqlite3").connect(db)
            try:
                con.execute("CREATE TABLE actas(acta, caso, estado, actualizado)")
                con.execute("INSERT INTO actas VALUES(?,?,?,?)",
                            ("<script>", "C1", "REVISAR", "hoy"))
                con.commit()
            finally:
                con.close()
            with patch.object(web, "DB", db):
                self.assertEqual(web.registros()[0]["acta"], "<script>")
                self.assertIn("&lt;script&gt;", web.inicio())

    def test_import_queue_is_idempotent_and_does_not_save_login_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xlsx, db = root / "input.xlsx", root / "state.sqlite"
            book = Workbook()
            sheet = book.active
            sheet.title = "Casos"
            sheet.append(("id_caso","patente","dni","numero_tramite","sexo",
                          "actas","motivo","adjuntos","autorizado"))
            sheet.append(("C1","AA000AA","12345678","00112233445","M",
                          "A1","MOTIVO", "D1.jpg","SI"))
            book.save(xlsx)
            book.close()
            self.assertEqual(importar(db,xlsx,"drive-file-0001")["importados"],1)
            self.assertEqual(importar(db,xlsx,"drive-file-0001")["duplicados"],1)
            self.assertEqual(listar(db)[0]["estado"],"PENDIENTE")
            with closing(__import__("sqlite3").connect(db)) as con:
                columnas = [r[1] for r in con.execute("PRAGMA table_info(trabajos)")]
            self.assertNotIn("dni",columnas)
            self.assertNotIn("numero_tramite",columnas)


class DriveTest(unittest.TestCase):
    def test_folder_listing_paginates_and_sets_shared_drive_flags(self):
        service = MagicMock()
        service.files().list.return_value.execute.side_effect = [
            {"files": [{"id": "file-000000001"}], "nextPageToken": "next"},
            {"files": [{"id": "file-000000002"}]},
        ]
        result = drive.listar(service, "folder-000001")
        self.assertEqual(len(result), 2)
        self.assertTrue(service.files().list.call_args.kwargs["supportsAllDrives"])
        with self.assertRaisesRegex(ValueError, "DRIVE_FOLDER_ID_INVALIDO"):
            drive.listar(service, "x")

    def test_download_checks_folder_before_content(self):
        service = MagicMock()
        service.files().get.return_value.execute.return_value = {
            "id": "file-00000001", "name": "input.xlsx",
            "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "size": "20", "parents": ["other-folder-0001"],
        }
        with patch.dict(os.environ, {"DRIVE_FOLDER_ID": "folder-000001"}):
            with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(
                    ValueError, "DRIVE_ARCHIVO_INVALIDO"):
                drive.descargar(service, "file-00000001", temp)
        service.files().get_media.assert_not_called()

    def test_sync_is_idempotent_and_detects_change(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "run.sqlite"
            listing = [{"id": "file-00000001", "name": "source.xlsx",
                        "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "md5Checksum": "abc", "modifiedTime": "2026-12-01"}]
            service = MagicMock()
            def fetch(_, file_id, folder):
                dest = Path(folder) / "source.xlsx"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"x")
                return dest, {**listing[0], "parents": ["folder-000001"]}
            with patch("infraccionesba.sincronizacion.drive.listar", return_value=listing), \
                 patch("infraccionesba.sincronizacion.drive.descargar",
                       side_effect=fetch):
                first = sincronizar(db, Path(temp) / "inbox", service)
                second = sincronizar(db, Path(temp) / "inbox", service)
            self.assertEqual(len(first["descargados"]), 1)
            self.assertEqual(second["sin_cambios"], 1)


if __name__ == "__main__":
    unittest.main()
