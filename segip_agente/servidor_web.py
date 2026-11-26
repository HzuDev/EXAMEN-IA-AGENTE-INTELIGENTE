"""Servidor HTTP BFF seguro para la interfaz web del agente BDI + STRIPS.

Características de seguridad:
- Escucha en ``127.0.0.1`` por defecto (librería estándar, sin dependencias externas).
- Cabeceras CSP estrictas, cookies ``HttpOnly; SameSite=Lax``, tokens CSRF y lista blanca de rutas/archivos.
- Limitación de tasa por IP y validación estricta de cuerpos JSON.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from segip_agente.agente_bdi import AgenteBDI
from segip_agente.dominio import INITIAL_PREDICATES, PRESET_CASES
from segip_agente.interprete_nl import (
    clasificar_chat_deepseek,
    clasificar_chat_offline,
    llamar_deepseek,
    respuesta_offline,
)
from segip_agente.sesion_bdi import (
    SessionManager,
    avanzar_paso_bdi,
    deliberar_inicial,
    mensaje_guia_actual,
    serializar_estado,
)

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = (BASE_DIR / "web_static").resolve()
ENV_PATH = (BASE_DIR / ".env").resolve()
MAX_BODY_BYTES = 16 * 1024

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
LOGGER = logging.getLogger("segip_web_demo")

STATIC_ALLOWLIST = {
    "styles.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
}

DIAGRAM_ALLOWLIST = {
    "fig1_bpmn_proceso_actual.svg": "image/svg+xml; charset=utf-8",
    "fig2_prometheus_metas.svg": "image/svg+xml; charset=utf-8",
    "fig3_vision_general_bdi.svg": "image/svg+xml; charset=utf-8",
}

SESSION_MANAGER = SessionManager()


class RateLimiter:
    """Limitador por ventana deslizante en memoria para proteger los endpoints."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, list[float]] = {}

    def allow(self, key: str, limit: int, window_s: int = 60) -> bool:
        now = time.monotonic()
        cutoff = now - window_s
        with self._lock:
            stamps = [t for t in self._buckets.get(key, []) if t > cutoff]
            if len(stamps) >= limit:
                self._buckets[key] = stamps
                return False
            stamps.append(now)
            self._buckets[key] = stamps
            return True


RATE_LIMITER = RateLimiter()


