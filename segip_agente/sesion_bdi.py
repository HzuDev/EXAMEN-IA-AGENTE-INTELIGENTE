"""Gestión de sesiones web BDI, transición paso a paso y serialización de estado."""
from __future__ import annotations

import http.cookies
import os
import secrets
import threading
import time
from typing import Any

from segip_agente.agente_bdi import AgenteBDI
from segip_agente.dominio import PRESET_CASES, accion_to_dict, crear_acciones

SESSION_TTL_SECONDS = 3600


def deliberar_inicial(agente: AgenteBDI, nota_inicio: str) -> tuple[str, list[dict[str, str]]]:
    """Ejecuta la fase deliberativa inicial (``options`` → ``filter`` → ``plan``) sobre ``AgenteBDI``."""
    bitacora: list[dict[str, str]] = [
        {"tipo": "info", "texto": f"{nota_inicio} Creencias iniciales B0 = {sorted(agente.B)}."}
    ]
    agente.D = agente.opciones()
    if not agente.D:
        agente.metricas.exito = True
        bitacora.append({"tipo": "ok", "texto": "La meta licencia_emitida ya se encuentra en las creencias."})
        return "exito", bitacora

    agente.I = agente.filtrar(agente.D)
    plan = agente.planificar()
    agente.plan = plan if plan is not None else []
    if plan is None:
        agente.metricas.exito = False
        bitacora.append({
            "tipo": "fallo",
            "texto": "Meta INALCANZABLE con las acciones disponibles (por ejemplo, falta mayor_18). El agente se detiene sin generar trámites.",
        })
        return "inalcanzable", bitacora

    agente.metricas.plan_inicial_len = len(plan)
    pasos = " -> ".join(a.nombre for a in plan)
    nodos = agente.metricas.nodos_por_plan[-1] if agente.metricas.nodos_por_plan else 0
    bitacora.append({
        "tipo": "plan",
        "texto": f"Plan STRIPS óptimo calculado ({len(plan)} acciones, {nodos} nodos BFS): {pasos}.",
    })
    return "en_curso", bitacora


def mensaje_guia_actual(session: dict[str, Any], prefijo: str = "") -> str:
    """Construye la respuesta conversacional en español fiel al estado real de ``AgenteBDI``."""
    agente: AgenteBDI = session["agente"]
    estado = session["estado_ejecucion"]
    hechos = len(agente.metricas.acciones_exitosas)
    pend = len(agente.plan)

    if estado == "exito":
        cuerpo = "¡Listo! Completaste todos los requisitos sin repetir ningún trámite. Tu licencia categoría P ya puede emitirse en el SEGIP."
    elif estado == "inalcanzable":
        cuerpo = (
            "Por normativa, la licencia categoría P exige tener 18 años cumplidos. "
            "Como aún no cumples ese requisito, detuve el plan para que no gastes tiempo ni dinero "
            "(el permiso provisional para 16 y 17 años del DS 5364 queda fuera de este asistente)."
        )
    elif estado == "limite_reintentos":
        cuerpo = (
            f"Alcanzaste el límite de {agente.max_reintentos} intentos fallidos en el mismo trámite. "
            "Por seguridad detuve los reintentos; te recomiendo consultar directamente en la autoescuela o el SEGIP."
        )
    elif agente.plan:
        paso = agente.plan[0]
        if agente.metricas.replanificaciones > 0 and prefijo:
            cuerpo = (
                f"Guardé los {hechos} trámite(s) que ya lograste para no repetirlos y recalculé tu ruta "
                f"(quedan {pend} pasos). Tu siguiente paso es: {paso.descripcion}."
            )
        else:
            cuerpo = (
                f"Te faltan {pend} paso(s). Tu siguiente trámite es: {paso.descripcion}. "
                "Avísame cuando lo completes o si tuviste algún inconveniente."
            )
    else:
        cuerpo = "Cuéntame tu edad y qué documentos ya tienes para armar tu ruta."

    return f"{prefijo} {cuerpo}".strip() if prefijo else cuerpo


def crear_sesion_estado(creencias: set[str] | None = None, nota: str = "Sesión iniciada.") -> dict[str, Any]:
    """Inicializa una sesión web completa con agente BDI, CSRF y bienvenida."""
    creencias_set = set(creencias) if creencias is not None else {"mayor_18"}
    agente = AgenteBDI(creencias_set, lambda _a: True)
    estado, bitacora = deliberar_inicial(agente, nota)
    return {
        "sid": secrets.token_urlsafe(32),
        "csrf": secrets.token_urlsafe(24),
        "last_seen": time.monotonic(),
        "agente": agente,
        "estado_ejecucion": estado,
        "bitacora": bitacora,
        "chat": [
            {
                "rol": "agente",
                "texto": (
                    "¡Hola! Soy tu asesor inteligente para sacar tu primera licencia de conducir categoría P en el SEGIP. "
                    "Para empezar, cuéntame tu edad, si tu cédula está vigente y si ya avanzaste algún trámite "
                    "(o elige un ejemplo arriba). Por defecto preparé una ruta desde cero para mayor de 18 con carnet vencido: "
                    "tu primer paso sería renovar tu cédula de identidad."
                ),
            }
        ],
    }


