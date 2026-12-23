import os
import hashlib
import json
import sys
import tempfile
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.security import HTTPBasicCredentials
from fastapi.testclient import TestClient
from fastapi import HTTPException
from infraccionesba import web, drive
from infraccionesba.sincronizacion import sincronizar
from infraccionesba.cola import importar, listar
from infraccionesba.excel import CAMPOS_PRODUCCION
from infraccionesba.domain import Caso
from infraccionesba.consulta import Multa, validar_seleccion
from infraccionesba.store import Store
from decimal import Decimal
from openpyxl import Workbook


class WebTest(unittest.TestCase):
    def test_diagnostico_muestra_motivo_y_captura_privada(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            referencia = hashlib.sha256("C1\0A1".encode()).hexdigest()[:20]
            folder = base / referencia
            folder.mkdir()
            (folder / "99_diagnostico.png").write_bytes(b"png-evidence")
            (folder / "manifiesto.json").write_text(json.dumps({"eventos": [{
                "etapa": "99_diagnostico", "resultado": "CONSULTA_LISTADO:ACTA_AUSENTE",
                "acta": "A1", "fecha_utc": "2026-12-22T10:00:00+00:00",
                "captura": "99_diagnostico.png"}]}), encoding="utf8")
            with patch.object(web, "EVIDENCE_DIR", base):
                detalle = web.diagnostico_acta("C1", "A1")
                self.assertEqual(detalle["motivo"], "CONSULTA_LISTADO:ACTA_AUSENTE")
                self.assertEqual(detalle["captura"],
                                 f"/api/evidencia/{referencia}/99_diagnostico.png")
                with patch.dict(os.environ, {"WEB_USER":"qa", "WEB_PASSWORD":"secret-long"}), \
                     TestClient(web.app) as client:
                    respuesta = client.get(detalle["captura"], auth=("qa", "secret-long"))
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertEqual(respuesta.content, b"png-evidence")
                    self.assertEqual(client.get(detalle["captura"]).status_code, 401)
                datos = json.loads((folder / "manifiesto.json").read_text(encoding="utf8"))
                datos["eventos"].append({"etapa":"07_resultado_portal", "acta":"A1",
                                         "resultado":"PRESENTADO"})
                (folder / "manifiesto.json").write_text(json.dumps(datos), encoding="utf8")
                self.assertIsNone(web.diagnostico_acta("C1", "A1"))
                pdf = b"%PDF-1.7\nprivate backup\n%%EOF\n"
                pdf_name = "AA000AA_A1_175500.00.pdf"
                pdf_path = folder / pdf_name
                pdf_path.write_bytes(pdf)
                datos["eventos"].append({"etapa":"08_pdf_respaldo", "acta":"A1",
                    "resultado":"PDF_RESPALDO_GENERADO", "pdf_respaldo":{
                    "archivo":pdf_name, "bytes":len(pdf),
                    "sha256":hashlib.sha256(pdf).hexdigest(),
                    "fecha_utc":"2026-12-22T10:05:00+00:00"}})
                (folder / "manifiesto.json").write_text(json.dumps(datos), encoding="utf8")
                respaldo = web.respaldo_pdf_acta("C1", "A1")
                self.assertEqual(respaldo["estado"], "GENERADO")
                with patch.dict(os.environ, {"WEB_USER":"qa", "WEB_PASSWORD":"secret-long"}), \
                     patch.object(web, "EVIDENCE_DIR", base), TestClient(web.app) as client:
                    response = client.get(respaldo["archivo"], auth=("qa", "secret-long"))
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["content-type"], "application/pdf")
                    self.assertEqual(response.content, pdf)
                    self.assertEqual(client.get(respaldo["archivo"]).status_code, 401)
                    pdf_path.write_bytes(b"changed")
                    self.assertEqual(web.respaldo_pdf_acta("C1", "A1")["estado"],
                                     "PENDIENTE")
                    self.assertEqual(client.get(respaldo["archivo"],
                                                auth=("qa", "secret-long")).status_code, 404)

    def test_group_tracks_each_case_and_each_target_acta(self):
        jobs=[
            {"caso":"C1","acta":"A1","patente":"AA000AA","estado":"PENDIENTE",
             "codigo":"VALIDADO","fuente":"drive-file-0001","actualizado":"2026-12-21 10:00"},
            {"caso":"C1","acta":"A2","patente":"AA000AA","estado":"PENDIENTE",
             "codigo":"VALIDADO","fuente":"drive-file-0001","actualizado":"2026-12-21 10:00"}]
        ops=[{"caso":"C1","acta":"A1","estado":"PRESENTADO","actualizado":"2026-12-21 11:00"},
             {"caso":"C2","acta":"B1","estado":"PROCESANDO","actualizado":"2026-12-21 11:05"}]
        history=[{"caso":"C1","acta":"A1","estado":"PROCESANDO","fecha":"2026-12-21 10:10"},
                 {"caso":"C1","acta":"A1","estado":"PRESENTADO","fecha":"2026-12-21 11:00"}]
        casos=web.agrupar_casos(jobs,ops,history)
        c1=next(c for c in casos if c["id_caso"]=="C1")
        c2=next(c for c in casos if c["id_caso"]=="C2")
        self.assertEqual(c1["cantidad_actas"],2)
        self.assertEqual(c1["estado"],"REVISAR")
        self.assertEqual(c1["fases"][0]["estado"],"VALIDADO")
        self.assertEqual(c1["fases"][2]["estado"],"REVISAR_ESTADOS_PARCIALES")
        self.assertEqual(c1["fases"][3]["estado"],"NO_REGISTRADA")
        self.assertEqual(len(c1["actas"][0]["historial"]),2)
        self.assertEqual(c2["estado"],"PROCESANDO")

    def test_coincidencia_de_portal_conserva_presentado_en_torre_de_control(self):
        caso_id = "CASO2-AF536FS"
        acta = "02-148-00216570-3"
        trabajos = [{"caso":caso_id,"acta":acta,"patente":"AF536FS",
                     "estado":"PENDIENTE","codigo":"VALIDADO","fuente":"LOCAL",
                     "actualizado":"2026-12-22 19:00:00","deuda_objetivo":"175500.00",
                     "causas_esperadas_portal":"1","cantidad_causas_objetivo":"1",
                     "adjuntos_count":3}]
        operaciones = [{"caso":caso_id,"acta":acta,"estado":"PRESENTADO",
                        "actualizado":"2026-12-22 20:50:00"}]
        conciliaciones = [{"caso":caso_id,"estado":"COINCIDE",
                           "actualizado":"2026-12-22 20:44:28"}]
        caso = web.agrupar_casos(trabajos, operaciones, (), conciliaciones)[0]
        self.assertEqual(caso["estado"], "PRESENTADO")
        self.assertEqual(caso["actas"][0]["estado_cola"], "COMPLETADO")
        self.assertEqual(caso["fases"][1]["estado"], "CARGADOS")
        self.assertEqual(caso["fases"][2]["estado"], "PRESENTADO")

    def test_case_tracking_api_lists_detail_and_404(self):
        caso={"id_caso":"C1","dominio":"AA000AA","estado":"PENDIENTE",
              "cantidad_actas":1,"actas":[{"acta":"A1","estado_cola":"PENDIENTE",
              "estado_portal":"NO_INICIADO","estado":"PENDIENTE","codigo":"VALIDADO",
              "historial":[],"diagnostico":None,
              "respaldo_pdf":{"estado":"GENERADO",
              "archivo":"/api/evidencia/0123456789abcdef0123/AA000AA_A1_175500.00.pdf"}}],
              "fases":[{"nombre":"Excel y validación","estado":"VALIDADO"},
                       {"nombre":"Adjuntos","estado":"PENDIENTE_INTEGRACION"},
                       {"nombre":"Portal","estado":"PRESENTADO"},
                       {"nombre":"Evidencia","estado":"REGISTRADA"}],
              "fuentes_drive":1,"actualizado":"2026-12-21 11:00"}
        with patch.dict(os.environ,{"WEB_USER":"qa","WEB_PASSWORD":"secret-long",
                                   "INFRACCIONES_DEMO":"1"}), \
             patch.object(web,"casos_seguimiento",return_value=[caso]), TestClient(web.app) as client:
            self.assertEqual(client.get("/api/casos",auth=("qa","secret-long")).json(),
                             {"items":[caso]})
            self.assertEqual(client.get("/api/casos/C1",auth=("qa","secret-long")).json(),caso)
            self.assertEqual(client.get("/api/casos/MISSING",auth=("qa","secret-long")).status_code,404)
            with patch.object(web,"registros",return_value=[]), \
                 patch.object(web,"api_archivos_drive",return_value={"items":[]}):
                page=web.inicio()
            self.assertIn("Torre de Control",page)
            self.assertIn("21/12/2026 08:00 ART",page)
            self.assertIn("DEMO LOCAL",page)
            self.assertIn("Adjuntos",page)
            self.assertIn("PDF disponible",page)
            self.assertIn("A1",page)
            self.assertIn("Descargar PDF de respaldo",page)
            self.assertIn("Torre de Control · InfraccionesBA",page)

    def test_portal_reconciliation_is_saved_and_shown_on_case(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/"portal.sqlite"
            caso=Caso("C-SAMPLE","AA000AA","00000000","00000000000","M",
                      ("ACTA-TEST-001",),"MOTIVO",("D","I","C"),True,
                      "1","123.45","1")
            multa=Multa("ACTA-TEST-001","AA000AA","01/01/2026","01/02/2026",
                        Decimal("123.45"),"Vencida","CON DEUDA")
            store=Store(db)
            try:
                mensaje=validar_seleccion(caso,[multa])
                store.guardar_validacion_portal(caso,[multa],mensaje)
            finally:
                store.cerrar()
            with patch.object(web,"DB",db):
                conciliacion=web.validaciones_portal()
            self.assertEqual(conciliacion[0]["estado"],"COINCIDE")
            jobs=[{"caso":"C-SAMPLE","acta":"ACTA-TEST-001","patente":"AA000AA",
                   "estado":"PENDIENTE","codigo":"VALIDADO","fuente":"LOCAL",
                   "actualizado":"2026-12-21 11:00","causas_esperadas_portal":"1",
                   "deuda_objetivo":"123.45","cantidad_causas_objetivo":"1",
                   "adjuntos_count":3}]
            tracked=web.agrupar_casos(jobs,[],[],conciliacion)[0]
            self.assertEqual(tracked["estado"],"PREVALIDADO")
            self.assertEqual(tracked["fases"][2]["estado"],"VALIDADO")
            self.assertEqual(tracked["validacion_portal"]["causas_observadas"],1)
            with patch.object(web,"casos_seguimiento",return_value=[tracked]), \
                 patch.object(web,"api_archivos_drive",return_value={"items":[]}):
                page=web.inicio()
            self.assertIn("Coincide con el encargo",page)
            self.assertIn("Deuda objetivo / actas elegidas",page)
            self.assertIn("Actas vistas en el portal para el dominio",page)
            self.assertIn("ACTA-TEST-001",page)

            ops=[{"caso":"C-SAMPLE","acta":"ACTA-TEST-001","estado":"REVISAR",
                  "actualizado":"2026-12-22 16:00"}]
            blocked=web.agrupar_casos(jobs,ops,[],conciliacion)[0]
            self.assertEqual(blocked["estado"],"REVISAR")
            self.assertEqual(blocked["fases"][2]["estado"],"REVISAR")

    def test_portal_amount_or_count_mismatch_is_persisted_as_review(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/"portal.sqlite"
            caso=Caso("C-SAMPLE","AA000AA","00000000","00000000000","M",
                      ("ACTA-TEST-001",),"MOTIVO",("D","I","C"),True,
                      "2","123.45","1")
            multa=Multa("ACTA-TEST-001","AA000AA","01/01/2026","01/02/2026",
                        Decimal("100.00"),"Vencida","CON DEUDA")
            mensaje=validar_seleccion(caso,[multa])
            self.assertIn("Revisar",mensaje)
            store=Store(db)
            try:
                store.guardar_validacion_portal(caso,[multa],mensaje)
            finally:
                store.cerrar()
            with patch.object(web,"DB",db):
                conciliacion=web.validaciones_portal()
            self.assertEqual(conciliacion[0]["estado"],"REVISAR")
            self.assertEqual(conciliacion[0]["causas_esperadas"],"2")
            self.assertEqual(conciliacion[0]["causas_observadas"],1)
            self.assertEqual(conciliacion[0]["deuda_observada"],"100.00")

    def test_auth_required(self):
        with patch.dict(os.environ, {"WEB_USER": "agent", "WEB_PASSWORD": "long-secret"}):
            web.autenticar(HTTPBasicCredentials(username="agent", password="long-secret"))
            with self.assertRaises(HTTPException) as error:
                web.autenticar(HTTPBasicCredentials(username="agent", password="bad"))
            self.assertEqual(error.exception.status_code, 401)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException):
                web.autenticar(HTTPBasicCredentials(username="agent", password="long-secret"))

    def test_torre_motion_bundle_is_served_locally(self):
        with patch.dict(os.environ, {"WEB_USER": "agent", "WEB_PASSWORD": "long-secret"}):
            with TestClient(web.app) as client:
                response = client.get("/assets/torre-motion.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.headers["content-type"])
        self.assertIn("matchMedia", response.text)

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
            sheet.append(CAMPOS_PRODUCCION)
            sheet.append(("C1","AA000AA","12345678","00112233445","M",
                          "A1","MOTIVO", "","SI","1","123.45","1",
                          "drive-descargo","drive-dni","drive-cedula"))
            book.save(xlsx)
            book.close()
            self.assertEqual(importar(db,xlsx,"drive-file-0001")["importados"],1)
            self.assertEqual(importar(db,xlsx,"drive-file-0001")["duplicados"],1)
            self.assertEqual(listar(db)[0]["estado"],"PENDIENTE")
            with closing(__import__("sqlite3").connect(db)) as con:
                columnas = [r[1] for r in con.execute("PRAGMA table_info(trabajos)")]
            self.assertNotIn("dni",columnas)
            self.assertNotIn("numero_tramite",columnas)

    def test_import_queue_admits_four_identity_sides_as_five_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            xlsx, db = root / "input.xlsx", root / "state.sqlite"
            book = Workbook()
            sheet = book.active
            sheet.title = "Casos"
            sheet.append(CAMPOS_PRODUCCION)
            sheet.append(("C1", "AA000AA", "12345678", "00112233445", "M",
                          "A1", "MOTIVO", "", "SI", "1", "175500.00", "1",
                          "drive-descargo", "", "", "dni-f.jpg;dni-d.jpg;"
                          "cedula-f.jpg;cedula-d.jpg"))
            book.save(xlsx)
            book.close()
            result = importar(db, xlsx, "drive-file-0001")
            self.assertEqual(result["importados"], 1)
            self.assertEqual(listar(db)[0]["adjuntos_count"], 5)

    def test_import_blocks_legacy_row_without_production_controls(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); xlsx=root/"old.xlsx"; db=root/"queue.sqlite"
            book=Workbook(); sheet=book.active; sheet.title="Casos"
            sheet.append(("id_caso","patente","dni","numero_tramite","sexo",
                          "actas","motivo","adjuntos","autorizado"))
            sheet.append(("C1","AA000AA","12345678","00112233445","M",
                          "A1","MOTIVO","one.jpg","SI"))
            book.save(xlsx); book.close()
            result=importar(db,xlsx,"drive-file-0001")
            self.assertEqual(result["bloqueados"],1)
            self.assertEqual(listar(db)[0]["codigo"],"DATOS_PRODUCCION_INCOMPLETOS")

    def test_import_blocks_changed_or_removed_actas(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); xlsx=root/"input.xlsx"; db=root/"queue.sqlite"
            def save(actas,deuda):
                book=Workbook(); sheet=book.active; sheet.title="Casos"
                sheet.append(CAMPOS_PRODUCCION)
                sheet.append(("C1","AA000AA","12345678","00112233445","M",
                              ";".join(actas),"MOTIVO","","SI","2",deuda,str(len(actas)),
                              "drive-descargo","drive-dni","drive-cedula"))
                book.save(xlsx); book.close()
            save(("A1","A2"),"200.00")
            self.assertEqual(importar(db,xlsx,"drive-file-0001")["importados"],2)
            save(("A1",),"100.00")
            result=importar(db,xlsx,"drive-file-0001")
            self.assertEqual(result["cambios_requieren_revision"],2)
            estados={r["acta"]:r["codigo"] for r in listar(db)}
            self.assertEqual(estados["A1"],"FILA_CAMBIO_REQUIERE_REAPROBACION")
            self.assertEqual(estados["A2"],"ACTA_RETIRADA_REQUIERE_REVISION")

    def test_import_missing_drive_index_returns_not_found(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.dict(os.environ, {"WEB_USER": "qa", "WEB_PASSWORD": "long-secret"}), \
             patch.object(web, "DB", Path(temp) / "missing.sqlite"), \
             TestClient(web.app) as client:
            response = client.post("/api/cola/importar?file_id=drive-file-0001",
                                   auth=("qa", "long-secret"))
            self.assertEqual(response.status_code, 404)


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

    def test_download_authorized_file_atomically(self):
        payload=b"fictitious spreadsheet bytes"
        service=MagicMock()
        service.files().get.return_value.execute.return_value={
            "id":"file-00000001","name":"source.xlsx",
            "mimeType":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "size":str(len(payload)),"parents":["folder-000001"]}
        service.files().get_media.return_value=object()
        http=types.ModuleType("googleapiclient.http")
        class Downloader:
            def __init__(self,stream,request,chunksize): self.stream=stream
            def next_chunk(self): self.stream.write(payload); return None,True
        http.MediaIoBaseDownload=Downloader
        with patch.dict(os.environ,{"DRIVE_FOLDER_ID":"folder-000001"}), \
             patch.dict(sys.modules,{"googleapiclient":types.ModuleType("googleapiclient"),
                                     "googleapiclient.http":http}):
            with tempfile.TemporaryDirectory() as temp:
                ruta,meta=drive.descargar(service,"file-00000001",temp)
                self.assertEqual(ruta.read_bytes(),payload)
                self.assertEqual(meta["id"],"file-00000001")
                self.assertEqual(list(Path(temp).iterdir()),[ruta])

    def test_export_google_sheet_atomically(self):
        payload = b"fictitious xlsx export"
        service = MagicMock()
        service.files().get.return_value.execute.return_value = {
            "id": "sheet-00000001", "name": "Cases",
            "mimeType": "application/vnd.google-apps.spreadsheet",
            "parents": ["folder-000001"],
        }
        service.files().export.return_value.execute.return_value = payload
        with patch.dict(os.environ, {"DRIVE_FOLDER_ID": "folder-000001"}):
            with tempfile.TemporaryDirectory() as temp:
                ruta, meta = drive.exportar_google_sheet(service, "sheet-00000001", temp)
                self.assertEqual(ruta.read_bytes(), payload)
                self.assertEqual(ruta.name, "sheet-00000001.xlsx")
                self.assertEqual(meta["id"], "sheet-00000001")

    def test_export_google_sheet_rejects_file_outside_configured_folder(self):
        service = MagicMock()
        service.files().get.return_value.execute.return_value = {
            "id": "sheet-00000001", "name": "Cases",
            "mimeType": "application/vnd.google-apps.spreadsheet",
            "parents": ["other-folder-0001"],
        }
        with patch.dict(os.environ, {"DRIVE_FOLDER_ID": "folder-000001"}):
            with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(
                    ValueError, "DRIVE_ARCHIVO_INVALIDO"):
                drive.exportar_google_sheet(service, "sheet-00000001", temp)
        service.files().export.assert_not_called()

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

    def test_sync_exports_native_google_sheets(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "run.sqlite"
            listing = [{"id": "sheet-00000001", "name": "InfraccionesBA - Casos",
                        "mimeType": "application/vnd.google-apps.spreadsheet",
                        "md5Checksum": None, "modifiedTime": "2026-12-22"}]
            service = MagicMock()

            def export(_, file_id, folder):
                dest = Path(folder) / f"{file_id}.xlsx"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"exported")
                return dest, {**listing[0], "parents": ["folder-000001"]}

            with patch("infraccionesba.sincronizacion.drive.listar", return_value=listing), \
                 patch("infraccionesba.sincronizacion.drive.exportar_google_sheet",
                       side_effect=export) as export_sheet:
                result = sincronizar(db, Path(temp) / "inbox", service)
            export_sheet.assert_called_once()
            self.assertEqual(result["encontrados"], 1)
            self.assertEqual(len(result["descargados"]), 1)


if __name__ == "__main__":
    unittest.main()
