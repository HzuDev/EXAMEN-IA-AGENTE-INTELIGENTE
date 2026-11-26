"""Capa conversacional auxiliar (NLU por reglas offline y cliente opcional DeepSeek API).

Este módulo NUNCA planifica ni modifica reglas normativas: únicamente traduce mensajes en
español a intenciones y predicados validados contra ``INITIAL_PREDICATES``, o redacta
explicaciones amables del plan ya calculado por ``AgenteBDI``.
"""
from __future__ import annotations

import json
import logging
import os
import re
import ssl
import urllib.error
import urllib.request
from typing import Any

from segip_agente.agente_bdi import AgenteBDI
from segip_agente.dominio import INITIAL_PREDICATES
from segip_agente.sesion_bdi import deliberar_inicial

LOGGER = logging.getLogger("segip_web_demo")
DEEPSEEK_ENDPOINT = "https://api.deepseek.com/chat/completions"

VALID_INTENTS = frozenset({
    "reportar_exito",
    "reportar_fallo",
    "configurar_perfil",
    "reiniciar",
    "pregunta",
    "fuera_de_dominio",
})


def extraer_creencias_reglas(mensaje: str) -> list[str]:
    """Extractor determinista offline sobre texto en español (sin red ni LLM)."""
    txt = mensaje.lower()
    detectadas: set[str] = set()

    m_edad = re.search(r"\b(\d{1,2})\s*años?\b", txt)
    if m_edad:
        if int(m_edad.group(1)) >= 18:
            detectadas.add("mayor_18")
    elif any(k in txt for k in ("mayor de 18", "mayor de edad", "tengo 18", "cumpli 18", "cumplí 18")):
        detectadas.add("mayor_18")

    if any(k in txt for k in ("menor de 18", "menor de edad", "16 años", "17 años")):
        detectadas.discard("mayor_18")

    if any(k in txt for k in ("ci vigente", "cédula vigente", "cedula vigente", "carnet vigente", "carnet al día", "carnet al dia")):
        if not any(k in txt for k in ("vencid", "caducad", "no tengo ci", "sin ci")):
            detectadas.add("ci_vigente")

    if any(k in txt for k in ("certificado médico", "certificado medico", "examen médico", "examen medico", "ya di el médico", "ya hice el médico")):
        detectadas.add("cert_medico")

    if any(k in txt for k in ("antecedentes", "felcc", "felcn")) and not any(k in txt for k in ("solo pag", "pagué antecedentes", "pague antecedentes")):
        detectadas.add("cert_antecedentes")
    elif any(k in txt for k in ("pagué antecedentes", "pague antecedentes", "pago de antecedentes")):
        detectadas.add("pago_antecedentes")

    if any(k in txt for k in (
        "autoescuela",
        "certificado de conducción",
        "certificado de conduccion",
        "examen práctico",
        "examen practico",
        "examen de conducción",
        "examen de conduccion",
    )):
        if not any(k in txt for k in ("reprob", "fall", "no aprob")):
            detectadas.add("cert_conduccion")

    if any(k in txt for k in ("valorado", "depósito", "deposito", "pagué en el banco", "pague en el banco", "banco unión", "banco union")):
        detectadas.add("pago_segip")

    return sorted(detectadas & INITIAL_PREDICATES)


def _menciona_perfil(txt: str, detectadas: list[str]) -> bool:
    return bool(detectadas) or any(
        k in txt for k in ("tengo ", "soy menor", "años", "carnet", "cédula", "cedula", "certificado", "examen")
    )


def respuesta_offline(mensaje: str, session: dict[str, Any], aplicar_creencias: bool) -> dict[str, Any]:
    """Interpreta el perfil con reglas locales y genera respuesta fiel al estado del agente."""
    detectadas = extraer_creencias_reglas(mensaje)
    menciona_perfil = _menciona_perfil(mensaje.lower(), detectadas)
    agente: AgenteBDI = session["agente"]

    if aplicar_creencias and menciona_perfil:
        agente_nuevo = AgenteBDI(set(detectadas), lambda _a: True)
        estado, bitacora = deliberar_inicial(agente_nuevo, "Estado inicial interpretado desde tu mensaje.")
        session["agente"] = agente_nuevo
        session["estado_ejecucion"] = estado
        session["bitacora"] = bitacora
        agente = agente_nuevo

    if session["estado_ejecucion"] == "inalcanzable":
        texto = (
            "No cumples la edad mínima de 18 años para tramitar la licencia categoría P. "
            "El agente detuvo la planificación para evitar trámites o gastos innecesarios "
            "(el permiso provisional para 16 y 17 años del DS 5364 está fuera de alcance)."
        )
    elif agente.plan:
        pasos = ", ".join(a.descripcion for a in agente.plan)
        texto = (
            f"Con lo que ya tienes, te faltan {len(agente.plan)} pasos: {pasos}. "
            f"Tu siguiente paso es: {agente.plan[0].descripcion}."
        )
    elif session["estado_ejecucion"] == "exito":
        texto = "Ya completaste todos los requisitos y tienes tu licencia emitida."
    else:
        texto = "Se alcanzó el límite de 3 intentos fallidos. Conviene consultar directamente en la autoescuela o el SEGIP."

    return {
        "modo": "simbolico_offline",
        "creencias_detectadas": detectadas,
        "actualizo_perfil": menciona_perfil,
        "respuesta": texto,
    }


