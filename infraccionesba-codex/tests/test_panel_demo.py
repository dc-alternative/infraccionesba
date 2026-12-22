import tempfile
import unittest
from pathlib import Path
import sqlite3

from infraccionesba.cola import listar
from infraccionesba.panel_demo import avanzar, crear
from infraccionesba.store import Store
from infraccionesba.web import agrupar_casos


class PanelDemoTest(unittest.TestCase):
    def test_caso_sintetico_transiciona_por_pasos_y_muestra_historial(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            crear(base)
            db=base/"operacion.sqlite"
            pending=agrupar_casos(listar(db),[],[])[0]
            self.assertEqual(pending["estado"],"PENDIENTE")
            self.assertEqual(pending["cantidad_actas"],2)
            with self.assertRaisesRegex(ValueError,"paso inicial"):
                avanzar(base,"enviando")
            avanzar(base,"procesando")
            store=Store(db)
            try:
                actual=store.db.execute("SELECT DISTINCT estado FROM actas").fetchall()
                self.assertEqual(actual,[("PROCESANDO",)])
            finally:
                store.cerrar()
            avanzar(base,"enviando")
            advance_final=avanzar(base,"final")
            self.assertIsNone(advance_final)
            store=Store(db)
            try:
                ops=[dict(acta=a,caso=c,estado=s,actualizado=t)
                     for a,c,s,t in store.db.execute(
                         "SELECT acta,caso,estado,actualizado FROM actas")]
                history=[dict(acta=a,caso=c,estado=s,fecha=t)
                         for a,c,s,t in store.db.execute(
                             "SELECT acta,caso,estado,fecha FROM historial ORDER BY id")]
            finally:
                store.cerrar()
            final=agrupar_casos(listar(db),ops,history)[0]
            self.assertEqual(final["estado"],"REVISAR")
            self.assertEqual([a["estado"] for a in final["actas"]],
                             ["PRESENTADO","REVISAR"])
            self.assertEqual([len(a["historial"]) for a in final["actas"]],[3,3])

    def test_demo_refuses_database_with_foreign_queue_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            crear(base)
            con=sqlite3.connect(base/"operacion.sqlite")
            try:
                con.execute("INSERT INTO trabajos(acta,caso,patente,estado,codigo,huella,fuente) "
                            "VALUES(?,?,?,?,?,?,?)",
                            ("REAL-ACTA","REAL-CASE","AA000AA","PENDIENTE","VALIDADO","x","LOCAL"))
                con.commit()
            finally:
                con.close()
            with self.assertRaisesRegex(ValueError,"cola no coincide"):
                avanzar(base,"procesando")


if __name__ == "__main__":
    unittest.main()
