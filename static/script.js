const $ = (id) => document.getElementById(id);

const SOURCE_STYLE = {
    "Jira": { label: "Jira", cls: "src-jira" },
    "Google Calendar": { label: "Agenda", cls: "src-gcal" }
};

const STATE_LABEL = {
    overdue: "Atrasada",
    today: "Hoje",
    now: "Agora",
    upcoming: "Em breve",
    past: "Encerrado",
    soon: "Em breve"
};

const detectedTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

let settings = { notify_time: "08:00", timezone: "UTC", timezone_mode: "auto", notify_enabled: "1" };
let lastAgenda = null;
let filterText = "";


/* ------------------------------------------------------------ helpers */

function setStatus(element, text, kind = "") {
    element.textContent = text;
    element.className = `status ${kind}`;
}

function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
}

/** Data/hora "de parede" no fuso configurado. */
function nowParts(tz = settings.timezone) {
    const parts = Object.fromEntries(
        new Intl.DateTimeFormat("en-CA", {
            timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit",
            hour: "2-digit", minute: "2-digit", hourCycle: "h23"
        }).formatToParts(new Date()).map((p) => [p.type, p.value])
    );
    return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
}

function fmtTime(iso) {
    return new Date(iso).toLocaleTimeString("pt-BR", {
        hour: "2-digit", minute: "2-digit", timeZone: settings.timezone
    });
}

function fmtDate(iso) {
    return new Date(iso).toLocaleDateString("pt-BR", {
        day: "2-digit", month: "short", timeZone: settings.timezone
    });
}

function daysLate(iso) {
    const due = new Date(iso).toLocaleDateString("en-CA", { timeZone: settings.timezone });
    const diff = (Date.parse(nowParts().date) - Date.parse(due)) / 86400000;
    return Math.round(diff);
}

function tick() {
    const tz = settings.timezone;
    $("clock").textContent = nowParts(tz).time;
    $("day-num").textContent = new Date().toLocaleDateString("pt-BR", { day: "2-digit", timeZone: tz });
    const d = new Date();
    const weekday = d.toLocaleDateString("pt-BR", { weekday: "long", timeZone: tz });
    const month = d.toLocaleDateString("pt-BR", { month: "long", timeZone: tz });
    $("today-label").textContent = `${weekday}, ${month}`;
    $("today-heading").textContent = `Hoje, ${weekday}`;
}


/* ------------------------------------------------------------ agenda */

function whenLabel(item) {
    if (item.state === "overdue") {
        if (!item.due_at) return "Sem data";
        const late = daysLate(item.due_at);
        if (item.all_day) return late === 1 ? "Ontem" : `Há ${late} dias`;
        return late === 0 ? `Hoje ${fmtTime(item.due_at)}` : `${fmtDate(item.due_at)} ${fmtTime(item.due_at)}`;
    }
    if (item.state === "soon" && item.due_at) {
        const ahead = -daysLate(item.due_at);
        return ahead === 1 ? "Amanhã" : `${fmtDate(item.due_at)} (${ahead}d)`;
    }
    if (item.all_day || !item.due_at) return "Dia todo";
    if (item.kind === "event" && item.ends_at) return `${fmtTime(item.due_at)}–${fmtTime(item.ends_at)}`;
    return fmtTime(item.due_at);
}

function renderItem(item) {
    const li = el("li", `item state-${item.state}`);

    const when = el("div", "item-when", whenLabel(item));

    const body = el("div", "item-body");
    const title = item.url ? el("a", "item-title", item.title) : el("span", "item-title", item.title);
    if (item.url) {
        title.href = item.url;
        title.target = "_blank";
        title.rel = "noopener noreferrer";
    }

    const meta = el("div", "item-meta");
    const style = SOURCE_STYLE[item.source_type] || { label: item.source_type, cls: "" };
    meta.append(el("span", `src ${style.cls}`, style.label));
    if (item.key) meta.append(el("span", "key", item.key));
    if (item.priority && /high|alta|urgent/i.test(item.priority)) meta.append(el("span", "prio", `▲ ${item.priority}`));
    if (item.meta) meta.append(el("span", null, item.meta));

    body.append(title, meta);

    const badge = el("span", `badge badge-${item.state}`, item.status && item.state !== "overdue"
        ? item.status : STATE_LABEL[item.state]);

    li.append(when, body, badge);
    return li;
}

