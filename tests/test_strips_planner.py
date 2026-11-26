"""Pruebas unitarias del motor de planificación STRIPS y búsqueda BFS."""
from __future__ import annotations

import unittest

from segip_agente.dominio import AccionSTRIPS, crear_acciones
from segip_agente.planificador import aplicar, planificar_strips, planificar_strips_metricas


class TestPlanificadorSTRIPS(unittest.TestCase):
    def setUp(self) -> None:
        self.acciones = crear_acciones()
        self.meta = {"licencia_emitida"}

    def test_aplicar_agrega_y_elimina_efectos(self) -> None:
        obtener = next(a for a in self.acciones if a.nombre == "obtener_antecedentes")
        estado = frozenset({"ci_vigente", "pago_antecedentes"})
        sucesor = aplicar(estado, obtener)
        self.assertIn("cert_antecedentes", sucesor)
        self.assertNotIn("pago_antecedentes", sucesor)

    def test_submeta_automatica_renovar_ci(self) -> None:
        plan, nodos, dt_ms = planificar_strips_metricas({"mayor_18"}, self.meta, self.acciones)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual(len(plan), 7)
        self.assertEqual(plan[0].nombre, "renovar_ci")
        self.assertEqual(plan[-1].nombre, "tramitar_en_segip")
        self.assertEqual(nodos, 34)
        self.assertGreaterEqual(dt_ms, 0.0)

    def test_ci_vigente_omite_renovar_ci(self) -> None:
        plan, nodos, _ = planificar_strips_metricas({"mayor_18", "ci_vigente"}, self.meta, self.acciones)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual(len(plan), 6)
        self.assertNotIn("renovar_ci", [a.nombre for a in plan])
        self.assertEqual(nodos, 33)

    def test_certificados_listos_solo_pago_y_ventanilla(self) -> None:
        inicial = {"mayor_18", "ci_vigente", "cert_antecedentes", "cert_medico", "cert_conduccion"}
        plan, nodos, _ = planificar_strips_metricas(inicial, self.meta, self.acciones)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual([a.nombre for a in plan], ["pagar_valorado_segip", "tramitar_en_segip"])
        self.assertEqual(nodos, 5)

    def test_inelegible_menor_de_18_devuelve_none(self) -> None:
        plan, nodos, _ = planificar_strips_metricas(set(), self.meta, self.acciones)
        self.assertIsNone(plan)
        self.assertEqual(nodos, 17)

    def test_meta_ya_cumplida_devuelve_plan_vacio(self) -> None:
        plan = planificar_strips({"licencia_emitida"}, self.meta, self.acciones)
        self.assertEqual(plan, [])

    def test_operador_personalizado_respeta_precondiciones(self) -> None:
        op = AccionSTRIPS("a", "desc", frozenset({"x"}), frozenset({"y"}))
        self.assertIsNone(planificar_strips(set(), {"y"}, [op]))
        self.assertEqual(planificar_strips({"x"}, {"y"}, [op]), [op])


if __name__ == "__main__":
    unittest.main()
