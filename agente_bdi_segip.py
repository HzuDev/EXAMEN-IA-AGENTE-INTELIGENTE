"""Punto de entrada CLI del agente BDI + planificador STRIPS (SEGIP-SEGELIC, Bolivia).

Mantiene compatibilidad directa con la ejecución histórica:
    python3 agente_bdi_segip.py demo          # 3 casos base guionados
    python3 agente_bdi_segip.py pruebas       # 6 casos completos + tabla de métricas
    python3 agente_bdi_segip.py interactivo   # modo paso a paso por consola (s/n)

Toda la lógica modular reside en el paquete ``segip_agente/``.
"""
from __future__ import annotations

import sys

from segip_agente import (
    CASOS_ADICIONALES,
    CASOS_BASE,
    AccionSTRIPS,
    AgenteBDI,
    Entorno,
    EntornoGuionado,
    MetricasEpisodio,
    aplicar,
    crear_acciones,
    demo,
    entorno_interactivo,
    planificar_strips,
    planificar_strips_metricas,
    pruebas,
)

__all__ = [
    "AccionSTRIPS",
    "AgenteBDI",
    "CASOS_ADICIONALES",
    "CASOS_BASE",
    "Entorno",
    "EntornoGuionado",
    "MetricasEpisodio",
    "aplicar",
    "crear_acciones",
    "demo",
    "entorno_interactivo",
    "planificar_strips",
    "planificar_strips_metricas",
    "pruebas",
]


def main(argv: list[str] | None = None) -> None:
    """Despacha el modo de ejecución por consola (``demo``, ``pruebas`` o ``interactivo``)."""
    args = sys.argv[1:] if argv is None else argv
    modo = args[0] if args else "demo"
    if modo == "interactivo":
        AgenteBDI({"mayor_18"}, entorno_interactivo).ejecutar()
    elif modo == "pruebas":
        pruebas()
    else:
        demo()


if __name__ == "__main__":
    main()