function matches(item) {
    if (!filterText) return true;
    const hay = [item.title, item.key, item.meta, item.status, item.source_type].join(" ").toLowerCase();
    return filterText.split(/\s+/).every((word) => hay.includes(word));
}

function renderList(list, items, emptyText) {
    list.replaceChildren();
    items = items.filter(matches);
    if (items.length === 0 && filterText) emptyText = "Nada bate com o filtro.";
    if (items.length === 0) {
        list.append(el("li", "empty", emptyText));
        return;
    }
    items.forEach((item) => list.append(renderItem(item)));
}

function renderAgenda() {
    const result = lastAgenda;
    if (!result) return;
    const soon = result.soon || [];

    $("overdue-section").hidden = result.overdue.length === 0;
    $("overdue-count").textContent = result.overdue.length;
    renderList($("overdue-list"), result.overdue, "");

    $("today-count").textContent = result.today.length;
    renderList($("today-list"), result.today, "Nada para hoje. Aproveita.");

    $("soon-section").hidden = soon.length === 0;
    $("soon-count").textContent = soon.length;
    renderList($("soon-list"), soon, "");

    $("stat-overdue").textContent = result.overdue.length;
    $("stat-tasks").textContent = result.today.filter((i) => i.kind === "task").length;
    $("stat-events").textContent = result.today.filter((i) => i.kind === "event").length;
    document.querySelector(".lede").classList.toggle("hot", result.overdue.length > 0);

    document.title = result.overdue.length > 0 ? `(${result.overdue.length}) Pendências` : "Pendências";
}

function summaryMarkdown() {
    const a = lastAgenda;
    if (!a) return "";
    const line = (i) => `- ${whenLabel(i)} — ${i.key ? `[${i.key}] ` : ""}${i.title}${i.url ? ` (${i.url})` : ""}`;
    const block = (title, items) => items.length ? [`**${title}**`, ...items.map(line), ""] : [];
    return [
        `Pendências — ${new Date().toLocaleDateString("pt-BR", { timeZone: settings.timezone })}`,
        "",
        ...block("Atrasadas", a.overdue),
        ...block("Hoje", a.today),
        ...block("Próximos dias", a.soon || [])
    ].join("\n").trim();
}

async function copySummary() {
    try {
        await navigator.clipboard.writeText(summaryMarkdown());
        showToast("Resumo copiado. Cole no chat da daily.");
    } catch {
        showToast("Não deu para copiar (permissão do navegador).");
    }
}

async function loadTasks(force = false) {
    const button = $("refresh-button");
    button.disabled = true;
    button.classList.add("spinning");
    setStatus($("status"), "Consultando fontes...");

    try {
        const response = await fetch(`/tasks?tz=${encodeURIComponent(settings.timezone)}${force ? "&force=1" : ""}`);
        const result = await response.json();
        if (!response.ok) throw new Error("Não foi possível carregar as pendências.");

        lastAgenda = result;
        renderAgenda();

        if (result.errors.length > 0) {
            setStatus($("status"), result.errors.map((e) => `${e.source_type} #${e.source_id}: ${e.message}`).join(" · "), "error");
        } else {
            setStatus($("status"), `Atualizado às ${nowParts().time}`);
        }
    } catch (error) {
        setStatus($("status"), error.message, "error");
        console.error(error);
    } finally {
        button.disabled = false;
        button.classList.remove("spinning");
    }
}


/* ------------------------------------------------------------ notificação */
/* Quem dispara o aviso diário é o servidor (services/notifier.py), com
   notificação nativa do Windows — funciona com o navegador fechado. */


function showToast(text) {
    const toast = $("toast");
    toast.textContent = text;
    toast.hidden = false;
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => { toast.hidden = true; }, 8000);
}



/* ------------------------------------------------------------ settings */

function applySettingsToForm() {
    $("notify-enabled").checked = settings.notify_enabled === "1";
    $("notify-time").value = settings.notify_time;
    $("tz-mode").value = settings.timezone_mode;
    $("tz-input").value = settings.timezone;
    $("tz-manual-wrap").hidden = settings.timezone_mode !== "manual";
    $("reminder-minutes").value = settings.event_reminder_minutes ?? "10";
    $("lookahead-days").value = settings.lookahead_days ?? "3";
    $("notify-summary").textContent = settings.notify_enabled === "1"
        ? `· ${settings.notify_time}` : "· desligada";
}