def clasificar_chat_offline(mensaje: str, session: dict[str, Any]) -> dict[str, Any]:
    """Clasificador determinista offline de intenciones para ``/api/chat``."""
    txt = mensaje.lower().strip()
    if any(k in txt for k in ("reiniciar", "empezar de nuevo", "volver a empezar", "reset")):
        return {"intent": "reiniciar", "creencias": ["mayor_18"], "respuesta": "", "modo": "simbolico_offline"}

    if any(k in txt for k in ("reprob", "fall", "no pude", "no aprob", "rechaz", "tuve un problema", "no logre", "no logré")):
        return {"intent": "reportar_fallo", "creencias": [], "respuesta": "", "modo": "simbolico_offline"}

    if any(k in txt for k in (
        "ya lo hice", "ya complete", "ya completé", "listo", "aprobe", "aprobé",
        "ya renov", "ya pague", "ya pagué", "siguiente paso", "terminé", "termine", "hecho",
    )):
        if session["estado_ejecucion"] == "en_curso" and "?" not in txt and "¿" not in txt:
            return {"intent": "reportar_exito", "creencias": [], "respuesta": "", "modo": "simbolico_offline"}

    detectadas = extraer_creencias_reglas(mensaje)
    if _menciona_perfil(txt, detectadas) and "?" not in txt and "¿" not in txt:
        return {"intent": "configurar_perfil", "creencias": detectadas, "respuesta": "", "modo": "simbolico_offline"}

    en_dominio = bool(detectadas) or any(
        k in txt for k in (
            "licencia", "segip", "segelic", "tramite", "trámite", "carnet", "cédula", "cedula",
            "antecedente", "médico", "medico", "autoescuela", "examen", "conducir", "manejar",
            "banco", "depósito", "deposito", "pago", "valorado", "edad", "18", "requisito",
            "paso", "cuesta", "bolivianos", "bs", "falta", "hola", "buenos días", "buenas",
        )
    )
    if not en_dominio:
        return {"intent": "fuera_de_dominio", "creencias": [], "respuesta": "", "modo": "simbolico_offline"}

    return {"intent": "pregunta", "creencias": [], "respuesta": "", "modo": "simbolico_offline"}


def _consultar_deepseek_json(
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    log_context: str,
) -> tuple[dict[str, Any], str] | None:
    """Ejecuta una llamada JSON segura al endpoint HTTPS de DeepSeek sin exponer secretos."""
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        return None
    model_name = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip() or "deepseek-chat"

    payload = json.dumps({
        "model": model_name,
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": messages,
    }).encode("utf-8")

    req = urllib.request.Request(
        DEEPSEEK_ENDPOINT,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw)
        data = json.loads(parsed["choices"][0]["message"]["content"])
        if not isinstance(data, dict):
            return None
        return data, model_name
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, KeyError, IndexError, TypeError):
        LOGGER.warning("Fallo al consultar DeepSeek API (%s); usando respaldo simbólico offline.", log_context)
        return None


