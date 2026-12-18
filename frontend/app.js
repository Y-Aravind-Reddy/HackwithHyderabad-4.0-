// Deal Intel frontend. Plain JS, no build step. All server text is inserted with textContent.

const SUGGESTIONS = {
  "northwind-freight": [
    "What should I prepare before my call with Marcus Lee tomorrow?",
    "RouteGrid just came back. How should I respond?",
    "What did we commit to on pricing and billing?",
  ],
  "helix-diagnostics": [
    "Procurement wants another discount. What is our position?",
    "What are the open legal redlines and where do they stand?",
    "Can we still hit the Q1 cohort go-live?",
  ],
  "brightline-outdoor": [
    "Elena asked whether we can slip go-live. What do I tell her?",
    "Sam wants a pilot first. How do I structure it?",
    "What is the maximum discount I can offer without escalation?",
  ],
};

const state = {
  accounts: [],
  accountId: null,
  mode: "with", // with | without | compare
  busy: false,
};

const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch (err) {
    throw new Error("Cannot reach the server. Is it running?");
  }
  let data = null;
  try { data = await response.json(); } catch (_) { /* non-JSON error page */ }
  if (!response.ok) {
    const detail = data && data.detail;
    const message = typeof detail === "string" ? detail
      : Array.isArray(detail) ? detail.map((d) => d.msg).join("; ")
      : `Request failed with status ${response.status}`;
    throw new Error(message);
  }
  return data;
}

function showBanner(message, kind = "error") {
  const el = $("banner");
  el.textContent = message;
  el.className = kind === "warn" ? "banner warn" : "banner";
  el.hidden = false;
}

function clearBanner() {
  $("banner").hidden = true;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function money(n) {
  return "$" + n.toLocaleString("en-US");
}

function renderAccounts() {
  const list = $("account-list");
  list.innerHTML = "";
  for (const account of state.accounts) {
    const button = el("button", "account" + (account.id === state.accountId ? " active" : ""));
    button.type = "button";
    button.appendChild(el("strong", null, account.name));
    button.appendChild(el("span", null, `${account.stage} · ${money(account.deal_value_usd)}`));
    button.addEventListener("click", () => selectAccount(account.id));
    list.appendChild(button);
  }
  renderProfile();
}

function renderProfile() {
  const account = state.accounts.find((a) => a.id === state.accountId);
  const box = $("account-profile");
  box.innerHTML = "";
  if (!account) return;
  const dl = el("dl");
  const rows = [
    ["Industry", account.industry],
    ["Deal", `${money(account.deal_value_usd)} · ${account.term}`],
    ["Target close", account.close_date],
    ["Competitor", account.competitor],
    ["Stakeholders", account.stakeholders.join("; ")],
  ];
  for (const [label, value] of rows) {
    dl.appendChild(el("dt", null, label));
    dl.appendChild(el("dd", null, value));
  }
  box.appendChild(dl);
}

function renderSuggestions() {
  const box = $("suggestions");
  box.innerHTML = "";
  for (const text of SUGGESTIONS[state.accountId] || []) {
    const chip = el("button", "chip", text);
    chip.type = "button";
    chip.addEventListener("click", () => {
      $("input").value = text;
      $("input").focus();
    });
    box.appendChild(chip);
  }
}

function resetThread() {
  const thread = $("thread");
  thread.innerHTML = "";
  thread.appendChild(el("div", "empty", "Ask a question about this account. Try the same question in With memory and Without memory to see the difference."));
}

function addUserMessage(text) {
  const thread = $("thread");
  thread.querySelector(".empty")?.remove();
  thread.appendChild(el("div", "msg-user", text));
  thread.scrollTop = thread.scrollHeight;
}

function answerBubble(answer, showWarnings = true) {
  const bubble = el("div", "msg-bot");
  bubble.appendChild(el("div", null, answer.answer));
  const meta = el("div", "bot-meta");
  meta.appendChild(el("span", answer.mode === "with_memory" ? "tag tag-memory" : "tag tag-none",
    answer.mode === "with_memory" ? `with memory · ${answer.recalled.length} recalled` : "without memory"));
  meta.appendChild(el("span", "tag tag-topic", answer.topic));
  if (answer.cited.length) meta.appendChild(el("span", "cited", `cites M${answer.cited.join(", M")}`));
  meta.appendChild(el("span", null, `${answer.model} · ${answer.latency_ms} ms`));
  bubble.appendChild(meta);
  if (showWarnings) {
    for (const w of answer.warnings) bubble.appendChild(el("div", "bot-meta", "⚠ " + w));
  }
  return bubble;
}

function addAnswer(answer) {
  $("thread").appendChild(answerBubble(answer));
  $("thread").scrollTop = $("thread").scrollHeight;
}

function addCompare(result) {
  const wrap = el("div", "compare");
  for (const [key, title, cls] of [
    ["with_memory", "With memory (Hindsight recall)", "with"],
    ["without_memory", "Without memory (CRM profile only)", "without"],
  ]) {
    const col = el("div");
    col.appendChild(el("div", "col-title " + cls, title));
    col.appendChild(answerBubble(result[key]));
    wrap.appendChild(col);
  }
  $("thread").appendChild(wrap);
  $("thread").scrollTop = $("thread").scrollHeight;
}

function renderRecalled(recalled, cited) {
  const box = $("recalled");
  box.innerHTML = "";
  if (!recalled || recalled.length === 0) {
    box.appendChild(el("p", "empty", "Nothing was recalled for the last answer."));
    return;
  }
  for (const m of recalled) {
    const card = el("div", "mem-card");
    const label = `M${m.number}${cited.includes(m.number) ? " · used in answer" : ""}`;
    card.appendChild(el("div", "meta", `${label} · ${m.metadata.date || m.occurred_at || "undated"} · topic ${m.metadata.topic || "n/a"}`));
    card.appendChild(el("div", "text", m.text));
    box.appendChild(card);
  }
}

async function refreshRetained() {
  if (!state.accountId) return;
  const box = $("retained");
  try {
    const data = await api(`/api/accounts/${state.accountId}/memory?limit=50`);
    $("retained-count").textContent = `${data.count} memories stored in the Hindsight bank for this account.`;
    box.innerHTML = "";
    if (data.memories.length === 0) {
      box.appendChild(el("p", "empty", "No memories yet. Load the seed history or ask a question with memory on."));
      return;
    }
    for (const m of data.memories) {
      const card = el("div", "mem-card retained");
      const topic = m.metadata.topic || "n/a";
      const source = m.metadata.source || "";
      card.appendChild(el("div", "meta", `${m.metadata.date || m.occurred_at || "undated"} · topic ${topic}${source ? " · " + source : ""}`));
      card.appendChild(el("div", "text", m.text));
      box.appendChild(card);
    }
  } catch (err) {
    box.innerHTML = "";
    box.appendChild(el("p", "empty", "Could not load memory: " + err.message));
  }
}

async function selectAccount(id) {
  state.accountId = id;
  renderAccounts();
  renderSuggestions();
  resetThread();
  renderRecalled([], []);
  clearBanner();
  await refreshRetained();
}

function setBusy(busy) {
  state.busy = busy;
  $("send").disabled = busy;
  $("send").textContent = busy ? "Thinking..." : "Send";
}

async function sendMessage(text) {
  if (state.busy || !text.trim()) return;
  clearBanner();
  addUserMessage(text);
  setBusy(true);
  try {
    if (state.mode === "compare") {
      const result = await api("/api/compare", {
        method: "POST",
        body: JSON.stringify({ account_id: state.accountId, message: text }),
      });
      addCompare(result);
      renderRecalled(result.with_memory.recalled, result.with_memory.cited);
      collectWarnings([result.with_memory, result.without_memory]);
    } else {
      const answer = await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          account_id: state.accountId,
          message: text,
          use_memory: state.mode === "with",
        }),
      });
      addAnswer(answer);
      renderRecalled(answer.recalled, answer.cited);
      collectWarnings([answer]);
    }
    await refreshRetained();
  } catch (err) {
    showBanner(err.message);
  } finally {
    setBusy(false);
  }
}