def load_local_env(env_path: Path = ENV_PATH) -> None:
    """Carga variables permitidas desde ``.env`` local si existen (sin sobreescribir el entorno)."""
    if not env_path.is_file():
        return
    allowed_keys = {"DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "HOST", "PORT"}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip("'\"")
        if key in allowed_keys and val and key not in os.environ:
            os.environ[key] = val


class SegipDemoHandler(BaseHTTPRequestHandler):
    """Controlador HTTP del patrón Backend-for-Frontend (BFF) sobre el motor BDI."""

    server_version = "SegipBDI/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        LOGGER.info("%s - %s", self.address_string(), format % args)

    def _send_security_headers(self, no_store: bool = False) -> None:
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; object-src 'none'; frame-ancestors 'self'; "
            "base-uri 'self'; form-action 'self'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if no_store:
            self.send_header("Cache-Control", "no-store")

    def _send_json(self, status: int, payload: dict[str, Any], new_sid: str | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if new_sid:
            self.send_header("Set-Cookie", f"segip_sid={new_sid}; HttpOnly; SameSite=Lax; Path=/")
        self._send_security_headers(no_store=True)
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, path: Path, content_type: str, new_sid: str | None = None) -> None:
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Recurso no encontrado")
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if new_sid:
            self.send_header("Set-Cookie", f"segip_sid={new_sid}; HttpOnly; SameSite=Lax; Path=/")
        self._send_security_headers(no_store=False)
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY_BYTES:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _verify_csrf(self, session: dict[str, Any]) -> bool:
        token = self.headers.get("X-CSRF-Token", "")
        return bool(token) and hmac.compare_digest(token, session["csrf"])

    def do_GET(self) -> None:
        ip = self.client_address[0]
        if not RATE_LIMITER.allow(f"get:{ip}", limit=180):
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "Demasiadas solicitudes."})
            return

        path_only = self.path.split("?", 1)[0]
        session, is_new = SESSION_MANAGER.get_or_create(self.headers.get("Cookie"))
        new_sid = session["sid"] if is_new else None

        if path_only == "/":
            self._serve_file((STATIC_DIR / "index.html").resolve(), "text/html; charset=utf-8", new_sid=new_sid)
            return

        if path_only == "/widget":
            self._serve_file((STATIC_DIR / "widget.html").resolve(), "text/html; charset=utf-8", new_sid=new_sid)
            return

        if path_only.startswith("/static/"):
            fname = path_only[len("/static/"):]
            if fname in STATIC_ALLOWLIST:
                target = (STATIC_DIR / fname).resolve()
                if target.is_relative_to(STATIC_DIR):
                    self._serve_file(target, STATIC_ALLOWLIST[fname])
                    return
            self.send_error(HTTPStatus.NOT_FOUND, "Archivo no encontrado")
            return

        if path_only.startswith("/diagrams/"):
            fname = path_only[len("/diagrams/"):]
            if fname in DIAGRAM_ALLOWLIST:
                target = (BASE_DIR / fname).resolve()
                if target.is_relative_to(BASE_DIR):
                    self._serve_file(target, DIAGRAM_ALLOWLIST[fname])
                    return
            self.send_error(HTTPStatus.NOT_FOUND, "Diagrama no encontrado")
            return

        if path_only == "/api/estado":
            with SESSION_MANAGER.lock:
                payload = serializar_estado(session)
            self._send_json(HTTPStatus.OK, payload, new_sid=new_sid)
            return

        if path_only.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ruta de API no encontrada."})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Ruta no encontrada")

    def do_POST(self) -> None:
        ip = self.client_address[0]
        if not RATE_LIMITER.allow(f"post:{ip}", limit=90):
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "Límite de peticiones excedido."})
            return

        path_only = self.path.split("?", 1)[0]
        session, is_new = SESSION_MANAGER.get_or_create(self.headers.get("Cookie"))
        if is_new or not self._verify_csrf(session):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Token CSRF inválido o sesión expirada."})
            return

        body = self._read_json_body()
        if body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Cuerpo JSON inválido o demasiado grande."})
            return

        if path_only == "/api/iniciar":
            self._handle_iniciar(session, body)
        elif path_only == "/api/paso":
            self._handle_paso(session, body)
        elif path_only == "/api/chat":
            self._handle_chat(ip, session, body)
        elif path_only == "/api/asistente":
            self._handle_asistente(ip, session, body)
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint no encontrado."})

    def _handle_iniciar(self, session: dict[str, Any], body: dict[str, Any]) -> None:
        caso = body.get("caso")
        creencias_req = body.get("creencias")
        if isinstance(caso, str) and caso in PRESET_CASES:
            creencias_set = set(PRESET_CASES[caso]["creencias"])
            nota = f"Cargado {PRESET_CASES[caso]['titulo']}."
        elif isinstance(creencias_req, list) and all(isinstance(x, str) and x in INITIAL_PREDICATES for x in creencias_req):
            creencias_set = set(creencias_req)
            nota = "Planificación iniciada desde selección manual."
        else:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Parámetros de inicio no válidos."})
            return

        with SESSION_MANAGER.lock:
            agente_nuevo = AgenteBDI(creencias_set, lambda _a: True)
            estado, bitacora = deliberar_inicial(agente_nuevo, nota)
            session["agente"] = agente_nuevo
            session["estado_ejecucion"] = estado
            session["bitacora"] = bitacora
            session["chat"] = [{"rol": "agente", "texto": mensaje_guia_actual(session, nota)}]
            payload = serializar_estado(session)
        self._send_json(HTTPStatus.OK, payload)

    def _handle_paso(self, session: dict[str, Any], body: dict[str, Any]) -> None:
        exito = body.get("exito")
        if not isinstance(exito, bool):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "El campo 'exito' debe ser booleano."})
            return

        with SESSION_MANAGER.lock:
            accion_prev = session["agente"].plan[0].descripcion if session["agente"].plan else ""
            avanzar_paso_bdi(session, exito)
            if accion_prev:
                session["chat"].append({
                    "rol": "usuario",
                    "texto": f"{'Completé' if exito else 'Fallé / no pude completar'}: {accion_prev}.",
                })
            prefijo = "Bien." if exito else "Entendido, no pasa nada."
            session["chat"].append({"rol": "agente", "texto": mensaje_guia_actual(session, prefijo)})
            payload = serializar_estado(session)
        self._send_json(HTTPStatus.OK, payload)

    def _handle_chat(self, ip: str, session: dict[str, Any], body: dict[str, Any]) -> None:
        if not RATE_LIMITER.allow(f"llm:{ip}", limit=25):
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "Límite de mensajes alcanzado."})
            return

        mensaje = body.get("mensaje")
        usar_deepseek = body.get("usar_deepseek", True)
        if not isinstance(mensaje, str) or not isinstance(usar_deepseek, bool):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Campos de chat no válidos."})
            return
        mensaje = mensaje.strip()
        if not (1 <= len(mensaje) <= 400):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "El mensaje debe tener entre 1 y 400 caracteres."})
            return

        parsed = clasificar_chat_deepseek(mensaje, session) if usar_deepseek else None
        if parsed is None:
            parsed = clasificar_chat_offline(mensaje, session)

        with SESSION_MANAGER.lock:
            session["chat"].append({"rol": "usuario", "texto": mensaje})
            intent = parsed["intent"]
            prefijo = parsed["respuesta"]

            if intent == "reiniciar":
                agente_nuevo = AgenteBDI({"mayor_18"}, lambda _a: True)
                estado, bitacora = deliberar_inicial(agente_nuevo, "Nueva conversación iniciada.")
                session["agente"] = agente_nuevo
                session["estado_ejecucion"] = estado
                session["bitacora"] = bitacora
                reply = mensaje_guia_actual(session, prefijo or "Empecemos de nuevo.")
            elif intent == "configurar_perfil":
                agente_nuevo = AgenteBDI(set(parsed["creencias"]), lambda _a: True)
                estado, bitacora = deliberar_inicial(agente_nuevo, f"Perfil actualizado ({parsed['modo']}).")
                session["agente"] = agente_nuevo
                session["estado_ejecucion"] = estado
                session["bitacora"] = bitacora
                reply = mensaje_guia_actual(session, prefijo)
            elif intent == "reportar_exito" and session["estado_ejecucion"] == "en_curso":
                avanzar_paso_bdi(session, True)
                reply = mensaje_guia_actual(session, prefijo or "¡Perfecto!")
            elif intent == "reportar_fallo" and session["estado_ejecucion"] == "en_curso":
                avanzar_paso_bdi(session, False)
                reply = mensaje_guia_actual(session, prefijo or "Entendido.")
            elif intent == "fuera_de_dominio":
                reply = (
                    "Soy un agente especializado únicamente en orientar el trámite de la primera licencia de conducir "
                    "categoría P en el SEGIP-SEGELIC de Bolivia, por lo que no respondo consultas ajenas al trámite. "
                    + mensaje_guia_actual(session)
                )
            else:
                reply = prefijo if prefijo else mensaje_guia_actual(session)

            etiqueta_map = {
                "fuera_de_dominio": "Fuera de dominio · Solo trámites SEGIP Cat. P",
                "pregunta": "Asesoría SEGIP · Basado en tu estado actual",
            }
            session["chat"].append({
                "rol": "agente",
                "texto": reply,
                "modo": parsed["modo"],
                "etiqueta": etiqueta_map.get(intent, "Motor BDI + STRIPS actualizó tu ruta"),
            })
            payload = serializar_estado(session)
            payload["chat_modo"] = parsed["modo"]
        self._send_json(HTTPStatus.OK, payload)

    def _handle_asistente(self, ip: str, session: dict[str, Any], body: dict[str, Any]) -> None:
        if not RATE_LIMITER.allow(f"llm:{ip}", limit=15):
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "Límite de consultas al asistente alcanzado."})
            return

        mensaje = body.get("mensaje")
        usar_deepseek = body.get("usar_deepseek", True)
        aplicar_creencias = body.get("aplicar_creencias", True)
        if not isinstance(mensaje, str) or not isinstance(usar_deepseek, bool) or not isinstance(aplicar_creencias, bool):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Campos de consulta no válidos."})
            return
        mensaje = mensaje.strip()
        if not (1 <= len(mensaje) <= 400):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "El mensaje debe tener entre 1 y 400 caracteres."})
            return

        llm_res = llamar_deepseek(mensaje, session) if usar_deepseek else None
        with SESSION_MANAGER.lock:
            if llm_res is not None:
                detectadas = llm_res["creencias_detectadas"]
                if aplicar_creencias and llm_res.get("actualizo_perfil", False):
                    agente_nuevo = AgenteBDI(set(detectadas), lambda _a: True)
                    estado, bitacora = deliberar_inicial(
                        agente_nuevo,
                        f"Situación interpretada por asistente ({llm_res['modo']}) y planificada por el motor simbólico.",
                    )
                    session["agente"] = agente_nuevo
                    session["estado_ejecucion"] = estado
                    session["bitacora"] = bitacora
                asistente_out = llm_res
            else:
                asistente_out = respuesta_offline(mensaje, session, aplicar_creencias)
            payload = serializar_estado(session)
            payload["asistente"] = asistente_out
        self._send_json(HTTPStatus.OK, payload)


def main() -> None:
    """Inicia el servidor HTTP local en ``HOST:PORT`` (restringido a localhost por defecto)."""
    load_local_env()
    raw_host = os.environ.get("HOST", "127.0.0.1").strip()
    if raw_host not in ("127.0.0.1", "localhost"):
        LOGGER.warning("Por seguridad local, HOST=%s se restringe a 127.0.0.1.", raw_host)
        raw_host = "127.0.0.1"

    try:
        port = int(os.environ.get("PORT", "8000"))
        if not (1024 <= port <= 65535):
            port = 8000
    except ValueError:
        port = 8000

    server = ThreadingHTTPServer((raw_host, port), SegipDemoHandler)
    LOGGER.info("Demo web SEGIP BDI+STRIPS escuchando en http://%s:%d", raw_host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Servidor detenido.")
    finally:
        server.server_close()
