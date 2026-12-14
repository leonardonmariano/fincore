import {
  currency,
  dateLabel,
  escapeHTML as e,
  empty,
  button,
  iso,
} from "./ui.js";
const colors = ["#6791ff", "#53d7c1", "#ad93f6", "#f1b874", "#839abf"];
function kpis(t) {
  const cards = [
    [
      "Saldo realizado",
      t.realized_balance_cents,
      "Liquidações no período",
      "wallet",
      "",
      true,
    ],
    [
      "Receitas recebidas",
      t.realized_income_cents,
      `A receber · ${currency(t.pending_income_cents)}`,
      "income",
      "green",
    ],
    [
      "Despesas pagas",
      t.realized_expense_cents,
      `A pagar · ${currency(t.pending_expense_cents)}`,
      "expense",
      "rose",
    ],
    [
      "Saldo projetado",
      t.projected_balance_cents,
      "Realizado + pendências",
      "flow",
      "purple",
    ],
  ];
  return `<section class="kpis" aria-label="Indicadores financeiros">${cards
    .map(
      ([name, value, hint, icon, tone, featured]) =>
        `<article class="kpi ${featured ? "featured" : ""}"><div class="kpiheader"><span class="tile ${tone}"><i data-icon="${icon}"></i></span>${name}</div><strong class="${currency(value).length > 18 ? "long-value" : ""}">${currency(value)}</strong><small>${hint}</small></article>`,
    )
    .join("")}</section>`;
}
function panel(title, description, content, extra = "") {
  return `<section class="panel tablepanel"><div class="panelhead"><div><h2>${e(title)}</h2>${description ? `<p>${e(description)}</p>` : ""}</div>${extra}</div>${content}</section>`;
}
function table(headers, rows, sort = null, compact = false) {
  return `<div class="scroller ${sort ? "ledger-table" : compact ? "recent-table" : ""}"><table><thead><tr>${headers
    .map((h, i) => {
      const key = [
        "description",
        "category",
        "due_date",
        "settlement_date",
        "status",
        "amount_cents",
      ][i];
      if (!sort || !key) return `<th scope="col">${h}</th>`;
      const active = key === sort.key;
      return `<th scope="col" ${active ? `aria-sort="${sort.desc ? "descending" : "ascending"}"` : ""}><button type="button" data-sort="${key}">${h} <span aria-hidden="true">${active ? (sort.desc ? "↓" : "↑") : "↕"}</span></button></th>`;
    })
    .join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
function chart(flow) {
  const points = flow.active ? flow.points : [];
  const message = flow.notice || "Sem movimentos no período";
  return panel(
    "Evolução do saldo",
    "Acumulado mensal em reais · Explore os pontos com o cursor ou as setas",
    `<div class="chartwrap"><canvas id="plot" class="plot" ${points.length ? `role="slider" tabindex="0" aria-label="Explorar saldo por mês" aria-valuemin="1" aria-valuemax="${points.length}" aria-valuenow="1" aria-valuetext="${e(points[0].label)}"` : `role="img" aria-label="${e(message)}"`} ></canvas><span class="plot-guide" hidden></span><div class="plot-tip" role="tooltip" hidden></div>${!points.length ? `<div class="overlay">${e(message)}</div>` : ""}</div>
        <div class="chartnote"><span><i class="dot" style="background:#6c97ff"></i>Realizado</span><span><i class="dot" style="background:#49dab8"></i>Projetado</span></div>`,
    '<span class="tile"><i data-icon="flow"></i></span>',
  );
}
function composition(report) {
  const all = report.categories
    .filter((c) => c.realized_expense_cents > 0n)
    .sort((a, b) =>
      a.realized_expense_cents > b.realized_expense_cents
        ? -1
        : a.realized_expense_cents < b.realized_expense_cents
          ? 1
          : 0,
    );
  const top = all
    .slice(0, 3)
    .map((c) => [c.category, c.realized_expense_cents]);
  if (all.length > 3)
    top.push([
      "Demais categorias",
      all.slice(3).reduce((sum, c) => sum + c.realized_expense_cents, 0n),
    ]);
  let pos = 0;
  const gradient = top
    .map(([, v], i) => {
      const begin = pos;
      pos += (Number(v) / Number(report.totals.realized_expense_cents)) * 100;
      return `${colors[i]} ${begin}% ${pos}%`;
    })
    .join(",");
  const ring = `<div class="donutrow"><div class="donut" style="background:${top.length ? `conic-gradient(${gradient})` : "#233044"}"><div><b>${all.length}</b><small>${all.length === 1 ? "categoria" : "categorias"}</small></div></div></div>`;
  let cumulative = 0;
  const list = top
    .map(([label, value], i) => {
      const share =
        Number(value) / Number(report.totals.realized_expense_cents);
      cumulative += share;
      const pct =
        (share * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) +
        "%";
      return `<button type="button" class="share" data-end="${cumulative}" data-label="${e(label)}" data-value="${currency(value)}" data-pct="${pct}" aria-label="${e(label)}, ${currency(value)}, ${pct}"><i class="dot" style="background:${colors[i]}"></i><span>${e(label)}</span><strong>${currency(value)}</strong></button>`;
    })
    .join("");
  return panel(
    "Despesas por categoria",
    "Participação nas despesas pagas",
    `<div class="composition">${ring}<div class="share-tip" role="tooltip" hidden></div></div><div class="catlist">${list || '<p class="hint">A distribuição aparece após liquidar uma despesa.</p>'}</div>`,
  );
}
function agenda(rows, today) {
  const date = new Date(`${today}T12:00:00`);
  date.setDate(date.getDate() + 6);
  const until = iso(date);
  const pending = rows
    .filter((r) => r.status === "pending")
    .sort((a, b) => a.due_date.localeCompare(b.due_date));
  const groups = [
    [
      "Vencidas",
      "Até ontem",
      "clock",
      "rose",
      pending.filter((r) => r.due_date < today),
    ],
    [
      "Próximos vencimentos",
      `${dateLabel(today).slice(0, 5)} a ${dateLabel(until).slice(0, 5)}`,
      "calendar",
      "",
      pending.filter((r) => r.due_date >= today && r.due_date <= until),
    ],
  ];
  const cards = groups.map(([name, range, icon, tone, items]) => {
    const sum = (kind) =>
      items
        .filter((r) => r.type === kind)
        .reduce((total, r) => total + r.amount_cents, 0n);
    const detail = items.length
      ? `<details class="agenda-detail"><summary>Ver contas (${items.length})</summary><ul>${items.map((r) => `<li><span>${e(r.description)}<small>${dateLabel(r.due_date)} · ${r.type === "income" ? "A receber" : "A pagar"}</small></span><b>${currency(r.amount_cents)}</b></li>`).join("")}</ul></details>`
      : "";
    return `<article class="agenda-item"><div class="agenda-label"><span class="tile ${tone}"><i data-icon="${icon}"></i></span><div><h3>${name}</h3><small>${range}</small></div><b>${items.length}</b></div><dl><div><dt>A pagar</dt><dd>${currency(sum("expense"))}</dd></div><div><dt>A receber</dt><dd>${currency(sum("income"))}</dd></div></dl>${detail}</article>`;
  });
  return panel(
    "Agenda financeira",
    "Posição de hoje · todos os períodos",
    `<div class="agenda">${cards.join("")}</div>`,
  );
}
function exploreComposition(root) {
  const ring = root.querySelector(".donut");
  const items = [...root.querySelectorAll(".share")];
  if (!ring || !items.length) return;
  const tip = root.querySelector(".share-tip");
  const show = (item) => {
    tip.textContent = `${item.dataset.label} · ${item.dataset.value} (${item.dataset.pct})`;
    tip.hidden = false;
    items.forEach((el) => el.classList.toggle("highlight", el === item));
  };
  const hide = () => {
    tip.hidden = true;
    items.forEach((el) => el.classList.remove("highlight"));
  };
  for (const item of items) {
    item.onfocus = item.onpointerenter = item.onclick = () => show(item);
    item.onblur = item.onpointerleave = hide;
    item.onkeydown = (event) => {
      if (event.key === "Escape") hide();
    };
  }
  ring.onpointermove = ring.onpointerdown = (event) => {
    const rect = ring.getBoundingClientRect();
    const dx = event.clientX - rect.left - rect.width / 2,
      dy = event.clientY - rect.top - rect.height / 2;
    const distance = Math.hypot(dx, dy);
    if (
      distance < ring.firstElementChild.clientWidth / 2 ||
      distance > rect.width / 2
    )
      return hide();
    const fraction = (Math.atan2(dx, -dy) / (2 * Math.PI) + 1) % 1;
    show(items.find((el) => Number(el.dataset.end) > fraction) || items.at(-1));
  };
  ring.onpointerleave = hide;
}
function action(name, label, icon, id) {
  return `<button class="iconbtn" data-action="${name}" data-id="${id}" title="${label}" aria-label="${label}"><i data-icon="${icon}"></i></button>`;
}
function status(row, today) {
  const key =
    row.status === "pending" && row.due_date < today ? "late" : row.status;
  return `<span class="tag ${key}">${{ settled: "Liquidado", pending: "Pendente", cancelled: "Cancelado", late: "Vencido" }[key]}</span>`;
}
function transactionTable(
  items,
  today,
  compact = false,
  sort = null,
  emptyAction = "",
) {
  if (!items.length)
    return empty(
      "Nenhum lançamento no período",
      "Ajuste os filtros ou registre um lançamento com vencimento neste período.",
      "stack",
      emptyAction,
    );
  const headers = [
    "Descrição",
    "Categoria",
    "Vencimento",
    ...(compact ? [] : ["Liquidação"]),
    "Situação",
    "Valor",
    ...(compact ? [] : ["Ações"]),
  ];
  return table(
    headers,
    items.map((r) => {
      const positive = r.type === "income",
        tone = positive ? "green" : "rose";
      const buttons =
        r.status === "pending"
          ? [
              action("edit", "Editar", "edit", r.id),
              action("settle", "Liquidar", "check", r.id),
              action("cancel", "Cancelar", "cancel", r.id),
              ...(r.recurring_transaction_id
                ? []
                : [action("delete", "Excluir", "trash", r.id)]),
            ].join("")
          : "—";
      return `<tr><td><div class="namecell"><span class="tile ${tone}"><i data-icon="${positive ? "income" : "expense"}"></i></span><span>${e(r.description)}</span></div></td><td data-label="Categoria">${e(r.category)}</td><td data-label="Vencimento" class="${r.status === "pending" && r.due_date < today ? "due-late" : ""}">${dateLabel(r.due_date)}</td>${compact ? "" : `<td data-label="Liquidação">${dateLabel(r.settlement_date)}</td>`}
        <td data-label="Situação">${status(r, today)}</td><td data-label="Valor" class="amount ${positive ? "pos" : "neg"}">${positive ? "+" : "−"}${currency(r.amount_cents)}</td>${compact ? "" : `<td><div class="rowactions">${buttons}</div></td>`}</tr>`;
    }),
    sort,
    compact,
  );
}
function ruleTable(items) {
  if (!items.length)
    return empty(
      "Nenhuma recorrência neste período",
      "Cadastre uma regra mensal ou altere os filtros.",
      "repeat",
      button("Cadastrar regra mensal", "ruleNew", "plus"),
    );
  return table(
    [
      "Descrição",
      "Categoria",
      "Tipo",
      "Dia",
      "Vigência",
      "Valor",
      "Situação",
      "Ações",
    ],
    items.map(
      (r) =>
        `<tr><td>${e(r.description)}</td><td>${e(r.category)}</td><td>${r.type === "income" ? "Receita" : "Despesa"}</td><td>${r.due_day}</td><td>${dateLabel(r.start_date)} – ${r.end_date ? dateLabel(r.end_date) : "sem término"}</td><td class="amount">${currency(r.amount_cents)}</td>
        <td><span class="tag ${r.active ? "active" : ""}">${r.active ? "Ativa" : "Inativa"}</span></td><td><div class="rowactions">${action("ruleEdit", "Editar regra", "edit", r.id)}${r.active ? action("deactivate", "Desativar", "cancel", r.id) : ""}</div></td></tr>`,
    ),
  );
}
function reportTable(report) {
  const headers = [
    "Categoria",
    "Receitas",
    "Despesas",
    "Realizado",
    "A receber",
    "A pagar",
    "Projetado",
  ];
  const keys = [
    "realized_income_cents",
    "realized_expense_cents",
    "realized_balance_cents",
    "pending_income_cents",
    "pending_expense_cents",
    "projected_balance_cents",
  ];
  if (!report.categories.length)
    return empty(
      "Nenhuma categoria com movimento",
      "Ajuste o período ou registre um lançamento.",
      "report",
      button("Registrar movimento", "new", "plus"),
    );
  return table(
    headers,
    [
      ...report.categories,
      { category: "Total do período", ...report.totals },
    ].map(
      (c) =>
        `<tr><td>${e(c.category)}</td>${keys.map((k) => `<td class="amount">${currency(c[k])}</td>`).join("")}</tr>`,
    ),
  );
}
function flowTable(flow) {
  const keys = [
    "realized_income_cents",
    "realized_expense_cents",
    "pending_income_cents",
    "pending_expense_cents",
    "accumulated_realized_cents",
    "accumulated_projected_cents",
  ];
  const months = flow.points.filter((d) => d.moved);
  if (!months.length)
    return empty(
      flow.notice ? "Período longo demais para a evolução mensal" : "Nenhum movimento no fluxo",
      flow.notice || "Os meses com valores realizados ou pendentes aparecem aqui.",
      "flow",
      button("Registrar movimento", "new", "plus"),
    );
  return table(
    [
      "Mês",
      "Entradas",
      "Saídas",
      "A receber",
      "A pagar",
      "Acum. realizado",
      "Acum. projetado",
    ],
    months.map(
      (d) =>
        `<tr><td>${e(d.label)}</td>${keys.map((k) => `<td class="amount">${currency(d[k])}</td>`).join("")}</tr>`,
    ),
  );
}
export {
  agenda,
  exploreComposition,
  kpis,
  panel,
  chart,
  composition,
  transactionTable,
  ruleTable,
  reportTable,
  flowTable,
};