def _filtrar_predicados(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return sorted({str(c) for c in raw if isinstance(c, str) and c in INITIAL_PREDICATES})


def clasificar_chat_deepseek(mensaje: str, session: dict[str, Any]) -> dict[str, Any] | None:
    """Usa DeepSeek como intérprete de intención y explicador sobre el estado del motor BDI."""
    agente: AgenteBDI = session["agente"]
    actual = agente.plan[0].descripcion if agente.plan else "ninguno"

    system_prompt = (
        "Eres el asistente especializado de un agente inteligente BDI+STRIPS que guía a ciudadanos en Bolivia "
        "EXCLUSIVAMENTE para sacar la primera licencia de conducir categoría P (mayores de 18 años, SEGIP-SEGELIC).\n"
        "Reglas estrictas:\n"
        "- Habla en español claro, cercano y sin jerga técnica (no digas BDI, STRIPS, BFS ni nombres de variables).\n"
        "- Nunca inventes trámites ni prometas pasos fuera del dominio.\n"
        "- ALCANCE ESTRICTO: Si el usuario pregunta o pide algo ajeno a la licencia de conducir en Bolivia "
        "(matemáticas como 2+2, clima, chistes, programación, historia, otros trámites), clasifica intent='fuera_de_dominio', "
        "NO respondas ni calcules la petición externa, y recuérdale amablemente en qué paso del trámite va.\n"
        f"- Predicados válidos: {sorted(INITIAL_PREDICATES)}.\n"
        f"- Estado actual del usuario -> ya tiene: {sorted(agente.B)} | paso actual pendiente: {actual} | estado: {session['estado_ejecucion']}.\n"
        "Clasifica la intención del mensaje y devuelve EXCLUSIVAMENTE un JSON válido con:\n"
        '1) "intent": uno de "reportar_exito", "reportar_fallo", "configurar_perfil", "reiniciar", "pregunta", o "fuera_de_dominio";\n'
        '2) "creencias": lista de predicados válidos cumplidos (solo si intent="configurar_perfil"; si cambia de perfil conserva mayor_18 salvo que diga ser menor de 18);\n'
        '3) "respuesta": frase breve y amable en español.'
    )

    historial_msgs = [
        {
            "role": "user" if item.get("rol") == "usuario" else "assistant",
            "content": str(item.get("texto", ""))[:300],
        }
        for item in session.get("chat", [])[-6:]
        if str(item.get("texto", "")).strip()
    ]
    res = _consultar_deepseek_json(
        [{"role": "system", "content": system_prompt}, *historial_msgs, {"role": "user", "content": mensaje}],
        max_tokens=320,
        log_context="/api/chat",
    )
    if res is None:
        return None
    data, model_name = res
    intent = str(data.get("intent", "pregunta"))
    if intent not in VALID_INTENTS:
        intent = "pregunta"
    return {
        "intent": intent,
        "creencias": _filtrar_predicados(data.get("creencias", [])),
        "respuesta": str(data.get("respuesta", "")).strip(),
        "modo": f"deepseek ({model_name})",
    }


def llamar_deepseek(mensaje: str, session: dict[str, Any]) -> dict[str, Any] | None:
    """Interpreta perfil o responde dudas puntuales para ``/api/asistente``."""
    agente: AgenteBDI = session["agente"]
    system_prompt = (
        "Eres el asistente amigable de un agente inteligente BDI+STRIPS que asesora a ciudadanos en Bolivia "
        "para sacar por primera vez la licencia de conducir categoría P (solo mayores de 18 años, SEGIP-SEGELIC). "
        "Habla en español sencillo, sin jerga técnica (no menciones BFS, STRIPS ni nombres de variables al usuario). "
        "NO inventes requisitos fuera de los pasos del agente.\n"
        f"Predicados posibles: {sorted(INITIAL_PREDICATES)}.\n"
        f"Estado actual -> Creencias: {sorted(agente.B)}, "
        f"Plan pendiente: {[a.descripcion for a in agente.plan]}, Estado: {session['estado_ejecucion']}.\n"
        "Responde EXCLUSIVAMENTE en JSON válido con estas tres claves:\n"
        '1) "actualizo_perfil": true si el usuario está contando su edad o qué documentos tiene/no tiene; false si solo hace una pregunta;\n'
        '2) "creencias_detectadas": lista con los predicados que el usuario sí cumple (ej. si dice que tiene 17 años o es menor, NO incluyas mayor_18 y devuelve []);\n'
        '3) "respuesta": explicación breve, clara y humana en español sobre qué pasos le faltan o qué debe hacer ahora.'
    )

    res = _consultar_deepseek_json(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": mensaje}],
        max_tokens=350,
        log_context="/api/asistente",
    )
    if res is None:
        return None
    data, model_name = res
    creencias_limpias = _filtrar_predicados(data.get("creencias_detectadas", []))
    respuesta = str(data.get("respuesta", "")).strip()
    if not respuesta:
        return None
    return {
        "modo": f"deepseek ({model_name})",
        "creencias_detectadas": creencias_limpias,
        "actualizo_perfil": bool(data.get("actualizo_perfil", bool(creencias_limpias))),
        "respuesta": respuesta,
    }
