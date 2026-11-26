"""Definición formal del dominio STRIPS: primera licencia categoría P (SEGIP-SEGELIC, Bolivia).

Contiene únicamente la ontología del problema (predicados, operadores y casos de prueba),
desacoplada del algoritmo de búsqueda y del ciclo deliberativo BDI.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Lista blanca estricta de predicados proposicionales (supuesto de mundo cerrado)
INITIAL_PREDICATES: frozenset[str] = frozenset({
    "mayor_18",
    "ci_vigente",
    "pago_antecedentes",
    "cert_antecedentes",
    "cert_medico",
    "cert_conduccion",
    "pago_segip",
})
ALL_PREDICATES: frozenset[str] = INITIAL_PREDICATES | frozenset({"licencia_emitida"})


@dataclass(frozen=True)
class AccionSTRIPS:
    """Operador STRIPS inmutable: terna (Precondiciones, Add, Del) con trazabilidad normativa."""

    nombre: str
    descripcion: str
    precondiciones: frozenset[str]
    efecto_add: frozenset[str]
    efecto_del: frozenset[str] = field(default_factory=frozenset)
    fuente: str = ""


def crear_acciones() -> list[AccionSTRIPS]:
    """Construye los 7 operadores del dominio SEGIP categoría P (ver FUENTES_Y_SUPUESTOS.md)."""
    f = frozenset
    return [
        AccionSTRIPS(
            "renovar_ci",
            "Renovar la Cedula de Identidad en el SEGIP",
            f(),
            f({"ci_vigente"}),
            fuente="SUPUESTO de modelado: accion previa al tramite (el requisito es CI vigente)",
        ),
        AccionSTRIPS(
            "pagar_antecedentes",
            "Realizar el deposito por el certificado de antecedentes",
            f({"ci_vigente"}),
            f({"pago_antecedentes"}),
            fuente="SUPUESTO (verificar si existe pago previo separado segun departamento)",
        ),
        AccionSTRIPS(
            "obtener_antecedentes",
            "Tramitar certificado de antecedentes (FELCC, FELCN y Transito)",
            f({"ci_vigente", "pago_antecedentes"}),
            f({"cert_antecedentes"}),
            efecto_del=f({"pago_antecedentes"}),  # El comprobante de pago se consume al emitir el certificado
            fuente="Reglamento Tecnico Operativo SEGIP (requisito). Precondiciones: SUPUESTO",
        ),
        AccionSTRIPS(
            "realizar_examen_medico",
            "Certificado medico en centro de salud autorizado SEGIP-SEGELIC",
            f({"ci_vigente"}),
            f({"cert_medico"}),
            fuente="Reglamento Tecnico Operativo SEGIP (Res. Adm. 745/2017). Precondicion ci_vigente: SUPUESTO",
        ),
        AccionSTRIPS(
            "rendir_examen_autoescuela",
            "Aprobar examen de conduccion en autoescuela autorizada",
            f({"mayor_18", "ci_vigente"}),
            f({"cert_conduccion"}),
            fuente="Ley 145 art. 22 y Reglamento Tecnico Operativo SEGIP; edad minima 18 para P",
        ),
        AccionSTRIPS(
            "pagar_valorado_segip",
            "Deposito bancario del tramite (segun categoria)",
            f({"ci_vigente"}),
            f({"pago_segip"}),
            fuente="Requisito: constancia de deposito (en paralelo con certificados, ver Fig. 1). Precondicion ci_vigente: SUPUESTO",
        ),
        AccionSTRIPS(
            "tramitar_en_segip",
            "Presentar requisitos en ventanilla del SEGIP y emitir la licencia",
            f({
                "mayor_18",
                "ci_vigente",
                "cert_antecedentes",
                "cert_medico",
                "cert_conduccion",
                "pago_segip",
            }),
            f({"licencia_emitida"}),
            efecto_del=f({"pago_segip"}),  # La constancia bancaria se entrega en ventanilla y se consume
            fuente="Reglamento Tecnico Operativo SEGIP (presentacion de requisitos)",
        ),
    ]


def accion_to_dict(accion: AccionSTRIPS) -> dict[str, Any]:
    """Serializa una ``AccionSTRIPS`` a diccionario JSON-compatible."""
    return {
        "nombre": accion.nombre,
        "descripcion": accion.descripcion,
        "precondiciones": sorted(accion.precondiciones),
        "efecto_add": sorted(accion.efecto_add),
        "efecto_del": sorted(accion.efecto_del),
        "fuente": accion.fuente,
    }


# Casos guionados para consola y demostración reproducible
CASOS_BASE: list[tuple[str, set[str], dict[str, list[bool]]]] = [
    ("CASO 1 - Submeta automatica (mayor de 18, CI vencido)", {"mayor_18"}, {}),
    (
        "CASO 2 - Replanificacion (reprueba el examen de conduccion una vez)",
        {"mayor_18"},
        {"rendir_examen_autoescuela": [False, True]},
    ),
    ("CASO 3 - Inelegibilidad (menor de 18)", set(), {}),
]

CASOS_ADICIONALES: list[tuple[str, set[str], dict[str, list[bool]]]] = [
    (
        "CASO 4 - Certificados ya obtenidos (solo falta pago SEGIP y ventanilla)",
        {"mayor_18", "ci_vigente", "cert_antecedentes", "cert_medico", "cert_conduccion"},
        {},
    ),
    (
        "CASO 5 - Fallo repetido hasta el limite de reintentos (max_reintentos=3)",
        {"mayor_18", "ci_vigente"},
        {"rendir_examen_autoescuela": [False, False, False]},
    ),
    ("CASO 6 - Cedula ya vigente (sin renovar_ci)", {"mayor_18", "ci_vigente"}, {}),
]

# Metadatos de los mismos 6 casos para la interfaz web
PRESET_CASES: dict[str, dict[str, Any]] = {
    "caso1": {
        "titulo": "Caso 1 — Submeta automática (mayor de 18, CI vencido)",
        "creencias": ["mayor_18"],
        "nota": "Debe anteponer renovar_ci y generar un plan óptimo de 7 acciones.",
    },
    "caso2": {
        "titulo": "Caso 2 — Replanificación tras fallo en autoescuela",
        "creencias": ["mayor_18"],
        "nota": "Avanza hasta rendir_examen_autoescuela y simula 'Reportar FALLO' para ver la replanificación en 3 acciones sin repetir trámites.",
    },
    "caso3": {
        "titulo": "Caso 3 — Inelegibilidad (menor de 18 años)",
        "creencias": [],
        "nota": "Sin mayor_18, el planificador detecta meta inalcanzable antes de gastar tiempo o dinero.",
    },
    "caso4": {
        "titulo": "Caso 4 — Certificados ya obtenidos",
        "creencias": ["mayor_18", "ci_vigente", "cert_antecedentes", "cert_medico", "cert_conduccion"],
        "nota": "Solo restan pagar_valorado_segip y tramitar_en_segip (plan de 2 acciones).",
    },
    "caso5": {
        "titulo": "Caso 5 — Límite de reintentos (máx. 3 fallos)",
        "creencias": ["mayor_18", "ci_vigente"],
        "nota": "Reporta FALLO 3 veces en la misma acción para verificar la detención controlada y derivación.",
    },
    "caso6": {
        "titulo": "Caso 6 — Cédula ya vigente",
        "creencias": ["mayor_18", "ci_vigente"],
        "nota": "Plan de 6 acciones omitiendo renovar_ci.",
    },
}
