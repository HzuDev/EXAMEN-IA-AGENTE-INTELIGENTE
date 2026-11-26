(() => {
  "use strict";

  let csrfToken = "";
  let busy = false;
  let autoPlayTimer = null;

  const HUMAN_ACTIONS = {
    renovar_ci: { titulo: "Renovar cédula de identidad", lugar: "SEGIP" },
    pagar_antecedentes: { titulo: "Pagar tasa de antecedentes", lugar: "Entidad recaudadora" },
    obtener_antecedentes: { titulo: "Sacar certificado de antecedentes", lugar: "Policía (FELCC/FELCN/Tránsito)" },
    realizar_examen_medico: { titulo: "Hacer examen médico", lugar: "Centro de salud acreditado" },
    rendir_examen_autoescuela: { titulo: "Aprobar examen de conducción", lugar: "Autoescuela autorizada" },
    pagar_valorado_segip: { titulo: "Pagar depósito SEGIP (Bs. 225)", lugar: "Banco Unión" },
    tramitar_en_segip: { titulo: "Presentar carpeta y emitir licencia", lugar: "Ventanilla SEGIP" },
  };

  const elError = document.getElementById("error-banner");
  const elBadgeDeepseek = document.getElementById("badge-deepseek");
  const elBtnReset = document.getElementById("btn-reset");
  const elQuickBar = document.getElementById("quick-bar");
  const elChatMessages = document.getElementById("chat-messages");
  const elStepActions = document.getElementById("step-actions");
  const elStepActionsLabel = document.getElementById("step-actions-label");
  const elBtnStepOk = document.getElementById("btn-step-ok");
  const elBtnStepFail = document.getElementById("btn-step-fail");
  const elChatForm = document.getElementById("chat-form");
  const elChatInput = document.getElementById("chat-input");
  const elChkDeepseek = document.getElementById("chk-use-deepseek");
  const elBtnSend = document.getElementById("btn-send");

  const elStatePill = document.getElementById("state-pill");
  const elRouteSummary = document.getElementById("route-summary");
  const elProgressFill = document.getElementById("progress-fill");
  const elPlanTimeline = document.getElementById("plan-timeline");
  const elBtnAutoplay = document.getElementById("btn-autoplay");
  const elBtnDemoReplan = document.getElementById("btn-demo-replan");

  const elBdiBeliefs = document.getElementById("bdi-beliefs");
  const elBdiIntentions = document.getElementById("bdi-intentions");
  const elBdiMetrics = document.getElementById("bdi-metrics");
  const elTraceLog = document.getElementById("trace-log");
  const elDiagramTabs = document.getElementById("diagram-tabs");
  const elDiagramImg = document.getElementById("diagram-img");

  function stopAutoPlay() {
    if (autoPlayTimer !== null) {
      clearTimeout(autoPlayTimer);
      autoPlayTimer = null;
    }
  }

  function showError(msg) {
    if (!msg) {
      elError.classList.add("hidden");
      elError.textContent = "";
      return;
    }
    elError.textContent = msg;
    elError.classList.remove("hidden");
  }

  function setBusy(state) {
    busy = state;
    if (elBtnSend) elBtnSend.disabled = state;
    if (elBtnReset) elBtnReset.disabled = state;
    if (elBtnStepOk) elBtnStepOk.disabled = state;
    if (elBtnStepFail) elBtnStepFail.disabled = state;
    if (elBtnAutoplay) elBtnAutoplay.disabled = state;
    if (elBtnDemoReplan) elBtnDemoReplan.disabled = state;
    if (elQuickBar) {
      elQuickBar.querySelectorAll("button").forEach((b) => { b.disabled = state; });
    }
  }

  async function parseJsonResponse(resp) {
    const ct = resp.headers.get("Content-Type") || "";
    if (!ct.includes("application/json")) {
      throw new Error("El servidor devolvió una respuesta no JSON. Detén web_demo.py con Ctrl+C y vuelve a ejecutarlo.");
    }
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "Error en la operación.");
    return data;
  }

  async function apiGet(url) {
    const resp = await fetch(url, {
      method: "GET",
      credentials: "same-origin",
      headers: { "Accept": "application/json" },
    });
    return parseJsonResponse(resp);
  }

  async function apiPost(url, payload) {
    const resp = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-CSRF-Token": csrfToken,
      },
      body: JSON.stringify(payload),
    });
    return parseJsonResponse(resp);
  }

  function renderChat(data) {
    if (!elChatMessages) return;
    elChatMessages.replaceChildren();
    (data.chat || []).forEach((m) => {
      const bubble = document.createElement("div");
      bubble.className = m.rol === "usuario" ? "msg msg-usuario" : "msg msg-agente";
      bubble.textContent = m.texto;

      if (m.rol === "agente" && (m.etiqueta || m.modo)) {
        const meta = document.createElement("span");
        meta.className = "msg-meta";
        meta.textContent = m.etiqueta || (m.modo.startsWith("deepseek")
          ? "Motor BDI + STRIPS · Voz DeepSeek"
          : "Modo simbólico offline");
        bubble.appendChild(meta);
      }
      elChatMessages.appendChild(bubble);
    });
    elChatMessages.scrollTop = elChatMessages.scrollHeight;

    if (elStepActions && elStepActionsLabel) {
      if (data.estado_ejecucion === "en_curso" && data.accion_actual) {
        const h = HUMAN_ACTIONS[data.accion_actual.nombre] || { titulo: data.accion_actual.descripcion };
        elStepActionsLabel.textContent = `Paso actual: ${h.titulo}`;
        elStepActions.classList.remove("hidden");
      } else {
        elStepActions.classList.add("hidden");
      }
    }
  }

  function renderRoute(data) {
    if (elStatePill) {
      const labels = {
        en_curso: "En curso",
        exito: "Licencia emitida",
        inalcanzable: "No elegible",
        limite_reintentos: "Detenido",
      };
      elStatePill.className = `state-pill ${data.estado_ejecucion}`;
      elStatePill.textContent = labels[data.estado_ejecucion] || data.estado_ejecucion;
    }

    if (!elPlanTimeline) return;

    const done = data.metricas.acciones_exitosas || [];
    const pending = data.plan || [];
    const total = done.length + pending.length;

    if (elRouteSummary) {
      if (data.estado_ejecucion === "inalcanzable") {
        elRouteSummary.textContent = "Falta cumplir mayoría de edad (18 años).";
      } else if (data.estado_ejecucion === "exito") {
        elRouteSummary.textContent = `${done.length} de ${total} pasos completados (0 repetidos).`;
      } else {
        elRouteSummary.textContent = `${done.length} de ${total} pasos completados.`;
      }
    }

    if (elProgressFill) {
      const ratio = total > 0 ? done.length / total : 0;
      elProgressFill.style.transform = `scaleX(${ratio})`;
    }

    if (elBtnAutoplay) {
      elBtnAutoplay.classList.toggle("hidden", data.estado_ejecucion !== "en_curso");
    }

    elPlanTimeline.replaceChildren();
    let idxNum = 1;

    done.forEach((name) => {
      const h = HUMAN_ACTIONS[name] || { titulo: name, lugar: "" };
      const li = document.createElement("li");
      li.className = "step-item done";

      const left = document.createElement("div");
      left.className = "step-left";
      const badge = document.createElement("span");
      badge.className = "step-badge";
      badge.textContent = "✓";
      const txt = document.createElement("div");
      const n = document.createElement("div");
      n.className = "step-name";
      n.textContent = `${idxNum}. ${h.titulo}`;
      const p = document.createElement("div");
      p.className = "step-place";
      p.textContent = h.lugar;
      txt.appendChild(n);
      txt.appendChild(p);
      left.appendChild(badge);
      left.appendChild(txt);
      li.appendChild(left);
      elPlanTimeline.appendChild(li);
      idxNum += 1;
    });

    pending.forEach((a, idx) => {
      const h = HUMAN_ACTIONS[a.nombre] || { titulo: a.descripcion, lugar: "" };
      const isCur = idx === 0 && data.estado_ejecucion === "en_curso";
      const li = document.createElement("li");
      li.className = isCur ? "step-item current" : "step-item";

      const left = document.createElement("div");
      left.className = "step-left";
      const badge = document.createElement("span");
      badge.className = "step-badge";
      badge.textContent = String(idxNum);
      const txt = document.createElement("div");
      const n = document.createElement("div");
      n.className = "step-name";
      n.textContent = `${idxNum}. ${h.titulo}`;
      const p = document.createElement("div");
      p.className = "step-place";
      p.textContent = h.lugar;
      txt.appendChild(n);
      txt.appendChild(p);
      left.appendChild(badge);
      left.appendChild(txt);
      li.appendChild(left);
      elPlanTimeline.appendChild(li);
      idxNum += 1;
    });
  }

  function renderTech(data) {
    if (elBdiBeliefs) {
      elBdiBeliefs.replaceChildren();
      if (!data.creencias.length) {
        const s = document.createElement("span");
        s.className = "step-place";
        s.textContent = "∅ (vacío)";
        elBdiBeliefs.appendChild(s);
      } else {
        data.creencias.forEach((b) => {
          const c = document.createElement("span");
          c.className = "chip";
          c.textContent = b;
          elBdiBeliefs.appendChild(c);
        });
      }
    }
    if (elBdiIntentions) {
      const dTxt = data.deseos.join(", ") || "∅";
      const iTxt = data.intenciones.join(", ") || "∅";
      elBdiIntentions.textContent = `D = {${dTxt}} | I = {${iTxt}}`;
    }
    if (elBdiMetrics) {
      elBdiMetrics.replaceChildren();
      const m = data.metricas;
      [
        `Plan inicial: ${m.plan_inicial_len ?? "N/A"}`,
        `Nodos BFS: ${m.nodos_por_plan.join(" + ") || "0"}`,
        `Replanificaciones: ${m.replanificaciones}`,
        `Repetidos: ${m.tramites_repetidos}`,
        `Tiempo: ${m.tiempo_planificacion_ms} ms`,
      ].forEach((t) => {
        const s = document.createElement("span");
        s.textContent = t;
        elBdiMetrics.appendChild(s);
      });
    }
    if (elTraceLog) {
      elTraceLog.replaceChildren();
      (data.bitacora || []).forEach((e) => {
        const li = document.createElement("li");
        li.className = `trace-entry ${e.tipo || "info"}`;
        li.textContent = e.texto;
        elTraceLog.appendChild(li);
      });
    }
  }

  function renderAll(data) {
    if (data.csrf_token) csrfToken = data.csrf_token;
    if (elBadgeDeepseek) {
      if (data.deepseek_disponible) {
        elBadgeDeepseek.className = "badge badge-ok";
        elBadgeDeepseek.textContent = `DeepSeek + BDI`;
      } else {
        elBadgeDeepseek.className = "badge";
        elBadgeDeepseek.textContent = "Simbólico offline";
        if (elChkDeepseek) {
          elChkDeepseek.checked = false;
          elChkDeepseek.disabled = true;
        }
      }
    }
    renderChat(data);
    renderRoute(data);
    renderTech(data);
  }

  async function sendChatMessage(mensaje) {
    showError("");
    setBusy(true);
    try {
      const data = await apiPost("/api/chat", {
        mensaje,
        usar_deepseek: elChkDeepseek ? elChkDeepseek.checked : true,
      });
      renderAll(data);
      return data;
    } catch (err) {
      showError(err.message);
      return null;
    } finally {
      setBusy(false);
      if (elChatInput) elChatInput.focus();
    }
  }

  async function sendStep(exito) {
    showError("");
    setBusy(true);
    try {
      const data = await apiPost("/api/paso", { exito });
      renderAll(data);
      return data;
    } catch (err) {
      showError(err.message);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function startCase(caso) {
    showError("");
    setBusy(true);
    try {
      const data = await apiPost("/api/iniciar", { caso });
      renderAll(data);
      return data;
    } catch (err) {
      showError(err.message);
      return null;
    } finally {
      setBusy(false);
    }
  }

  if (elChatForm) {
    elChatForm.addEventListener("submit", (ev) => {
      ev.preventDefault();
      stopAutoPlay();
      const txt = elChatInput.value.trim();
      if (!txt || busy) return;
      elChatInput.value = "";
      sendChatMessage(txt);
    });
  }

  if (elQuickBar) {
    elQuickBar.addEventListener("click", (ev) => {
      const btn = ev.target.closest("button[data-msg]");
      if (!btn || busy) return;
      stopAutoPlay();
      sendChatMessage(btn.getAttribute("data-msg"));
    });
  }

  if (elBtnStepOk) {
    elBtnStepOk.addEventListener("click", () => {
      stopAutoPlay();
      if (!busy) sendStep(true);
    });
  }

  if (elBtnStepFail) {
    elBtnStepFail.addEventListener("click", () => {
      stopAutoPlay();
      if (!busy) sendStep(false);
    });
  }

  if (elBtnReset) {
    elBtnReset.addEventListener("click", () => {
      stopAutoPlay();
      if (!busy) startCase("caso1");
    });
  }

  if (elBtnAutoplay) {
    elBtnAutoplay.addEventListener("click", () => {
      if (busy) return;
      stopAutoPlay();
      const tick = async () => {
        const d = await sendStep(true);
        if (d && d.estado_ejecucion === "en_curso") {
          autoPlayTimer = setTimeout(tick, 550);
        }
      };
      tick();
    });
  }

  if (elBtnDemoReplan) {
    elBtnDemoReplan.addEventListener("click", async () => {
      if (busy) return;
      stopAutoPlay();
      let d = await startCase("caso2");
      for (let i = 0; i < 4 && d && d.estado_ejecucion === "en_curso"; i += 1) {
        d = await sendStep(true);
      }
      if (d && d.accion_actual && d.accion_actual.nombre === "rendir_examen_autoescuela") {
        await sendStep(false);
      }
    });
  }

  if (elDiagramTabs && elDiagramImg) {
    elDiagramTabs.addEventListener("click", (ev) => {
      const btn = ev.target.closest("button[data-diagram]");
      if (!btn) return;
      elDiagramTabs.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      elDiagramImg.setAttribute("src", `/diagrams/${btn.getAttribute("data-diagram")}`);
    });
  }

  async function init() {
    setBusy(true);
    try {
      const data = await apiGet("/api/estado");
      renderAll(data);
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  }

  init();
})();
