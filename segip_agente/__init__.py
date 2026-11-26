"""Paquete modular del agente inteligente BDI + planificador STRIPS (SEGIP-SEGELIC, Bolivia).

Separación de responsabilidades:
- ``dominio``: predicados proposicionales, acciones STRIPS y casos de prueba del trámite.
- ``planificador``: función de transición ``aplicar`` y búsqueda progresiva BFS.
- ``agente_bdi``: ciclo deliberativo BDI *single-minded* (Wooldridge, 2009) y métricas.
- ``entornos``: entornos de percepción (guionado e interactivo) y ejecución de suites CLI.
- ``interprete_nl``: traductor conversacional auxiliar (reglas offline y DeepSeek opcional).
- ``sesion_bdi``: gestión de sesiones web, avance paso a paso y serialización de estado.
- ``servidor_web``: servidor HTTP BFF seguro (CSP, CSRF, cookies HttpOnly y rate limiting).
"""

from segip_agente.agente_bdi import AgenteBDI, MetricasEpisodio
from segip_agente.dominio import (
    ALL_PREDICATES,
    CASOS_ADICIONALES,
    CASOS_BASE,
    INITIAL_PREDICATES,
    PRESET_CASES,
    AccionSTRIPS,
    crear_acciones,
)
from segip_agente.entornos import (
    Entorno,
    EntornoGuionado,
    demo,
    entorno_interactivo,
    pruebas,
)
from segip_agente.planificador import aplicar, planificar_strips, planificar_strips_metricas

__all__ = [
    "ALL_PREDICATES",
    "AccionSTRIPS",
    "AgenteBDI",
    "CASOS_ADICIONALES",
    "CASOS_BASE",
    "Entorno",
    "EntornoGuionado",
    "INITIAL_PREDICATES",
    "MetricasEpisodio",
    "PRESET_CASES",
    "aplicar",
    "crear_acciones",
    "demo",
    "entorno_interactivo",
    "planificar_strips",
    "planificar_strips_metricas",
    "pruebas",
]
