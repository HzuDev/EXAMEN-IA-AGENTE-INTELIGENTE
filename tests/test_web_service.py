"""Pruebas offline y HTTP del servicio web BFF, NLU offline, seguridad CSRF y fallback LLM."""
from __future__ import annotations

import http.client
import json
import os
import threading
import unittest
import urllib.error
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from segip_agente.interprete_nl import (
    clasificar_chat_deepseek,
    clasificar_chat_offline,
    extraer_creencias_reglas,
)
from segip_agente.servidor_web import RATE_LIMITER, SESSION_MANAGER, SegipDemoHandler
from segip_agente.sesion_bdi import avanzar_paso_bdi, crear_sesion_estado


class TestNLOfflineYEstado(unittest.TestCase):
    def test_extractor_reglas_edad_y_documentos(self) -> None:
        self.assertEqual(
            extraer_creencias_reglas("Tengo 22 años, mi carnet vigente y certificado médico"),
            ["cert_medico", "ci_vigente", "mayor_18"],
        )
        self.assertEqual(extraer_creencias_reglas("Tengo 17 años y quiero sacar licencia"), [])

    def test_clasificador_fuera_de_dominio(self) -> None:
        sess = crear_sesion_estado({"mayor_18"})
        res = clasificar_chat_offline("¿Cuánto es 2 + 2 y qué clima hace?", sess)
        self.assertEqual(res["intent"], "fuera_de_dominio")

    def test_avanzar_paso_replanifica_en_sesion(self) -> None:
        sess = crear_sesion_estado({"mayor_18", "ci_vigente"})
        # Simula éxito en los primeros 3 pasos hasta llegar a rendir_examen_autoescuela
        for _ in range(3):
            avanzar_paso_bdi(sess, True)
        self.assertEqual(sess["agente"].plan[0].nombre, "rendir_examen_autoescuela")
        avanzar_paso_bdi(sess, False)
        self.assertEqual(sess["estado_ejecucion"], "en_curso")
        self.assertEqual(sess["agente"].metricas.replanificaciones, 1)
        self.assertEqual(sess["agente"].plan[0].nombre, "rendir_examen_autoescuela")

    def test_deepseek_error_hace_fallback_sin_filtrar_api_key(self) -> None:
        sess = crear_sesion_estado({"mayor_18"})
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-secret-test-123"}):
            with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("timeout")):
                with self.assertLogs("segip_web_demo", level="WARNING") as logs:
                    res = clasificar_chat_deepseek("Hola", sess)
        self.assertIsNone(res)
        self.assertNotIn("sk-secret-test-123", "\n".join(logs.output))


class TestServidorHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        SESSION_MANAGER.sessions.clear()
        RATE_LIMITER._buckets.clear()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), SegipDemoHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        req_headers = dict(headers or {})
        raw_body = None
        if body is not None:
            raw_body = json.dumps(body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
            req_headers["Content-Length"] = str(len(raw_body))
        conn.request(method, path, body=raw_body, headers=req_headers)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, resp_headers, data

    def test_flujo_completo_cookie_csrf_y_chat(self) -> None:
        # 1. GET /api/estado emite cookie HttpOnly y CSRF token
        status, hdrs, raw = self._request("GET", "/api/estado")
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", hdrs.get("set-cookie", ""))
        self.assertIn("Content-Security-Policy".lower(), hdrs)
        cookie = hdrs["set-cookie"].split(";", 1)[0]
        estado = json.loads(raw)
        csrf = estado["csrf_token"]

        # 2. POST sin CSRF debe ser rechazado con 403
        st_no_csrf, _, _ = self._request("POST", "/api/iniciar", {"caso": "caso1"}, {"Cookie": cookie})
        self.assertEqual(st_no_csrf, 403)

        # 3. POST /api/iniciar con CSRF válido carga caso 3 (inelegible)
        st_init, _, raw_init = self._request(
            "POST",
            "/api/iniciar",
            {"caso": "caso3"},
            {"Cookie": cookie, "X-CSRF-Token": csrf},
        )
        self.assertEqual(st_init, 200)
        self.assertEqual(json.loads(raw_init)["estado_ejecucion"], "inalcanzable")

        # 4. POST /api/chat en modo offline bloquea consulta fuera de dominio
        st_chat, _, raw_chat = self._request(
            "POST",
            "/api/chat",
            {"mensaje": "cuanto es 2+2", "usar_deepseek": False},
            {"Cookie": cookie, "X-CSRF-Token": csrf},
        )
        self.assertEqual(st_chat, 200)
        ultimo = json.loads(raw_chat)["chat"][-1]
        self.assertEqual(ultimo["modo"], "simbolico_offline")
        self.assertIn("Fuera de dominio", ultimo["etiqueta"])


if __name__ == "__main__":
    unittest.main()