def serializar_estado(session: dict[str, Any], include_csrf: bool = True) -> dict[str, Any]:
    """Serializa creencias, deseos, intenciones, plan, métricas y bitácora para el frontend."""
    agente: AgenteBDI = session["agente"]
    has_key = bool(os.environ.get("DEEPSEEK_API_KEY", "").strip())
    model_name = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat"
    data: dict[str, Any] = {
        "estado_ejecucion": session["estado_ejecucion"],
        "creencias": sorted(agente.B),
        "deseos": sorted(agente.D),
        "intenciones": sorted(agente.I),
        "plan": [accion_to_dict(a) for a in agente.plan],
        "accion_actual": accion_to_dict(agente.plan[0]) if agente.plan and session["estado_ejecucion"] == "en_curso" else None,
        "fallos": dict(agente.fallos),
        "max_reintentos": agente.max_reintentos,
        "metricas": {
            "plan_inicial_len": agente.metricas.plan_inicial_len,
            "nodos_expandidos_total": agente.metricas.nodos_expandidos_total,
            "nodos_por_plan": list(agente.metricas.nodos_por_plan),
            "tiempo_planificacion_ms": round(agente.metricas.tiempo_planificacion_ms, 3),
            "replanificaciones": agente.metricas.replanificaciones,
            "acciones_intentadas": agente.metricas.acciones_intentadas,
            "acciones_exitosas": list(agente.metricas.acciones_exitosas),
            "tramites_repetidos": agente.metricas.tramites_repetidos,
        },
        "bitacora": list(session["bitacora"]),
        "chat": list(session.get("chat", [])),
        "catalogo_acciones": [accion_to_dict(a) for a in crear_acciones()],
        "casos_predefinidos": PRESET_CASES,
        "deepseek_disponible": has_key,
        "deepseek_modelo": model_name if has_key else None,
    }
    if include_csrf:
        data["csrf_token"] = session["csrf"]
    return data


def avanzar_paso_bdi(session: dict[str, Any], exito: bool) -> None:
    """Ejecuta exactamente una iteración del ciclo interno de ``AgenteBDI``."""
    if session["estado_ejecucion"] != "en_curso":
        return

    agente: AgenteBDI = session["agente"]
    bitacora: list[dict[str, str]] = session["bitacora"]
    if not agente.plan:
        return

    if not agente.plan_valido():
        agente.metricas.replanificaciones += 1
        bitacora.append({"tipo": "replan", "texto": "El plan dejó de ser válido (sound=False). Replanificando desde B..."})
        nuevo_plan = agente.planificar()
        agente.plan = nuevo_plan if nuevo_plan is not None else []
        if nuevo_plan is None:
            session["estado_ejecucion"] = "inalcanzable"
            bitacora.append({"tipo": "fallo", "texto": "Meta inalcanzable tras replanificación."})
        return

    accion = agente.plan.pop(0)
    agente.metricas.acciones_intentadas += 1
    agente.revisar_creencias(accion, exito)

    if exito:
        agente.metricas.acciones_exitosas.append(accion.nombre)
        bitacora.append({
            "tipo": "ok",
            "texto": f"Acción '{accion.nombre}' -> ÉXITO. brf actualiza B = {sorted(agente.B)}.",
        })
        if agente.exito() or not agente.opciones():
            agente.D = agente.opciones()
            agente.metricas.exito = True
            session["estado_ejecucion"] = "exito"
            bitacora.append({"tipo": "ok", "texto": "Meta alcanzada: licencia_emitida por el SEGIP."})
        return

    n = agente.fallos[accion.nombre] = agente.fallos.get(accion.nombre, 0) + 1
    bitacora.append({
        "tipo": "fallo",
        "texto": f"Acción '{accion.nombre}' -> FALLO (intento {n}/{agente.max_reintentos}). Se conserva B = {sorted(agente.B)}.",
    })
    if n >= agente.max_reintentos:
        agente.metricas.exito = False
        agente.plan = []
        session["estado_ejecucion"] = "limite_reintentos"
        bitacora.append({
            "tipo": "fallo",
            "texto": "Límite de reintentos alcanzado. El agente detiene el ciclo y recomienda consultar con la autoescuela o el SEGIP.",
        })
        return

    agente.metricas.replanificaciones += 1
    agente.D = agente.opciones()
    agente.I = agente.filtrar(agente.D)
    nuevo_plan = agente.planificar()
    if nuevo_plan is None:
        agente.plan = []
        session["estado_ejecucion"] = "inalcanzable"
        bitacora.append({"tipo": "fallo", "texto": "Meta inalcanzable al replanificar."})
        return

    agente.plan = nuevo_plan
    nodos = agente.metricas.nodos_por_plan[-1] if agente.metricas.nodos_por_plan else 0
    bitacora.append({
        "tipo": "replan",
        "texto": f"Intención abandonada y replanificada ({len(nuevo_plan)} acciones, {nodos} nodos BFS): {' -> '.join(a.nombre for a in nuevo_plan)}.",
    })


class SessionManager:
    """Almacén en memoria seguro para hilos con limpieza por TTL."""

    def __init__(self, ttl_seconds: int = SESSION_TTL_SECONDS):
        self.ttl_seconds = ttl_seconds
        self.lock = threading.Lock()
        self.sessions: dict[str, dict[str, Any]] = {}

    def get_or_create(self, cookie_header: str | None) -> tuple[dict[str, Any], bool]:
        """Recupera una sesión válida desde la cookie ``segip_sid`` o crea una nueva."""
        sid: str | None = None
        if cookie_header:
            jar = http.cookies.SimpleCookie()
            try:
                jar.load(cookie_header)
                if "segip_sid" in jar:
                    sid = jar["segip_sid"].value
            except http.cookies.CookieError:
                sid = None

        now = time.monotonic()
        with self.lock:
            expired = [k for k, v in self.sessions.items() if now - v["last_seen"] > self.ttl_seconds]
            for k in expired:
                del self.sessions[k]

            if sid and sid in self.sessions:
                sess = self.sessions[sid]
                sess["last_seen"] = now
                return sess, False

            sess = crear_sesion_estado({"mayor_18"}, "Sesión iniciada con Caso 1 por defecto.")
            self.sessions[sess["sid"]] = sess
            return sess, True
