"""Motor de planificación clásica STRIPS mediante búsqueda progresiva en anchura (BFS).

Este módulo es genérico respecto al dominio: opera únicamente sobre conjuntos de proposiciones
(``frozenset[str]``) y objetos ``AccionSTRIPS``.
"""
from __future__ import annotations

import time
from collections import deque

from segip_agente.dominio import AccionSTRIPS


def aplicar(estado: frozenset[str], accion: AccionSTRIPS) -> frozenset[str]:
    """Calcula el estado sucesor según la semántica STRIPS: (S - Del) ∪ Add."""
    return (estado - accion.efecto_del) | accion.efecto_add


def planificar_strips_metricas(
    estado_inicial: set[str] | frozenset[str],
    meta: set[str] | frozenset[str],
    acciones: list[AccionSTRIPS],
) -> tuple[list[AccionSTRIPS] | None, int, float]:
    """Búsqueda progresiva (forward state-space) en anchura sobre STRIPS.

    Al usar costo unitario por acción en un espacio finito, BFS es completo y óptimo en
    cantidad de pasos. Devuelve ``(plan_optimo | None, nodos_expandidos, tiempo_ms)``.
    """
    t0 = time.perf_counter()
    inicio, objetivo = frozenset(estado_inicial), frozenset(meta)
    cola: deque[tuple[frozenset[str], list[AccionSTRIPS]]] = deque([(inicio, [])])
    visitados: set[frozenset[str]] = {inicio}
    nodos_expandidos = 0

    while cola:
        estado, plan = cola.popleft()
        nodos_expandidos += 1
        if objetivo <= estado:
            return plan, nodos_expandidos, (time.perf_counter() - t0) * 1000.0
        for accion in acciones:
            if accion.precondiciones <= estado:
                sucesor = aplicar(estado, accion)
                if sucesor not in visitados:
                    visitados.add(sucesor)
                    cola.append((sucesor, [*plan, accion]))

    return None, nodos_expandidos, (time.perf_counter() - t0) * 1000.0


def planificar_strips(
    estado_inicial: set[str] | frozenset[str],
    meta: set[str] | frozenset[str],
    acciones: list[AccionSTRIPS],
) -> list[AccionSTRIPS] | None:
    """Devuelve un plan con el mínimo número de acciones, o ``None`` si la meta es inalcanzable."""
    plan, _, _ = planificar_strips_metricas(estado_inicial, meta, acciones)
    return plan
