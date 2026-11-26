# Agente Inteligente BDI con Planificación STRIPS — Licencia Categoría P (SEGIP–SEGELIC, La Paz)

Sistema de Inteligencia Artificial simbólica diseñado bajo arquitectura **BDI (*Belief–Desire–Intention*)** con compromiso *single-minded* y planificación clásica **STRIPS / PDDL** (búsqueda progresiva en anchura, **BFS**) para guiar paso a paso —en consola o vía web **24/7**— la obtención de la **primera licencia de conducir categoría P (Particular)** en el **SEGIP–SEGELIC**, con foco operativo en el departamento y ciudad de **La Paz, Bolivia**.

> **Principio arquitectónico fundamental (cero alucinaciones):**  
> El núcleo que decide elegibilidad, calcula el plan óptimo y replanifica ante fallos es **100 % simbólico y determinista** (`segip_agente/planificador.py` + `segip_agente/agente_bdi.py`). La integración opcional de `deepseek-chat` en el servidor web actúa exclusivamente como capa conversacional auxiliar para traducir lenguaje natural a predicados validados por lista blanca o redactar explicaciones; **nunca** sustituye al planificador.

---

## Tabla de contenidos

1. [Arquitectura modular y separación de responsabilidades](#1-arquitectura-modular-y-separación-de-responsabilidades)
2. [Correspondencia teórica (BDI + STRIPS)](#2-correspondencia-teórica-bdi--strips)
3. [Estructura del repositorio](#3-estructura-del-repositorio)
4. [Instalación y ejecución rápida](#4-instalación-y-ejecución-rápida)
5. [Pruebas automatizadas y validación cruzada PDDL](#5-pruebas-automatizadas-y-validación-cruzada-pddl)
6. [Resultados verificados](#6-resultados-verificados)
7. [Seguridad y buenas prácticas](#7-seguridad-y-buenas-prácticas)

---

## 1. Arquitectura modular y separación de responsabilidades

El código fuente sigue una separación estricta por capas dentro del paquete [`segip_agente/`](segip_agente/), sin dependencias externas de Python:

```text
  [ Usuario (Consola / Navegador 24/7) ]
                   │
      ┌────────────┴────────────┐
      ▼                         ▼
[ entornos.py ]         [ servidor_web.py ]  (HTTP BFF + CSP/CSRF/RateLimit)
(CLI & simulador)               │
      │                         ├──► [ interprete_nl.py ] (Reglas offline / DeepSeek opcional)
      │                         │
      │                         ▼
      │                 [ sesion_bdi.py ]     (Estado web, bitácora y serialización)
      │                         │
      └────────────┬────────────┘
                   ▼
           [ agente_bdi.py ]     (Ciclo BDI single-minded: brf, options, filter, plan, sound, succeeded)
                   │
                   ▼
          [ planificador.py ]    (Búsqueda progresiva BFS genérica sobre STRIPS)
                   │
                   ▼
            [ dominio.py ]       (Ontología SEGIP: 8 predicados, 7 AccionSTRIPS, 6 casos)
```

| Módulo | Responsabilidad única |
|---|---|
| [`segip_agente/dominio.py`](segip_agente/dominio.py) | Define los predicados válidos (`INITIAL_PREDICATES`, `ALL_PREDICATES`), la clase inmutable `AccionSTRIPS`, los 7 operadores (`crear_acciones()`) y los 6 escenarios de prueba. |
| [`segip_agente/planificador.py`](segip_agente/planificador.py) | Implementa la función de transición `aplicar(estado, accion)` y la búsqueda progresiva BFS (`planificar_strips_metricas`, `planificar_strips`). Independiente del dominio. |
| [`segip_agente/agente_bdi.py`](segip_agente/agente_bdi.py) | Implementa `AgenteBDI` (compromiso *single-minded*, monitoreo, replanificación sin repetir trámites, límite `max_reintentos = 3`) y `MetricasEpisodio`. |
| [`segip_agente/entornos.py`](segip_agente/entornos.py) | Provee `EntornoGuionado` (pruebas deterministas), `entorno_interactivo` (consola `s/n`) y las suites `demo()` y `pruebas()`. |
| [`segip_agente/interprete_nl.py`](segip_agente/interprete_nl.py) | Traductor auxiliar de lenguaje natural a predicados/intenciones mediante reglas deterministas offline o cliente HTTPS opcional de DeepSeek. |
| [`segip_agente/sesion_bdi.py`](segip_agente/sesion_bdi.py) | Orquesta sesiones BDI en memoria (`SessionManager`), avance paso a paso (`avanzar_paso_bdi`) y serialización JSON para el frontend. |
| [`segip_agente/servidor_web.py`](segip_agente/servidor_web.py) | Servidor HTTP concurrente (`SegipDemoHandler`) con patrón BFF, cabeceras de seguridad, CSRF, cookies `HttpOnly` y limitación de tasa. |

Para compatibilidad directa, los scripts de raíz [`agente_bdi_segip.py`](agente_bdi_segip.py) y [`web_demo.py`](web_demo.py) actúan como puntos de entrada ligeros que delegan al paquete `segip_agente/`.

---

## 2. Correspondencia teórica (BDI + STRIPS)

### Ciclo BDI (Wooldridge, 2009, cap. 4)
| Función teórica | Método en `AgenteBDI` | Comportamiento implementado |
|---|---|---|
| `brf` | `revisar_creencias(accion, exito)` | Si `exito=True`, actualiza `B := (B - Del) ∪ Add`; si falla, conserva intactos los logros previos. |
| `options` | `opciones()` | Genera `{"licencia_emitida"}` mientras la meta no pertenezca a `B`. |
| `filter` | `filtrar(deseos)` | Adopta la meta como intención comprometida `I`. |
| `plan` | `planificar()` | Invoca BFS sobre el espacio de estados STRIPS ($\le 2^8 = 256$ estados). |
| `sound` | `plan_valido()` | Verifica antes de ejecutar cada acción que sus precondiciones sigan vigentes en `B`. |
| `succeeded` | `exito()` | Comprueba `I ⊆ B`. |

### Dominio STRIPS (8 predicados, 7 operadores)
- **Predicados:** `mayor_18`, `ci_vigente`, `pago_antecedentes`, `cert_antecedentes`, `cert_medico`, `cert_conduccion`, `pago_segip`, `licencia_emitida`.
- **Operadores:** `renovar_ci` → *(rama paralela tras `ci_vigente`:)* `pagar_antecedentes` + `obtener_antecedentes`, `realizar_examen_medico`, `rendir_examen_autoescuela`, `pagar_valorado_segip` → `tramitar_en_segip`.
- **Marco normativo de referencia:** **Ley N.º 145** (creación de SEGIP y SEGELIC), **Resolución Administrativa SEGIP/DGE/N° 745/2017** (Reglamento Técnico Operativo de Licencias) y exclusión explícita del **DS N.º 5364** (autorización provisional 16–17 años). Cada operador en [`segip_agente/dominio.py`](segip_agente/dominio.py) declara su atributo `fuente` diferenciando norma de supuestos de modelado.

---

## 3. Estructura del repositorio

```text
.
├── segip_agente/                            # Paquete Python modular (0 dependencias externas)
│   ├── __init__.py
│   ├── __main__.py                          # Permite ejecutar `python3 -m segip_agente`
│   ├── dominio.py
│   ├── planificador.py
│   ├── agente_bdi.py
│   ├── entornos.py
│   ├── interprete_nl.py
│   ├── sesion_bdi.py
│   └── servidor_web.py
├── tests/                                   # Suite unittest (planificador, BDI, PDDL, API web)
│   ├── test_strips_planner.py
│   ├── test_bdi_agent.py
│   ├── test_pddl_consistency.py
│   └── test_web_service.py
├── web_static/                              # Frontend HTML/CSS/JS y widget incrustable
├── agente_bdi_segip.py                      # CLI principal (demo | pruebas | interactivo)
├── web_demo.py                              # Servidor web local 24/7
├── segip_dominio.pddl                       # Dominio formal PDDL 1.2
├── problema_caso*.pddl                      # 5 instancias PDDL para pyperplan
├── fig1_bpmn_proceso_actual.svg             # Diagrama BPMN 2.0 (usado en la demo web)
├── fig2_prometheus_metas.svg                # Jerarquía de metas Prometheus (demo web)
├── fig3_vision_general_bdi.svg              # Visión general del agente BDI (demo web)
├── pyproject.toml
├── .env.example
└── .gitignore
```

---

## 4. Instalación y ejecución rápida

Requisitos: **Python 3.10 o superior** (no requiere `pip install` para el agente ni para la interfaz web).

### Modo consola
```bash
# 1. Ejecutar los 3 casos base (submeta automática, replanificación, inelegibilidad)
python3 agente_bdi_segip.py demo

# 2. Ejecutar los 6 casos completos y mostrar tabla de métricas BFS
python3 agente_bdi_segip.py pruebas

# 3. Modo interactivo paso a paso (respondiendo s/n)
python3 agente_bdi_segip.py interactivo

# Equivalente usando el paquete directamente:
python3 -m segip_agente pruebas
```

### Interfaz web interactiva (24/7)
1. *(Opcional)* Si deseas habilitar la capa conversacional con DeepSeek API, crea tu `.env` a partir de la plantilla:
   ```bash
   cp .env.example .env
   ```
   *(El archivo `.env` está excluido en `.gitignore`. Sin `.env`, la aplicación funciona íntegramente en modo simbólico offline).*
2. Inicia el servidor local:
   ```bash
   python3 web_demo.py
   ```
3. Abre en tu navegador: **`http://127.0.0.1:8000`** (vista incrustable en `/widget`).

---

## 5. Pruebas automatizadas y validación cruzada PDDL

### Suite de pruebas unitarias e integración (`unittest` / `pytest`)
```bash
python3 -m unittest discover -s tests -v
```
Cubre:
- **`test_strips_planner.py`**: transiciones STRIPS, optimalidad BFS, submeta automática y detección de inalcanzabilidad.
- **`test_bdi_agent.py`**: ciclo de Wooldridge, replanificación sin repetir trámites, invalidación de plan (`plan_valido`) y límite de reintentos.
- **`test_pddl_consistency.py`**: consistencia 1:1 entre predicados/acciones en Python y [`segip_dominio.pddl`](segip_dominio.pddl) + 5 archivos `.pddl`.
- **`test_web_service.py`**: extractor offline de creencias, bloqueo fuera de dominio, flujo HTTP completo con cookies `HttpOnly`, validación CSRF y *fallback* seguro ante fallos de red/API sin exponer claves.

### Validación cruzada con `pyperplan`
```bash
pip install pyperplan
pyperplan -s bfs segip_dominio.pddl problema_caso1_submeta.pddl
pyperplan -s bfs segip_dominio.pddl problema_caso2_replanificacion.pddl
pyperplan -s bfs segip_dominio.pddl problema_caso3_inelegible.pddl
pyperplan -s bfs segip_dominio.pddl problema_caso4_certificados_listos.pddl
pyperplan -s bfs segip_dominio.pddl problema_caso6_ci_vigente.pddl
```

---

## 6. Resultados verificados

| Caso | Escenario | Éxito | Longitud inicial | Nodos BFS (Python) | Replan. | Trámites repetidos | `pyperplan -s bfs` |
|---|---|---|---|---|---|---|---|
| **Caso 1** | Mayor de 18, CI vencido | Sí | 7 | 34 | 0 | **0** | Idéntico (7 acc. / 34 nodos) |
| **Caso 2** | Falla 1 vez en autoescuela | Sí | 7 | 34 + 9 | 1 | **0** | Idéntico (3 acc. / 9 nodos) |
| **Caso 3** | Menor de 18 años | No | N/A | 17 | 0 | **0** | Sin solución (1 nodo *grounding*) |
| **Caso 4** | Certificados ya obtenidos | Sí | 2 | 5 | 0 | **0** | Idéntico (2 acc. / 5 nodos) |
| **Caso 5** | 3 fallos seguidos (`max=3`) | No | 6 | 33 + 9 + 9 | 2 | **0** | Equivalente al Caso 2 |
| **Caso 6** | Cédula ya vigente | Sí | 6 | 33 | 0 | **0** | Idéntico (6 acc. / 33 nodos) |

---

## 7. Seguridad y buenas prácticas

- **Protección de credenciales:** `.env` excluido en `.gitignore`; la clave `DEEPSEEK_API_KEY` nunca se envía al navegador ni aparece en logs.
- **Control estricto del LLM:** respuestas en JSON estructurado, filtrado de predicados contra `INITIAL_PREDICATES` y rechazo explícito de consultas ajenas al trámite (`fuera_de_dominio`).
- **Endurecimiento HTTP:** `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, cookies `HttpOnly; SameSite=Lax`, validación `X-CSRF-Token`, *rate limiting* por IP y escucha restringida a `127.0.0.1` en entorno local.
