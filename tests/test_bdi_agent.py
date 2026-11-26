"""Pruebas unitarias del ciclo deliberativo BDI y compromiso single-minded."""
from __future__ import annotations

import contextlib
import io
import unittest

from segip_agente.agente_bdi import AgenteBDI
from segip_agente.entornos import EntornoGuionado


class TestAgenteBDI(unittest.TestCase):
    def _run_silent(self, agente: AgenteBDI) -> bool:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            return agente.ejecutar()

    def test_caso1_exito_sin_repetidos(self) -> None:
        agente = AgenteBDI({"mayor_18"}, EntornoGuionado())
        ok = self._run_silent(agente)
        self.assertTrue(ok)
        self.assertTrue(agente.exito())
        self.assertIn("licencia_emitida", agente.B)
        self.assertEqual(agente.metricas.plan_inicial_len, 7)
        self.assertEqual(agente.metricas.replanificaciones, 0)
        self.assertEqual(agente.metricas.tramites_repetidos, 0)

    def test_caso2_replanificacion_conserva_progreso(self) -> None:
        agente = AgenteBDI(
            {"mayor_18"},
            EntornoGuionado({"rendir_examen_autoescuela": [False, True]}),
        )
        ok = self._run_silent(agente)
        self.assertTrue(ok)
        self.assertEqual(agente.metricas.replanificaciones, 1)
        self.assertEqual(agente.metricas.tramites_repetidos, 0)
        self.assertEqual(agente.metricas.nodos_por_plan, [34, 9])

    def test_caso3_inelegible_se_detiene_sin_acciones(self) -> None:
        agente = AgenteBDI(set(), EntornoGuionado())
        ok = self._run_silent(agente)
        self.assertFalse(ok)
        self.assertEqual(agente.metricas.acciones_intentadas, 0)
        self.assertEqual(agente.metricas.tramites_repetidos, 0)

    def test_caso5_limite_de_reintentos_detiene_ciclo(self) -> None:
        agente = AgenteBDI(
            {"mayor_18", "ci_vigente"},
            EntornoGuionado({"rendir_examen_autoescuela": [False, False, False]}),
            max_reintentos=3,
        )
        ok = self._run_silent(agente)
        self.assertFalse(ok)
        self.assertEqual(agente.fallos["rendir_examen_autoescuela"], 3)
        self.assertEqual(agente.metricas.replanificaciones, 2)
        self.assertEqual(agente.metricas.tramites_repetidos, 0)

    def test_plan_valido_detecta_precondicion_rota(self) -> None:
        agente = AgenteBDI({"mayor_18", "ci_vigente"}, lambda _a: True)
        agente.D = agente.opciones()
        agente.I = agente.filtrar(agente.D)
        plan = agente.planificar()
        assert plan is not None
        agente.plan = plan
        self.assertTrue(agente.plan_valido())
        # Si se invalida externamente la creencia ci_vigente, sound() debe retornar False
        agente.B.discard("ci_vigente")
        self.assertFalse(agente.plan_valido())


if __name__ == "__main__":
    unittest.main()
