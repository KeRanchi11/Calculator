(() => {
  "use strict";

  const THEME_STORAGE_KEY = "calculator-theme";

  const exprInput = document.getElementById("expression-input");
  const resultOutput = document.getElementById("result-value");
  const errorBanner = document.getElementById("error-banner");
  const ansChip = document.getElementById("ans-chip");
  const copyBtn = document.getElementById("copy-btn");
  const precisionRange = document.getElementById("precision-range");
  const precisionNumber = document.getElementById("precision-number");
  const precisionPill = document.getElementById("precision-pill");
  const precisionValueLabel = document.getElementById("precision-value-label");
  const historyList = document.getElementById("history-list");
  const historyEmpty = document.getElementById("history-empty");
  const historyCount = document.getElementById("history-count");
  const clearHistoryBtn = document.getElementById("clear-history-btn");
  const themeToggleBtn = document.getElementById("theme-toggle");
  const themeIcon = document.getElementById("theme-icon");
  const themeLabel = document.getElementById("theme-label");

  let lastResultText = null;
  let copyTimer = null;

  function applyTheme(theme) {
    const resolved = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", resolved);
    if (resolved === "light") {
      themeIcon.textContent = "🌙";
      themeLabel.textContent = "تم تیره";
    } else {
      themeIcon.textContent = "☀️";
      themeLabel.textContent = "تم روشن";
    }
    try {
      localStorage.setItem(THEME_STORAGE_KEY, resolved);
    } catch (_) {
      // Ignore storage errors in restricted environments.
    }
  }

  function initTheme() {
    let saved = null;
    try {
      saved = localStorage.getItem(THEME_STORAGE_KEY);
    } catch (_) {
      saved = null;
    }
    if (saved === "light" || saved === "dark") {
      applyTheme(saved);
      return;
    }
    const prefersLight =
      window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches;
    applyTheme(prefersLight ? "light" : "dark");
  }

  function setPrecisionUI(precision) {
    const clamped = Math.min(100, Math.max(1, Number(precision) || 28));
    precisionRange.value = String(clamped);
    precisionNumber.value = String(clamped);
    precisionPill.textContent = `دقت: ${clamped} رقم`;
    precisionValueLabel.textContent = `${clamped} رقم`;
  }

  function getPrecisionValue() {
    const val = parseInt(precisionNumber.value, 10);
    if (Number.isNaN(val)) {
      return 28;
    }
    return Math.min(100, Math.max(1, val));
  }

  function showError(message) {
    if (!message) {
      errorBanner.hidden = true;
      errorBanner.textContent = "";
      return;
    }
    errorBanner.hidden = false;
    errorBanner.textContent = message;
  }

  function insertAtCursor(text) {
    const start = exprInput.selectionStart ?? exprInput.value.length;
    const end = exprInput.selectionEnd ?? exprInput.value.length;
    const before = exprInput.value.slice(0, start);
    const after = exprInput.value.slice(end);
    exprInput.value = before + text + after;
    const nextPos = start + text.length;
    exprInput.focus();
    exprInput.setSelectionRange(nextPos, nextPos);
  }

  function backspaceAtCursor() {
    const start = exprInput.selectionStart ?? exprInput.value.length;
    const end = exprInput.selectionEnd ?? exprInput.value.length;
    if (start !== end) {
      const before = exprInput.value.slice(0, start);
      const after = exprInput.value.slice(end);
      exprInput.value = before + after;
      exprInput.setSelectionRange(start, start);
    } else if (start > 0) {
      const before = exprInput.value.slice(0, start - 1);
      const after = exprInput.value.slice(start);
      exprInput.value = before + after;
      exprInput.setSelectionRange(start - 1, start - 1);
    }
    exprInput.focus();
  }

  function clearExpression() {
    exprInput.value = "";
    showError("");
    exprInput.focus();
  }

  function updateStateFromPayload(payload) {
    if (typeof payload.precision === "number") {
      setPrecisionUI(payload.precision);
    }

    lastResultText = payload.last_result ?? null;
    if (lastResultText !== null) {
      ansChip.textContent = `ans = ${lastResultText}`;
      ansChip.disabled = false;
      copyBtn.disabled = false;
      if (typeof payload.result === "string") {
        resultOutput.textContent = payload.result;
      } else {
        resultOutput.textContent = lastResultText;
      }
    } else {
      ansChip.textContent = "ans = —";
      ansChip.disabled = true;
      copyBtn.disabled = true;
      resultOutput.textContent = "0";
    }

    renderHistory(Array.isArray(payload.history) ? payload.history : []);
  }

  function renderHistory(items) {
    historyList.textContent = "";
    historyCount.textContent = String(items.length);
    const hasItems = items.length > 0;
    historyEmpty.hidden = hasItems;
    clearHistoryBtn.disabled = !hasItems;

    // Show newest calculations first.
    for (let idx = items.length - 1; idx >= 0; idx -= 1) {
      const entry = items[idx];
      const li = document.createElement("li");
      li.className = "history-item";
      li.dir = "ltr";

      const exprBtn = document.createElement("button");
      exprBtn.type = "button";
      exprBtn.className = "history-expr-btn";
      exprBtn.textContent = entry.expression;
      exprBtn.title = "بارگذاری مجدد عبارت";
      exprBtn.addEventListener("click", () => {
        exprInput.value = entry.expression;
        showError("");
        exprInput.focus();
      });

      const resBtn = document.createElement("button");
      resBtn.type = "button";
      resBtn.className = "history-res-btn";
      resBtn.textContent = `= ${entry.result}`;
      resBtn.title = "درج این نتیجه در عبارت";
      resBtn.addEventListener("click", () => {
        insertAtCursor(entry.result);
      });

      li.append(exprBtn, resBtn);
      historyList.appendChild(li);
    }
  }

  async function requestJson(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();
    return { ok: response.ok, data };
  }

  async function evaluateCurrent() {
    const expression = exprInput.value.trim();
    if (!expression) {
      showError("لطفاً یک عبارت ریاضی وارد کنید.");
      exprInput.focus();
      return;
    }

    showError("");
    const precision = getPrecisionValue();

    try {
      const { ok, data } = await requestJson("/api/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expression, precision }),
      });
      updateStateFromPayload(data);
      if (!ok) {
        showError(data.error || "خطا در محاسبه عبارت.");
      }
    } catch (_) {
      showError("ارتباط با سرور محلی ماشین‌حساب برقرار نشد.");
    }
  }

  async function clearHistory() {
    try {
      const { ok, data } = await requestJson("/api/clear", { method: "POST" });
      if (ok) {
        updateStateFromPayload(data);
        showError("");
      }
    } catch (_) {
      showError("پاک‌کردن تاریخچه انجام نشد.");
    }
  }

  async function resetCalculator() {
    try {
      const { ok, data } = await requestJson("/api/reset", { method: "POST" });
      if (ok) {
        exprInput.value = "";
        updateStateFromPayload(data);
        showError("");
        exprInput.focus();
      }
    } catch (_) {
      showError("ریست کامل ماشین‌حساب انجام نشد.");
    }
  }

  async function loadInitialState() {
    try {
      const { ok, data } = await requestJson("/api/history", { method: "GET" });
      if (ok) {
        updateStateFromPayload(data);
      }
    } catch (_) {
      showError("دریافت وضعیت اولیه از سرور انجام نشد.");
    }
  }

  async function copyResult() {
    const text = lastResultText ?? resultOutput.textContent;
    if (!text) {
      return;
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const helper = document.createElement("textarea");
        helper.value = text;
        helper.setAttribute("readonly", "");
        helper.style.position = "fixed";
        helper.style.opacity = "0";
        document.body.appendChild(helper);
        helper.select();
        document.execCommand("copy");
        document.body.removeChild(helper);
      }
      copyBtn.classList.add("copied");
      copyBtn.textContent = "کپی شد ✓";
      if (copyTimer) {
        clearTimeout(copyTimer);
      }
      copyTimer = setTimeout(() => {
        copyBtn.classList.remove("copied");
        copyBtn.textContent = "کپی نتیجه";
      }, 1600);
    } catch (_) {
      showError("امکان کپی خودکار در این مرورگر وجود ندارد.");
    }
  }

  themeToggleBtn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme");
    applyTheme(current === "light" ? "dark" : "light");
  });

  ansChip.addEventListener("click", () => {
    insertAtCursor("ans");
  });

  copyBtn.addEventListener("click", copyResult);
  clearHistoryBtn.addEventListener("click", clearHistory);

  precisionRange.addEventListener("input", () => {
    setPrecisionUI(precisionRange.value);
  });

  precisionNumber.addEventListener("change", () => {
    setPrecisionUI(precisionNumber.value);
  });

  document.querySelectorAll("[data-insert]").forEach((btn) => {
    btn.addEventListener("click", () => {
      insertAtCursor(btn.getAttribute("data-insert") || "");
    });
  });

  document.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.getAttribute("data-action");
      if (action === "evaluate") {
        evaluateCurrent();
      } else if (action === "clear") {
        clearExpression();
      } else if (action === "backspace") {
        backspaceAtCursor();
      } else if (action === "reset") {
        resetCalculator();
      }
    });
  });

  exprInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      evaluateCurrent();
    } else if (event.key === "Escape") {
      event.preventDefault();
      clearExpression();
    }
  });

  initTheme();
  loadInitialState();
})();
