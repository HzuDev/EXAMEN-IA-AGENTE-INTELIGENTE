"""Agente deliberativo BDI con compromiso *single-minded* (Wooldridge, 2009, cap. 4).

Implementa de forma explícita las seis funciones teóricas del ciclo práctico:
``revisar_creencias`` (brf), ``opciones`` (options), ``filtrar`` (filter),
``planificar`` (plan), ``plan_valido`` (sound) y ``exito`` (succeeded).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from segip_agente.dominio import AccionSTRIPS, crear_acciones
from segip_agente.planificador import aplicar, planificar_strips_metricas

Entorno = Callable[[AccionSTRIPS], bool]


@dataclass
class MetricasEpisodio:
    """Métricas recolectadas durante un episodio de ejecución del agente BDI."""

    exito: bool = False
    plan_inicial_len: int | None = None
    nodos_expandidos_total: int = 0
    nodos_por_plan: list[int] = field(default_factory=list)
    tiempo_planificacion_ms: float = 0.0
    replanificaciones: int = 0
    acciones_intentadas: int = 0
    acciones_exitosas: list[str] = field(default_factory=list)

    @property
    def tramites_repetidos(self) -> int:
        """Cantidad de acciones completadas más de una vez en el episodio (meta: 0)."""
        return len(self.acciones_exitosas) - len(set(self.acciones_exitosas))


class AgenteBDI:
    """Agente BDI *single-minded* para asesorar la obtención de licencia categoría P.

    Mantiene su intención comprometida mientras sea alcanzable; si una acción falla o
    el plan pierde validez, conserva todas las creencias logradas y replanifica desde ``B``.
    """

    def __init__(
        self,
        creencias: set[str],
        entorno: Entorno,
        max_reintentos: int = 3,
        acciones: list[AccionSTRIPS] | None = None,
    ):
        self.B: set[str] = set(creencias)
        self.D: set[str] = set()
        self.I: set[str] = set()
        self.plan: list[AccionSTRIPS] = []
        self.acciones = list(acciones) if acciones is not None else crear_acciones()
        self.entorno = entorno
        self.max_reintentos = max_reintentos
        self.fallos: dict[str, int] = {}
        self.metricas = MetricasEpisodio()

    # --- Funciones del ciclo BDI (Wooldridge, 2009) ---

    def revisar_creencias(self, accion: AccionSTRIPS, exito: bool) -> None:
        """Función ``brf``: actualiza las creencias aplicando ``(B - Del) ∪ Add`` si hubo éxito."""
        if exito:
            self.B = set(aplicar(frozenset(self.B), accion))

    def opciones(self) -> set[str]:
        """Función ``options``: genera el deseo objetivo mientras no esté satisfecho en ``B``."""
        return {"licencia_emitida"} if "licencia_emitida" not in self.B else set()

    def filtrar(self, deseos: set[str]) -> set[str]:
        """Función ``filter``: adopta la meta disponible como intención comprometida ``I``."""
        return set(deseos)

    def planificar(self) -> list[AccionSTRIPS] | None:
        """Función ``plan``: sintetiza el plan óptimo STRIPS mediante BFS y acumula métricas."""
        plan, nodos, dt_ms = planificar_strips_metricas(self.B, self.I, self.acciones)
        self.metricas.nodos_expandidos_total += nodos
        self.metricas.nodos_por_plan.append(nodos)
        self.metricas.tiempo_planificacion_ms += dt_ms
        return plan

    def plan_valido(self) -> bool:
        """Función ``sound``: comprueba antes de cada paso que el plan restante alcanza ``I``."""
        estado = frozenset(self.B)
        for accion in self.plan:
            if not accion.precondiciones <= estado:
                return False
            estado = aplicar(estado, accion)
        return self.I <= estado

    def exito(self) -> bool:
        """Función ``succeeded``: verifica si la intención comprometida se cumplió en ``B``."""
        return bool(self.I) and self.I <= self.B

    # --- Bucle de ejecución completo (modo consola / simulación) ---

    def ejecutar(self) -> bool:
        """Ejecuta el ciclo deliberar-planificar-actuar-monitorear hasta éxito, inelegibilidad o límite."""
        print(f"Creencias iniciales: {sorted(self.B)}")
        while True:
            self.D = self.opciones()
            if not self.D:
                print("\n[EXITO] Meta alcanzada: licencia emitida por el SEGIP.")
                self.metricas.exito = True
                return True
            self.I = self.filtrar(self.D)

            print("\n[BDI] Deliberando: planificando con STRIPS (BFS)...")
            self.plan = self.planificar()
            if self.metricas.plan_inicial_len is None and self.plan is not None:
                self.metricas.plan_inicial_len = len(self.plan)
            if self.plan is None:
                print(
                    "[BDI] Meta INALCANZABLE con las acciones disponibles "
                    "(p. ej. no se cumple la edad minima de 18 anos). Se detiene sin gastar tiempo ni dinero."
                )
                self.metricas.exito = False
                return False
            print("[BDI] Intencion/plan:", " -> ".join(a.nombre for a in self.plan))

            while self.plan and not self.exito():
                if not self.plan_valido():
                    print("[BDI] El plan dejo de ser valido. Replanificando...")
                    self.metricas.replanificaciones += 1
                    break
                accion = self.plan.pop(0)
                ok = self.entorno(accion)
                self.metricas.acciones_intentadas += 1
                self.revisar_creencias(accion, ok)
                if ok:
                    self.metricas.acciones_exitosas.append(accion.nombre)
                else:
                    intentos = self.fallos[accion.nombre] = self.fallos.get(accion.nombre, 0) + 1
                    print(
                        f"[BDI] Fallo de '{accion.nombre}' (intento {intentos}/{self.max_reintentos}). "
                        f"Se abandona la intencion actual y se replanifica con lo ya logrado: {sorted(self.B)}"
                    )
                    if intentos >= self.max_reintentos:
                        print("[BDI] Limite de reintentos alcanzado. Se recomienda consultar con la autoescuela/SEGIP.")
                        self.metricas.exito = False
                        return False
                    self.metricas.replanificaciones += 1
                    break
