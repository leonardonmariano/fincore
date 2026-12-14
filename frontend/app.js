import {
  api,
  iso,
  dateLabel,
  icons,
  escapeHTML as e,
  button,
  plot,
  empty,
} from "./ui.js";
import {
  kpis,
  agenda,
  exploreComposition,
  panel,
  chart,
  composition,
  transactionTable,
  ruleTable,
  reportTable,
  flowTable,
} from "./views.js";
import { openEditor } from "./forms.js";
const $ = (s) => document.querySelector(s);
const pages = {
  dashboard: [
    "Dashboard",
    "layout",
    "Visão geral",
    "Dashboard financeiro",
    "Acompanhe o realizado e as pendências do período.",
  ],
  income: [
    "Receitas",
    "income",
    "Lançamentos",
    "Receitas",
    "Entradas registradas, por data de vencimento.",
  ],
  expense: [
    "Despesas",
    "expense",
    "Lançamentos",
    "Despesas",
    "Saídas registradas, por data de vencimento.",
  ],
  payable: [
    "Contas a pagar",
    "wallet",
    "Contas",
    "Contas a pagar",
    "Despesas pendentes, por vencimento.",
  ],
  receivable: [
    "Contas a receber",
    "calendar",
    "Contas",
    "Contas a receber",
    "Receitas pendentes, por vencimento.",
  ],
  overdue: [
    "Contas vencidas",
    "clock",
    "Contas",
    "Contas vencidas",
    "Pendências com vencimento anterior a hoje.",
  ],
  recurring: [
    "Recorrências",
    "repeat",
    "Planejamento",
    "Transações recorrentes",
    "Regras mensais com vigência no período selecionado.",
  ],
  flow: [
    "Fluxo de caixa",
    "flow",
    "Análise",
    "Fluxo de caixa",
    "Liquidações e pendências acumuladas a partir do início do período.",
  ],
  reports: [
    "Relatórios",
    "report",
    "Análise",
    "Relatórios",
    "Receitas, despesas e projeções por categoria.",
  ],
};
let page,
  rows = [],
  rules = [],
  categories = [],
  cash = null,
  controller,
  revision = 0,
  toastTimer,
  ready = false;
