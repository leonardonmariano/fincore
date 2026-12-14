const paths = {
  layout: "M3 3h7v7H3z M14 3h7v4h-7z M14 11h7v10h-7z M3 14h7v7H3z",
  income: "M5 17 18 4 M7 4h11v11",
  expense: "M5 6l13 13 M7 19h11V8",
  wallet: "M3 7h17v13H3z M4 7V5l13-2v4 M16 12h5v4h-5z",
  calendar: "M3 6h18v15H3z M7 3v6 M17 3v6 M3 11h18",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 6v6l4 2",
  repeat: "M3 10V7h15l-3-3 M21 14v3H6l3 3",
  flow: "M3 19V5 M3 19h18 M5 15l5-6 4 3 6-8",
  report: "M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h6",
  code: "M7 6l-5 6 5 6 M17 6l5 6-5 6 M14 4l-4 16",
  layers: "M2 8l10-5 10 5-10 5z M3 12l9 5 9-5 M3 16l9 5 9-5",
  plus: "M12 4v16 M4 12h16",
  menu: "M3 6h18 M3 12h18 M3 18h18",
  close: "M5 5l14 14 M19 5 5 19",
  edit: "M4 16 16 4l4 4L8 20l-5 1z M13 7l4 4",
  cancel: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M6 6l12 12",
  check: "M3 12l6 6L21 6",
  chart: "M4 19V9 M10 19V4 M16 19v-7 M22 19V7",
  stack: "M3 5h18v5H3z M3 14h18v5H3z",
  download: "M12 3v12 M7 10l5 5 5-5 M3 16v5h18v-5",
  trash: "M4 6h16 M8 6V3h8v3 M6 7l1 14h10l1-14",
  play: "M6 3l14 9-14 9z",
  pie: "M12 3v9h9a9 9 0 1 1-9-9 M15 2a8 8 0 0 1 7 7h-7z",
};
function icons(root = document) {
  for (const node of root.querySelectorAll("[data-icon]")) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg"),
      path = document.createElementNS(ns, "path");
    for (const [key, value] of Object.entries({
      viewBox: "0 0 24 24",
      class: "icon",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "1.75",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
      focusable: "false",
    }))
      svg.setAttribute(key, value);
    path.setAttribute("d", paths[node.dataset.icon] || paths.stack);
    svg.append(path);
    node.replaceWith(svg);
  }
}
function escapeHTML(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
}
function currency(value) {
  const cents = BigInt(value);
  const abs = cents < 0n ? -cents : cents;
  return `${cents < 0n ? "−" : ""}R$ ${(abs / 100n).toLocaleString("pt-BR")},${String(abs % 100n).padStart(2, "0")}`;
}
function iso(date) {
  return `${String(date.getFullYear()).padStart(4, "0")}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}
function dateLabel(value) {
  return value ? value.slice(0, 10).split("-").reverse().join("/") : "—";
}
function moneyInput(value) {
  const raw = value.trim();
  if (!/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/.test(raw))
    throw Error("Informe um valor em reais, como 1.234,56.");
  const [whole, decimal = ""] = raw.replaceAll(".", "").split(",");
  const cents = BigInt(whole) * 100n + BigInt(decimal.padEnd(2, "0"));
  if (cents < 1n || cents > 9223372036854775807n)
    throw Error("Valor fora do intervalo permitido.");
  if (typeof JSON.rawJSON === "function") return JSON.rawJSON(cents.toString());
  if (cents > BigInt(Number.MAX_SAFE_INTEGER))
    throw Error("Este valor exige um navegador com suporte a JSON exato.");
  return Number(cents);
}
async function api(path, method = "GET", data, signal) {
  const options = { method, signal, headers: { Accept: "application/json" } };
  if (data !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const res = await fetch(path, options);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const details = err.detail;
    const message = Array.isArray(details)
      ? details.map((d) => `${d.loc.at(-1)} · ${d.msg}`).join("\n")
      : details;
    throw Error(message || `Falha HTTP ${res.status}`);
  }
  if (res.status === 204) return null;
  return JSON.parse(await res.text(), (key, val, context) => {
    if (
      key.endsWith("_cents") ||
      key === "id" ||
      (key.endsWith("_id") && val !== null)
    ) {
      if (context?.source) return BigInt(context.source);
      if (!Number.isSafeInteger(val))
        throw Error(
          "O navegador não oferece precisão suficiente para este valor.",
        );
      return BigInt(val);
    }
    return val;
  });
}
function empty(title, detail = "", icon = "stack", action = "") {
  return `<div class="empty"><span class="tile"><i data-icon="${icon}"></i></span><strong>${escapeHTML(title)}</strong>${detail ? `<p>${escapeHTML(detail)}</p>` : ""}${action}</div>`;
}
function button(label, action, icon, primary = false) {
  return `<button type="button" class="btn ${primary ? "blue" : ""}" data-action="${action}"><i data-icon="${icon}"></i>${label}</button>`;
}
function plot(canvas, flow, start, end) {
  if (!canvas) return;
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  if (!width) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const left = 63,
    right = width - 14,
    top = 18,
    bottom = height - 25;
  const values = flow.flatMap((d) => [
    Number(d.accumulated_realized_cents) / 100,
    Number(d.accumulated_projected_cents) / 100,
  ]);
  let min = 0,
    max = 0;
  for (const value of values) {
    min = Math.min(min, value);
    max = Math.max(max, value);
  }
  if (min === max) max = min + 1;
  const y = (n) => bottom - ((bottom - top) * (n - min)) / (max - min);
  const axis = new Intl.NumberFormat("pt-BR", {
    notation: "compact",
    maximumFractionDigits: 1,
  });
  ctx.font = "10px Segoe UI, sans-serif";
  ctx.textAlign = "right";
  ctx.fillStyle = "#a0afc3";
  for (let i = 0; i <= 4; i++) {
    const n = min + ((max - min) * i) / 4,
      pos = y(n);
    ctx.strokeStyle = "#263247";
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(left, pos);
    ctx.lineTo(right, pos);
    ctx.stroke();
    if (flow.length) ctx.fillText(axis.format(n), left - 8, pos + 3);
  }
  if (!flow.length) return;
  const first = Date.parse(start),
    last = Date.parse(end);
  const x = (day) =>
    first === last
      ? (left + right) / 2
      : left + ((right - left) * (Date.parse(day) - first)) / (last - first);
  ctx.textAlign = "left";
  ctx.fillText(dateLabel(start), left, height - 4);
  ctx.textAlign = "right";
  ctx.fillText(dateLabel(end), right, height - 4);
  if (width > 480 && last - first >= 6 * 86400000) {
    ctx.textAlign = "center";
    for (const fraction of [0.25, 0.5, 0.75]) {
      const tick = new Date(
        first + Math.round(((last - first) * fraction) / 86400000) * 86400000,
      )
        .toISOString()
        .slice(0, 10);
      ctx.fillText(dateLabel(tick).slice(0, 5), x(tick), height - 4);
    }
  }
  for (const [key, color, dashed] of [
    ["accumulated_realized_cents", "#6c97ff", false],
    ["accumulated_projected_cents", "#49dab8", true],
  ]) {
    ctx.beginPath();
    ctx.moveTo(left, y(0));
    let prev = 0;
    for (const day of flow) {
      const pos = x(day.day),
        next = Number(day[key]) / 100;
      ctx.lineTo(pos, y(prev));
      ctx.lineTo(pos, y(next));
      prev = next;
    }
    ctx.lineTo(right, y(prev));
    ctx.strokeStyle = color;
    ctx.lineWidth = dashed ? 1.7 : 2.6;
    ctx.setLineDash(dashed ? [5, 4] : []);
    ctx.stroke();
    if (!dashed) {
      ctx.lineTo(right, bottom);
      ctx.lineTo(left, bottom);
      ctx.closePath();
      const fill = ctx.createLinearGradient(0, top, 0, bottom);
      fill.addColorStop(0, "#5187ff38");
      fill.addColorStop(1, "#5187ff06");
      ctx.fillStyle = fill;
      ctx.fill();
    }
  }
  const wrap = canvas.parentElement,
    tip = wrap.querySelector(".plot-tip"),
    guide = wrap.querySelector(".plot-guide");
  let selected = Math.min(flow.length - 1, Number(canvas.dataset.index || 0));
  function inspect(index) {
    selected = Math.max(0, Math.min(flow.length - 1, index));
    canvas.dataset.index = String(selected);
    const d = flow[selected],
      pos = x(d.day),
      name = d.label ?? dateLabel(d.day),
      realized = currency(d.accumulated_realized_cents),
      projected = currency(d.accumulated_projected_cents);
    tip.innerHTML = `<b>${escapeHTML(name)}</b><span>Realizado <strong>${realized}</strong></span><span>Projetado <strong>${projected}</strong></span>`;
    tip.hidden = guide.hidden = false;
    tip.style.left = `${Math.max(0, Math.min(width - tip.offsetWidth, pos + (pos > width / 2 ? -tip.offsetWidth - 10 : 10)))}px`;
    guide.style.left = `${pos}px`;
    canvas.setAttribute("aria-valuenow", String(selected + 1));
    canvas.setAttribute(
      "aria-valuetext",
      `${name}, realizado ${realized}, projetado ${projected}`,
    );
  }
  function hide() {
    tip.hidden = guide.hidden = true;
  }
  canvas.onpointermove = canvas.onpointerdown = (event) => {
    const px = event.clientX - canvas.getBoundingClientRect().left;
    const index = flow.reduce(
      (best, d, i) =>
        Math.abs(x(d.day) - px) < Math.abs(x(flow[best].day) - px) ? i : best,
      0,
    );
    inspect(index);
  };
  canvas.onfocus = () => inspect(selected);
  canvas.onpointerleave = () => {
    if (document.activeElement !== canvas) hide();
  };
  canvas.onblur = hide;
  canvas.onkeydown = (event) => {
    const positions = {
      ArrowRight: selected + 1,
      ArrowLeft: selected - 1,
      ArrowUp: selected + 1,
      ArrowDown: selected - 1,
      Home: 0,
      End: flow.length - 1,
    };
    if (event.key in positions) {
      event.preventDefault();
      inspect(positions[event.key]);
    }
    if (event.key === "Escape") hide();
  };
  if (!tip.hidden || document.activeElement === canvas) inspect(selected);
}

export {
  icons,
  escapeHTML,
  currency,
  iso,
  dateLabel,
  moneyInput,
  api,
  empty,
  button,
  plot,
};