async function saveSettings(values) {
    const response = await fetch("/settings/", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(values)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Falha ao salvar.");
    settings = result;
    applySettingsToForm();
}

async function loadSettings() {
    try {
        const response = await fetch("/settings/");
        settings = await response.json();
        // Modo automático: usa o fuso do aparelho. Sem detecção, fica UTC.
        if (settings.timezone_mode === "auto" && settings.timezone !== detectedTz) {
            await saveSettings({ timezone: detectedTz });
        }
    } catch (error) {
        console.error(error);
    }
    applySettingsToForm();
}

$("tz-mode").addEventListener("change", () => {
    $("tz-manual-wrap").hidden = $("tz-mode").value !== "manual";
});

$("settings-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const mode = $("tz-mode").value;
    try {
        await saveSettings({
            notify_enabled: $("notify-enabled").checked,
            notify_time: $("notify-time").value || "08:00",
            timezone_mode: mode,
            event_reminder_minutes: String(parseInt($("reminder-minutes").value || "0", 10)),
            lookahead_days: String(parseInt($("lookahead-days").value || "0", 10)),
            timezone: mode === "auto" ? detectedTz : ($("tz-input").value.trim() || "UTC")
        });
        setStatus($("settings-status"), "Salvo.", "success");
        tick();
        loadTasks(true);
    } catch (error) {
        setStatus($("settings-status"), error.message, "error");
    }
});

$("notify-test").addEventListener("click", async () => {
    const button = $("notify-test");
    button.disabled = true;
    try {
        const response = await fetch("/settings/test-notification", { method: "POST" });
        const result = await response.json();
        setStatus($("settings-status"), result.message, response.ok ? "success" : "error");
    } catch (error) {
        setStatus($("settings-status"), "Servidor não respondeu.", "error");
    } finally {
        button.disabled = false;
    }
});

if (typeof Intl.supportedValuesOf === "function") {
    const options = $("tz-options");
    Intl.supportedValuesOf("timeZone").forEach((tz) => {
        const opt = document.createElement("option");
        opt.value = tz;
        options.append(opt);
    });
}


/* ------------------------------------------------------------ fontes */

const FORM_COPY = {
    "Jira": { email: "E-mail", emailPh: "voce@empresa.com", token: "Token de API", tokenPh: "" },
    "Google Calendar": { email: "Nome da agenda", emailPh: "Trabalho", token: "Endereço secreto iCal", tokenPh: "https://calendar.google.com/calendar/ical/.../basic.ics" }
};

function setFormType(type) {
    $("source-type").value = type;
    document.querySelectorAll(".tab").forEach((tab) => {
        const active = tab.dataset.type === type;
        tab.classList.toggle("active", active);
        tab.setAttribute("aria-selected", active);
    });
    document.querySelectorAll("#source-form [data-for]").forEach((node) => {
        node.hidden = !node.dataset.for.split(",").includes(type);
    });
    const copy = FORM_COPY[type];
    $("email-label").textContent = copy.email;
    $("email").placeholder = copy.emailPh;
    $("token-label").textContent = copy.token;
    $("token").placeholder = copy.tokenPh;
    $("site-url").required = type === "Jira";
    $("email").required = type === "Jira";

    // Endereço e e-mail/nome ficam guardados por tipo (o token nunca).
    const draft = formDrafts[type] || {};
    $("site-url").value = draft.site_url || "";
    $("email").value = draft.email || "";
}

const DRAFT_KEY = "source-form-drafts";
const formDrafts = (() => {
    try { return JSON.parse(localStorage.getItem(DRAFT_KEY)) || {}; } catch { return {}; }
})();

function saveDraft() {
    formDrafts[$("source-type").value] = {
        site_url: $("site-url").value.trim(),
        email: $("email").value.trim()
    };
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(formDrafts)); } catch { /* sem storage: tudo bem */ }
}

["site-url", "email"].forEach((id) => $(id).addEventListener("input", saveDraft));

document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => setFormType(tab.dataset.type));
});