function collectWarnings(answers) {
  const messages = answers.flatMap((a) => a.warnings);
  if (messages.length) showBanner(messages.join(" "), "warn");
}

function setMode(mode) {
  state.mode = mode;
  for (const btn of document.querySelectorAll(".seg")) {
    const active = btn.dataset.mode === mode;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-checked", String(active));
  }
}

async function loadHealth() {
  const pill = $("health");
  try {
    const h = await api("/health");
    pill.textContent = h.groq_key_configured ? "server ready" : "GROQ_API_KEY missing";
    pill.className = "pill " + (h.groq_key_configured ? "pill-ok" : "pill-bad");
  } catch (err) {
    pill.textContent = "server unreachable";
    pill.className = "pill pill-bad";
  }
}

async function resetMemory() {
  const account = state.accounts.find((a) => a.id === state.accountId);
  if (!account) return;
  const ok = window.confirm(`Delete all Hindsight memory for ${account.name}? The CRM profile stays. Seed history can be reloaded with the seed script.`);
  if (!ok) return;
  try {
    await api(`/api/accounts/${state.accountId}/reset`, {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    });
    resetThread();
    renderRecalled([], []);
    await refreshRetained();
  } catch (err) {
    showBanner(err.message);
  }
}

async function init() {
  document.querySelectorAll(".seg").forEach((btn) =>
    btn.addEventListener("click", () => setMode(btn.dataset.mode)));

  $("composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("input").value.trim();
    if (!text) return;
    $("input").value = "";
    sendMessage(text);
  });
  $("input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("composer").requestSubmit();
    }
  });
  $("reset-btn").addEventListener("click", resetMemory);
  $("refresh-btn").addEventListener("click", refreshRetained);

  loadHealth();
  try {
    state.accounts = await api("/api/accounts");
    if (state.accounts.length) await selectAccount(state.accounts[0].id);
  } catch (err) {
    showBanner("Could not load accounts: " + err.message);
  }
}

init();