const ledgerState = Object.fromEntries(
  ["income", "expense"].map((p) => [
    p,
    { query: "", status: "", key: "due_date", desc: false },
  ]),
);
let loaded = null;
function fold(text) {
  return text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLocaleLowerCase("pt-BR");
}
function localLedger(items, today, state) {
  const query = fold(state.query.trim());
  const status = (r) =>
    r.status === "pending" && r.due_date < today ? "late" : r.status;
  const filtered = items.filter(
    (r) =>
      fold(r.description).includes(query) &&
      (!state.status ||
        status(r) === state.status ||
        (state.status === "pending" && r.status === "pending")),
  );
  const compareText = new Intl.Collator("pt-BR", {
    sensitivity: "base",
    numeric: true,
  }).compare;
  const statusName = {
    late: "Vencido",
    pending: "Pendente",
    cancelled: "Cancelado",
    settled: "Liquidado",
  };
  const val = (r) =>
    state.key === "status" ? statusName[status(r)] : r[state.key];
  return filtered.sort((a, b) => {
    const x = val(a),
      y = val(b);
    if (x === null && y !== null) return 1;
    if (y === null && x !== null) return -1;
    const diff =
      typeof x === "bigint"
        ? x < y
          ? -1
          : x > y
            ? 1
            : 0
        : compareText(x ?? "", y ?? "");
    return (
      (state.desc ? -diff : diff) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)
    );
  });
}
function updateTools() {
  const state = ledgerState[page];
  $("#ledger-filters").hidden = !state;
  if (!state) return;
  $("#search").value = state.query;
  $("#status").value = state.status;
  $("#order").value = state.key;
  $("#direction").textContent = state.desc ? "↓" : "↑";
  $("#direction").setAttribute(
    "aria-label",
    `Ordem ${state.desc ? "decrescente" : "crescente"}. Inverter ordem`,
  );
}
function redrawLedger() {
  if (!loaded || !ready || !ledgerState[page]) return;
  updateTools();
  render(...loaded);
}
let period = { start: "", end: "" };
function presetRange(value) {
  const now = new Date(),
    y = now.getFullYear(),
    m = now.getMonth();
  if (value === "all") return { start: "0001-01-01", end: "9999-12-31" };
  if (value === "year")
    return { start: iso(new Date(y, 0, 1)), end: iso(new Date(y, 11, 31)) };
  return {
    start: iso(new Date(y, value === "quarter" ? m - 2 : m, 1)),
    end: iso(new Date(y, m + 1, 0)),
  };
}
function toast(message, isError = false) {
  const node = $("#toast");
  node.textContent = message;
  node.className = isError ? "show error" : "show";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (node.className = ""), 4500);
}
function menu(open) {
  document.body.classList.toggle("navopen", open);
  $("#scrim").hidden = !open;
  $("#menu").setAttribute("aria-expanded", String(open));
  $(".shell").inert = open;
  $("#sidebar").inert = matchMedia("(max-width:760px)").matches && !open;
  if (open) $("#sidebar [aria-current]")?.focus();
}
function navigation() {
  $("#nav").innerHTML = [...new Set(Object.values(pages).map((p) => p[2]))]
    .map(
      (group) =>
        `<section class="navgroup"><h2>${group}</h2>${Object.entries(pages)
          .filter(([, v]) => v[2] === group)
          .map(
            ([id, v]) =>
              `<a href="#${id}" ${page === id ? 'aria-current="page"' : ""}><i data-icon="${v[1]}"></i>${v[0]}</a>`,
          )
          .join("")}</section>`,
    )
    .join("");
  $("#crumb").textContent = pages[page][0];
  $("#title").textContent = pages[page][3];
  $("#subtitle").textContent = pages[page][4];
  document.title = `${pages[page][3]} · FinCore`;
  let actions = button("Novo lançamento", "new", "plus", true);
  if (page === "recurring")
    actions =
      button("Gerar parcelas", "generate", "play") +
      button("Nova recorrência", "ruleNew", "plus", true);
  if (page === "reports")
    actions =
      button("Exportar CSV", "csv", "download") +
      button("Exportar PDF", "pdf", "download", true);
  if (page === "dashboard")
    actions =
      button("Nova recorrência", "ruleNew", "repeat") +
      button("Nova despesa", "newExpense", "expense") +
      button("Nova receita", "newIncome", "income", true);
  $("#primary").innerHTML = actions;
  updateTools();
  icons($("#nav"));
  icons($("#primary"));
}
function params() {
  const q = new URLSearchParams({
    start_date: period.start,
    end_date: period.end,
  });
  if ($("#category").value) q.set("category", $("#category").value);
  return q;
}
function updateScrollRegions() {
  for (const area of document.querySelectorAll(".scroller")) {
    if (area.scrollWidth > area.clientWidth) {
      area.tabIndex = 0;
      area.setAttribute("role", "region");
      area.setAttribute(
        "aria-label",
        area.closest(".panel").querySelector("h2").textContent +
          " · tabela com rolagem horizontal",
      );
    } else {
      for (const attr of ["tabindex", "role", "aria-label"])
        area.removeAttribute(attr);
    }
  }
}
// Each month requires one /cash-flow request for its consolidated totals.
const MAX_FLOW_MONTHS = 36;
const MONTH_NAMES = [
  "jan",
  "fev",
  "mar",
  "abr",
  "mai",
  "jun",
  "jul",
  "ago",
  "set",
  "out",
  "nov",
  "dez",
];
function daysInMonth(year, month) {
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  return [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][
    month - 1
  ];
}
function isoDay(year, month, day) {
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}
function monthRanges(start, end) {
  const ranges = [];
  let year = Number(start.slice(0, 4)),
    month = Number(start.slice(5, 7));
  const lastYear = Number(end.slice(0, 4)),
    lastMonth = Number(end.slice(5, 7));
  while (year < lastYear || (year === lastYear && month <= lastMonth)) {
    if (ranges.length === MAX_FLOW_MONTHS) return null;
    const first = isoDay(year, month, 1),
      last = isoDay(year, month, daysInMonth(year, month));
    ranges.push({
      start: first < start ? start : first,
      end: last > end ? end : last,
      label: `${MONTH_NAMES[month - 1]}/${year}`,
    });
    if (month === 12) {
      year += 1;
      month = 1;
    } else month += 1;
  }
  return ranges;
}
function dataRange(cat) {
  const days = rows
    .filter((r) => r.status !== "cancelled" && (!cat || r.category === cat))
    .flatMap((r) => [r.due_date, r.settlement_date])
    .filter((day) => day && day >= period.start && day <= period.end)
    .sort();
  return days.length ? { start: days[0], end: days.at(-1) } : null;
}
async function loadFlow(get, cat, totals) {
  let range = { ...period },
    ranges = monthRanges(range.start, range.end);
  if (!ranges) {
    range = dataRange(cat);
    ranges = range ? monthRanges(range.start, range.end) : [];
  }
  if (!ranges)
    return {
      totals,
      points: [],
      active: false,
      notice: `A evolução mensal abrange até ${MAX_FLOW_MONTHS} meses com movimento. Reduza o período para visualizar o gráfico.`,
    };
  const months = await Promise.all(
    ranges.map((m) => {
      const q = new URLSearchParams({ start_date: m.start, end_date: m.end });
      if (cat) q.set("category", cat);
      return get(`/cash-flow?${q}`);
    }),
  );
  let realized = 0n,
    projected = 0n;
  const points = months.map((m, i) => {
    realized += m.realized_balance_cents;
    projected += m.projected_balance_cents;
    return {
      ...m,
      day: ranges[i].end,
      label: ranges[i].label,
      moved: [
        m.realized_income_cents,
        m.realized_expense_cents,
        m.pending_income_cents,
        m.pending_expense_cents,
      ].some((value) => value > 0n),
      accumulated_realized_cents: realized,
      accumulated_projected_cents: projected,
    };
  });
  return {
    totals,
    points,
    active: points.some((p) => p.moved),
    start: range?.start,
    end: range?.end,
    notice: "",
  };
}
function draw() {
  updateScrollRegions();
  if (!cash?.active) return;
  plot($("#plot"), cash.points, cash.start, cash.end);
}
function render(data, report, flow, cat) {
  const today = iso(new Date());
  const inRange = (day) => day >= period.start && day <= period.end;
  const matches = (r) => !cat || r.category === cat;
  const content = $("#content");
  cash = flow;
  if (page === "dashboard") {
    const last = rows
      .filter(
        (r) =>
          r.status !== "cancelled" &&
          matches(r) &&
          inRange(r.settlement_date || r.due_date),
      )
      .sort(
        (a, b) =>
          (b.settlement_date || b.due_date).localeCompare(
            a.settlement_date || a.due_date,
          ) || Number(b.id - a.id),
      )
      .slice(0, 6);
    content.innerHTML =
      kpis(report.totals) +
      `<div class="panels dashboard-grid">${chart(flow)}${agenda(rows.filter(matches), today)}</div><div class="panels dashboard-grid">` +
      panel(
        "Últimos movimentos",
        "Lançamentos que compõem o período",
        transactionTable(
          last,
          today,
          true,
          null,
          button("Registrar movimento", "new", "plus"),
        ),
        '<a class="inline-link" href="#flow">Ver fluxo de caixa ↗</a>',
      ) +
      composition(report) +
      "</div>";
  } else if (page === "reports") {
    content.innerHTML =
      kpis(report.totals) +
      panel(
        "Resumo por categoria",
        "Receitas e despesas liquidadas e valores em aberto",
        reportTable(report),
      );
  } else if (page === "flow") {
    content.innerHTML =
      kpis(flow.totals) +
      chart(flow) +
      '<div class="subhead"></div>' +
      panel("Movimentos por mês", "Valores em reais", flowTable(flow));
  } else if (page === "recurring") {
    const items = rules.filter(
      (r) =>
        matches(r) &&
        r.start_date <= period.end &&
        (!r.end_date || r.end_date >= period.start),
    );
    content.innerHTML = panel(
      "Regras mensais",
      `${items.length} regra(s)`,
      ruleTable(items),
    );
  } else {
    const items = data.filter(
      (r) =>
        matches(r) &&
        inRange(r.due_date) &&
        (!["income", "expense"].includes(page) || r.type === page),
    );
    const state = ledgerState[page];
    const visible = state ? localLedger(items, today, state) : items;
    const outside = data.some(
      (r) => (!state || r.type === page) && !inRange(r.due_date),
    );
    const reset = state?.query || state?.status || cat || outside;
    const action = reset
      ? button("Limpar filtros", "clear", "repeat")
      : button("Registrar lançamento", "new", "plus");
    content.innerHTML = panel(
      "Lançamentos",
      `${visible.length} ${visible.length === 1 ? "registro" : "registros"}`,
      transactionTable(visible, today, false, state, action),
    );
  }
  exploreComposition(content);
  icons(content);
  draw();
}
async function load() {
  controller?.abort();
  controller = new AbortController();
  const ver = ++revision;
  const get = (path) => api(path, "GET", undefined, controller.signal);
  const hash = location.hash.slice(1);
  page = Object.hasOwn(pages, hash) ? hash : "dashboard";
  menu(false);
  navigation();
  ready = false;
  loaded = null;
  cash = null;
  $("#content").setAttribute("aria-busy", "true");
  $("#content").innerHTML =
    '<div class="loading">Carregando dados financeiros…</div>';
  const cat = $("#category").value,
    q = params(),
    today = iso(new Date());
  try {
    const [transactions, recurring, account, report, totals] =
      await Promise.all([
        get("/transactions"),
        get("/recurring"),
        ["payable", "receivable", "overdue"].includes(page)
          ? get(`/accounts/${page}?reference_date=${today}`)
          : null,
        ["dashboard", "reports"].includes(page) ? get(`/reports?${q}`) : null,
        ["dashboard", "flow"].includes(page) ? get(`/cash-flow?${q}`) : null,
      ]);
    if (ver !== revision) return;
    rows = transactions;
    rules = recurring;
    const flow = totals ? await loadFlow(get, cat, totals) : null;
    if (ver !== revision) return;
    categories = [
      ...new Set(
        [...rows, ...rules].map((r) => r.category).concat(cat ? [cat] : []),
      ),
    ].sort((a, b) => a.localeCompare(b, "pt-BR"));
    $("#category").innerHTML =
      '<option value="">Todas as categorias</option>' +
      categories
        .map((c) => `<option value="${e(c)}">${e(c)}</option>`)
        .join("");
    $("#category").value = cat;
    loaded = [account ?? rows, report, flow, cat];
    render(...loaded);
    $("#connection").innerHTML = "<i></i> API conectada";
    $("#connection").className = "connection online";
    ready = true;
  } catch (error) {
    if (ver !== revision) return;
    $("#content").innerHTML = panel(
      "Falha ao carregar",
      "",
      empty("Dados indisponíveis", error.message),
      button("Tentar novamente", "retry", "repeat"),
    );
    icons($("#content"));
    $("#connection").innerHTML = "<i></i> Falha na consulta";
    $("#connection").className = "connection offline";
  } finally {
    if (ver === revision) $("#content").setAttribute("aria-busy", "false");
  }
}
// Keep downloads in sync with the filters displayed on screen.
async function download(format, target) {
  if (target.getAttribute("aria-busy") === "true") return;
  if ($("#preset").value === "custom") {
    if (!$("#filters").reportValidity()) return;
    if ($("#from").value > $("#to").value) {
      $("#to").focus();
      return toast("A data final antecede a inicial.", true);
    }
    if ($("#from").value !== period.start || $("#to").value !== period.end) {
      $("#apply").focus();
      return toast("Clique em Aplicar antes de exportar o novo período.", true);
    }
  }
  const filename = `fincore-relatorio_${period.start}_${period.end}.${format}`;
  const label = target.lastChild,
    text = label.textContent;
  target.disabled = true;
  target.setAttribute("aria-busy", "true");
  label.textContent = "Exportando…";
  try {
    const res = await fetch(`/reports/export/${format}?${params()}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw Error(
        typeof err.detail === "string"
          ? `Falha na exportação: ${err.detail}`
          : `Falha na exportação (HTTP ${res.status}).`,
      );
    }
    const name = /filename="([^"]+)"/.exec(
      res.headers.get("Content-Disposition") || "",
    );
    const url = URL.createObjectURL(await res.blob()),
      link = document.createElement("a");
    link.href = url;
    link.download = name ? name[1] : filename;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`Relatório ${format.toUpperCase()} exportado.`);
  } catch (error) {
    toast(error.message, true);
  } finally {
    target.disabled = false;
    target.removeAttribute("aria-busy");
    label.textContent = text;
  }
}
document.addEventListener("click", (ev) => {
  const sort = ev.target.closest("[data-sort]");
  if (sort && ready && ledgerState[page]) {
    const state = ledgerState[page];
    state.desc = state.key === sort.dataset.sort ? !state.desc : false;
    state.key = sort.dataset.sort;
    redrawLedger();
    document.querySelector(`[data-sort="${state.key}"]`)?.focus();
    return;
  }
  const target = ev.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  if (action === "retry") return load();
  if (!ready) return toast("Aguarde o carregamento dos dados.", true);
  if (action === "clear") {
    if (ledgerState[page])
      Object.assign(ledgerState[page], { query: "", status: "" });
    $("#category").value = "";
    $("#preset").value = "all";
    $("#preset").onchange();
    return;
  }
  if (["csv", "pdf"].includes(action)) return download(action, target);
  const items = ["ruleEdit", "deactivate"].includes(action) ? rules : rows;
  const row = items.find((r) => String(r.id) === target.dataset.id) || {};
  const kind =
    action === "newIncome" || ["income", "receivable"].includes(page)
      ? "income"
      : "expense";
  const categoryCounts = new Map();
  for (const item of [...rows, ...rules])
    if (item.type === (row.type || kind))
      categoryCounts.set(
        item.category,
        (categoryCounts.get(item.category) || 0) + 1,
      );
  openEditor(
    ["newIncome", "newExpense"].includes(action) ? "new" : action,
    row,
    {
      ...period,
      all: $("#preset").value === "all",
      categories: [...categories].sort(
        (a, b) => (categoryCounts.get(b) || 0) - (categoryCounts.get(a) || 0),
      ),
      kind,
    },
    (message) => {
      toast(message);
      load().then(() => {
        const next = [...document.querySelectorAll("[data-action]")].find(
          (el) =>
            el.dataset.action === action && el.dataset.id === target.dataset.id,
        );
        (next || $("#main")).focus({ preventScroll: true });
      });
    },
  );
});
$("#filters").onsubmit = (ev) => {
  ev.preventDefault();
  if ($("#from").value > $("#to").value)
    return toast("A data final antecede a inicial.", true);
  period = { start: $("#from").value, end: $("#to").value };
  load();
};
$("#preset").onchange = () => {
  const custom = $("#preset").value === "custom";
  for (const key of ["#fromLabel", "#toLabel", "#apply"])
    $(key).hidden = !custom;
  if (!custom) period = presetRange($("#preset").value);
  $("#from").value = period.start;
  $("#to").value = period.end;
  if (!custom) load();
};
$("#category").onchange = load;
$("#search").oninput = () => {
  ledgerState[page].query = $("#search").value;
  redrawLedger();
};
$("#status").onchange = () => {
  ledgerState[page].status = $("#status").value;
  redrawLedger();
};
$("#order").onchange = () => {
  Object.assign(ledgerState[page], { key: $("#order").value, desc: false });
  redrawLedger();
};
$("#direction").onclick = () => {
  ledgerState[page].desc = !ledgerState[page].desc;
  redrawLedger();
};
// The skip link moves focus only: changing the hash would reload the
// dashboard, because "#main" is not a screen.
$(".skip").onclick = (ev) => {
  ev.preventDefault();
  $("#main").focus();
};
$("#menu").onclick = () => menu(true);
$("#scrim").onclick = () => {
  menu(false);
  $("#menu").focus();
};
window.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") {
    for (const el of document.querySelectorAll(
      ".plot-tip,.plot-guide,.share-tip",
    ))
      el.hidden = true;
    document.querySelector(".share.highlight")?.classList.remove("highlight");
  }
  if (ev.key === "Escape" && document.body.classList.contains("navopen")) {
    menu(false);
    $("#menu").focus();
  }
  if (ev.key === "Tab" && document.body.classList.contains("navopen")) {
    const links = [...$("#sidebar").querySelectorAll("a")];
    if (!ev.shiftKey && document.activeElement === links.at(-1)) {
      ev.preventDefault();
      links[0].focus();
    }
    if (ev.shiftKey && document.activeElement === links[0]) {
      ev.preventDefault();
      links.at(-1).focus();
    }
  }
});
window.addEventListener("hashchange", () => {
  load();
  $("#main").focus({ preventScroll: true });
});
window.addEventListener("resize", () => {
  draw();
  if (!matchMedia("(max-width:760px)").matches) menu(false);
  else if (!document.body.classList.contains("navopen")) menu(false);
});
period = presetRange("month");
$("#from").value = period.start;
$("#to").value = period.end;
icons();
load();
