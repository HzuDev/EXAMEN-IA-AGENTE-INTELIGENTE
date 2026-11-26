"""Verifica consistencia 1:1 entre el dominio Python y los archivos PDDL."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from segip_agente.dominio import ALL_PREDICATES, crear_acciones

ROOT = Path(__file__).resolve().parent.parent


class TestConsistenciaPDDL(unittest.TestCase):
    def test_dominio_pddl_contiene_mismos_predicados_y_acciones(self) -> None:
        pddl_path = ROOT / "segip_dominio.pddl"
        self.assertTrue(pddl_path.is_file())
        contenido = pddl_path.read_text(encoding="utf-8")

        predicados_pddl = {p.replace("-", "_") for p in re.findall(r"\(([a-z0-9-]+)\)", contenido)}
        self.assertTrue(ALL_PREDICATES.issubset(predicados_pddl))

        acciones_pddl = {a.replace("-", "_") for a in re.findall(r"\(:action\s+([a-z0-9-]+)", contenido)}
        acciones_python = {a.nombre for a in crear_acciones()}
        self.assertEqual(acciones_pddl, acciones_python)

    def test_problemas_pddl_existen_y_declaran_meta_licencia(self) -> None:
        problemas = sorted(ROOT.glob("problema_caso*.pddl"))
        self.assertEqual(len(problemas), 5)
        for path in problemas:
            txt = path.read_text(encoding="utf-8")
            self.assertIn("(:domain segip-licencia-p)", txt)
            self.assertIn("(:goal (licencia-emitida))", txt)


if __name__ == "__main__":
    unittest.main()