async function testSource(id, button, note) {
    button.disabled = true;
    note.textContent = "Testando...";
    note.className = "source-note";
    try {
        const response = await fetch(`/sources/${id}/test`, { method: "POST" });
        const result = await response.json();
        button.textContent = result.success ? "OK ✓" : "Falhou";
        button.classList.toggle("ok", result.success);
        button.classList.toggle("bad", !result.success);
        note.textContent = result.message;
        note.className = `source-note ${result.success ? "ok" : "bad"}`;
    } catch (error) {
        note.textContent = "Erro ao testar.";
        note.className = "source-note bad";
    } finally {
        button.disabled = false;
    }
}

async function removeSource(id) {
    if (!confirm("Remover esta fonte?")) return;
    await fetch(`/sources/${id}`, { method: "DELETE" });
    await loadSources();
    loadTasks();
}

async function toggleSource(id, active) {
    await fetch(`/sources/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ active })
    });
    await loadSources();
    loadTasks(true);
}

async function loadSources() {
    const list = $("source-list");
    try {
        const response = await fetch("/sources/");
        const sources = await response.json();
        if (!response.ok) throw new Error();

        list.replaceChildren();
        $("source-count").textContent = `(${sources.length})`;

        if (sources.length === 0) {
            list.append(el("li", "empty", "Nenhuma fonte cadastrada."));
            $("sources-panel").open = true;
            return;
        }

        sources.forEach((source) => {
            const style = SOURCE_STYLE[source.source_type] || { label: source.source_type, cls: "" };
            const row = el("li", "source-row");
            const info = el("div", "source-info");
            info.append(el("span", `src ${style.cls}`, style.label));
            const detail = source.source_type === "Jira"
                ? `${source.site_url} · ${source.email}` : source.email;
            info.append(el("span", "source-detail", detail + (source.active ? "" : " (inativa)")));

            const test = el("button", "btn btn-sm", "Testar");
            test.type = "button";
            const note = el("p", "source-note");
            test.addEventListener("click", () => testSource(source.id, test, note));

            const toggle = el("button", "btn btn-sm", source.active ? "Pausar" : "Ativar");
            toggle.type = "button";
            toggle.title = "Liga/desliga a fonte sem apagar as credenciais";
            toggle.addEventListener("click", () => toggleSource(source.id, !source.active));

            const del = el("button", "btn btn-sm btn-ghost", "Remover");
            del.type = "button";
            del.addEventListener("click", () => removeSource(source.id));

            const actions = el("div", "source-actions");
            actions.append(test, toggle, del);
            row.append(info, actions, note);
            list.append(row);
        });
    } catch (error) {
        list.textContent = "Erro ao carregar as fontes.";
        console.error(error);
    }
}

$("source-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    setStatus($("form-status"), "");
    $("save-source-button").disabled = true;

    const sourceData = {
        source_type: $("source-type").value,
        site_url: $("site-url").value.trim(),
        email: $("email").value.trim(),
        token: $("token").value
    };

    try {
        const response = await fetch("/sources/", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(sourceData)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Falha ao cadastrar a fonte.");

        setStatus($("form-status"), "Fonte adicionada.", "success");
        // Mantém endereço e e-mail; só o token é limpo.
        saveDraft();
        $("token").value = "";
        await loadSources();
        await loadTasks();
    } catch (error) {
        setStatus($("form-status"), error.message, "error");
    } finally {
        $("save-source-button").disabled = false;
    }
});

$("refresh-button").addEventListener("click", () => loadTasks(true));
$("copy-button").addEventListener("click", copySummary);

$("search").addEventListener("input", (event) => {
    filterText = event.target.value.trim().toLowerCase();
    renderAgenda();
});

document.addEventListener("keydown", (event) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
    if (event.key === "Escape" && document.activeElement === $("search")) {
        $("search").value = ""; filterText = ""; renderAgenda(); $("search").blur();
        return;
    }
    if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === "/") { event.preventDefault(); $("search").focus(); }
    else if (event.key.toLowerCase() === "r") loadTasks(true);
    else if (event.key.toLowerCase() === "c") copySummary();
});

// Voltou para a aba depois de um tempo? Atualiza.
document.addEventListener("visibilitychange", () => {
    if (!document.hidden && lastAgenda && Date.now() - Date.parse(lastAgenda.now) > 60000) loadTasks();
});


/* ------------------------------------------------------------ boot */

(async function boot() {
    setFormType("Jira");
    await loadSettings();
    tick();
    setInterval(tick, 20000);
    setInterval(() => loadTasks(), 5 * 60000); // estado "atrasada" muda com o relógio
    loadSources();
    loadTasks();
})();
