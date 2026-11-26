"""Punto de entrada de la interfaz web local (BFF) para el agente BDI + STRIPS.

Uso:
    python3 web_demo.py

Toda la lógica modular reside en ``segip_agente.servidor_web``, ``segip_agente.sesion_bdi``
y ``segip_agente.interprete_nl``.
"""
from __future__ import annotations

from segip_agente.dominio import ALL_PREDICATES, INITIAL_PREDICATES, PRESET_CASES
from segip_agente.interprete_nl import (
    clasificar_chat_deepseek as _clasificar_chat_deepseek,
    clasificar_chat_offline as _clasificar_chat_offline,
    extraer_creencias_reglas as _extraer_creencias_reglas,
    llamar_deepseek as _llamar_deepseek,
    respuesta_offline as _respuesta_offline,
)
from segip_agente.servidor_web import (
    BASE_DIR,
    DIAGRAM_ALLOWLIST,
    ENV_PATH,
    RATE_LIMITER,
    SESSION_MANAGER,
    STATIC_ALLOWLIST,
    STATIC_DIR,
    SegipDemoHandler,
    load_local_env,
    main,
)
from segip_agente.sesion_bdi import (
    avanzar_paso_bdi as _avanzar_paso_bdi,
    crear_sesion_estado as _crear_sesion_estado,
    deliberar_inicial as _deliberar_inicial,
    mensaje_guia_actual as _mensaje_guia_actual,
    serializar_estado as _serializar_estado,
)

__all__ = [
    "ALL_PREDICATES",
    "BASE_DIR",
    "DIAGRAM_ALLOWLIST",
    "ENV_PATH",
    "INITIAL_PREDICATES",
    "PRESET_CASES",
    "RATE_LIMITER",
    "SESSION_MANAGER",
    "STATIC_ALLOWLIST",
    "STATIC_DIR",
    "SegipDemoHandler",
    "_avanzar_paso_bdi",
    "_clasificar_chat_deepseek",
    "_clasificar_chat_offline",
    "_crear_sesion_estado",
    "_deliberar_inicial",
    "_extraer_creencias_reglas",
    "_llamar_deepseek",
    "_mensaje_guia_actual",
    "_respuesta_offline",
    "_serializar_estado",
    "load_local_env",
    "main",
]

if __name__ == "__main__":
    main()
