import {
  api,
  currency,
  escapeHTML as e,
  iso,
  moneyInput,
  icons,
} from "./ui.js";
const dialog = document.querySelector("#dialog"),
  editor = document.querySelector("#editor");
const today = () => iso(new Date());
function input(label, key, value = "", type = "text", options = "") {
  return `<label class="${type === "text" ? "wide" : ""}">${label}<input name="${key}" type="${type}" value="${e(value)}" ${type === "date" ? 'min="0001-01-01" max="9999-12-31"' : ""} ${options}></label>`;
}
function select(label, key, choices, selected) {
  return `<label>${label}<select name="${key}">${choices.map(([value, name]) => `<option value="${value}" ${String(selected) === value ? "selected" : ""}>${name}</option>`).join("")}</select></label>`;
}
function bookFields(row, rule, kind) {
  const value = row.amount_cents
    ? currency(row.amount_cents).replace(/^R\$\s*/, "")
    : "";
  return (
    input(
      "Descrição",
      "description",
      row.description,
      "text",
      'required maxlength="255" autocomplete="off"',
    ) +
    input(
      "Categoria",
      "category",
      row.category,
      "text",
      'required maxlength="100" list="categoryList"',
    ) +
    `<label>Valor (R$)<input name="amount" inputmode="decimal" value="${value}" placeholder="0,00" required></label>` +
    select(
      "Tipo",
      "type",
      [
        ["income", "Receita"],
        ["expense", "Despesa"],
      ],
      row.type || kind,
    ) +
    (rule
      ? input(
          "Dia de vencimento",
          "due_day",
          row.due_day ?? 1,
          "number",
          'min="1" max="31" required',
        ) +
        input(
          "Início da vigência",
          "start_date",
          row.start_date ?? today(),
          "date",
          "required",
        ) +
        input("Fim da vigência (opcional)", "end_date", row.end_date, "date") +
        (row.id
          ? select(
              "Situação",
              "active",
              [
                ["true", "Ativa"],
                ["false", "Inativa"],
              ],
              row.active,
            )
          : "")
      : input(
          "Vencimento",
          "due_date",
          row.due_date ?? today(),
          "date",
          "required",
        ))
  );
}
function maskMoney(field, final = false, event = null) {
  const raw = field.value;
  const clean = raw.replace(/^\s*R\$\s*/, "").trim();
  if (!clean || !/^[\d.]+(?:,\d{0,2})?$/.test(clean)) return;
  if (
    (event?.inputType === "insertFromPaste" || final) &&
    clean.includes(".") &&
    !/^\d{1,3}(?:\.\d{3})+(?:,\d{0,2})?$/.test(clean)
  )
    return;
  const [integer, fraction] = clean.split(",");
  const digits = integer.replaceAll(".", "");
  if (!digits) return;
  const pos = field.selectionStart ?? raw.length;
  const significant = raw.slice(0, pos).replace(/[^\d,]/g, "").length;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  field.value =
    grouped +
    (final
      ? "," + (fraction || "").padEnd(2, "0")
      : fraction === undefined
        ? ""
        : "," + fraction);
  let caret = 0,
    count = 0;
  while (caret < field.value.length && count < significant) {
    if (/[\d,]/.test(field.value[caret])) count++;
    caret++;
  }
  if (!final) field.setSelectionRange(caret, caret);
}
function validationError(field, message) {
  const error = new Error(message);
  error.field = field;
  throw error;
}
function validateFields() {
  const fields = editor.elements;
  for (const field of editor.querySelectorAll("input,select")) {
    if (field.required && !field.value.trim())
      validationError(
        field,
        `Preencha o campo ${field.labels[0].textContent.trim()}.`,
      );
    if (field.value.includes("\0"))
      validationError(
        field,
        `O campo ${field.labels[0].textContent.trim()} contém um caractere nulo. Digite o texto novamente.`,
      );
    if (!field.validity.valid)
      validationError(
        field,
        field.name === "due_day"
          ? "Informe um dia entre 1 e 31."
          : "Informe uma data válida no intervalo permitido.",
      );
    if (field.name === "amount") {
      try {
        moneyInput(field.value);
      } catch (error) {
        validationError(field, error.message);
      }
    }
  }
  if (fields.end_date?.value && fields.end_date.value < fields.start_date.value)
    validationError(
      fields.end_date,
      "O fim deve ser igual ou posterior à data inicial.",
    );
}
function summary(row) {
  const title = row.type === "income" ? "Receita" : "Despesa";
  return `<aside class="record-summary wide"><span>${title} · ${e(row.category)}</span><strong>${e(row.description)}</strong><div><b>${currency(row.amount_cents)}</b><span>Vencimento ${row.due_date.split("-").reverse().join("/")}</span></div></aside>`;
}
function payload(form, rule, editing) {
  const data = Object.fromEntries(new FormData(form));
  const result = {
    description: data.description,
    category: data.category,
    type: data.type,
    amount_cents: moneyInput(data.amount),
  };
  if (rule) {
    Object.assign(result, {
      start_date: data.start_date,
      end_date: data.end_date || null,
      due_day: Number(data.due_day),
    });
    if (result.end_date && result.start_date > result.end_date)
      throw Error("O fim da vigência deve ser igual ou posterior ao início.");
    if (editing) result.active = data.active === "true";
  } else result.due_date = data.due_date;
  return result;
}
function openEditor(action, row, context, onSuccess) {
  const labels = {
    new: "Novo lançamento",
    edit: "Editar lançamento",
    ruleNew: "Nova recorrência",
    ruleEdit: "Editar recorrência",
    cancel: "Cancelar lançamento",
    delete: "Excluir lançamento",
    deactivate: "Desativar recorrência",
    settle: "Liquidar lançamento",
    generate: "Gerar ocorrências",
  };
  const rule = ["ruleNew", "ruleEdit"].includes(action),
    editing = ["edit", "ruleEdit"].includes(action);
  const danger = ["delete", "cancel", "deactivate"].includes(action);
  let fields,
    send,
    success,
    buttonText = "Salvar";
  if (rule || editing || action === "new") {
    fields =
      (editing && !rule ? summary(row) : "") +
      bookFields(row, rule, context.kind);
    const suggestions = context.categories
      .filter((c) => c !== row.category)
      .slice(0, 4);
    if (suggestions.length)
      fields += `<div class="suggestions wide"><span>Sugestões de categoria</span>${suggestions.map((c) => `<button type="button" data-category="${e(c)}">${e(c)}</button>`).join("")}</div>`;
    fields += `<datalist id="categoryList">${context.categories.map((c) => `<option value="${e(c)}"></option>`).join("")}</datalist>`;
    const path = rule ? "/recurring" : "/transactions";
    send = () =>
      api(
        editing ? `${path}/${row.id}` : path,
        editing ? "PUT" : "POST",
        payload(editor, rule, editing),
      );
    success = rule ? "Recorrência salva." : "Lançamento salvo.";
  } else if (action === "generate") {
    const now = new Date();
    const start = context.all
      ? iso(new Date(now.getFullYear(), now.getMonth(), 1))
      : context.start;
    const end = context.all
      ? iso(new Date(now.getFullYear(), now.getMonth() + 1, 0))
      : context.end;
    fields =
      "<p>Serão geradas parcelas para todas as regras ativas com vencimento no período. Parcelas já existentes serão preservadas.</p>" +
      input("De", "start_date", start, "date", "required") +
      input("Até", "end_date", end, "date", "required");
    buttonText = "Gerar parcelas";
    send = () => {
      const data = Object.fromEntries(new FormData(editor));
      if (data.start_date > data.end_date)
        throw Error("Confira a ordem das datas.");
      return api("/recurring/generate", "POST", data);
    };
  } else if (action === "settle") {
    fields =
      summary(row) +
      input(
        "Data da liquidação",
        "settlement_date",
        today(),
        "date",
        "required",
      );
    send = () =>
      api(
        `/transactions/${row.id}/settle`,
        "PATCH",
        Object.fromEntries(new FormData(editor)),
      );
    success = "Liquidação registrada.";
    buttonText = "Liquidar";
  } else {
    const prompt = {
      cancel: "Cancelar este lançamento? Ele será retirado das projeções.",
      delete: "Excluir este lançamento pendente? A exclusão é definitiva.",
      deactivate:
        "Desativar esta regra? As parcelas já geradas serão preservadas.",
    };
    fields =
      `<p>${prompt[action]}</p>` +
      (row.due_date
        ? summary(row)
        : `<p><b>${e(row.description)}</b> · ${currency(row.amount_cents)}</p>`);
    const path =
      action === "deactivate"
        ? `/recurring/${row.id}/deactivate`
        : `/transactions/${row.id}${action === "cancel" ? "/cancel" : ""}`;
    send = () => api(path, action === "delete" ? "DELETE" : "PATCH");
    success = "Alteração confirmada.";
    buttonText = "Confirmar";
  }
  document.querySelector("#dialogTitle").textContent = labels[action];
  document.querySelector("#fields").innerHTML = fields;
  const submit = document.querySelector("#submit"),
    err = document.querySelector("#formError");
  err.textContent = "";
  submit.disabled = false;
  submit.textContent = buttonText;
  submit.className = `btn ${danger ? "danger" : "blue"}`;
  const amount = editor.elements.amount;
  if (amount) {
    amount.oninput = (event) => maskMoney(amount, false, event);
    amount.onblur = () => maskMoney(amount, true);
  }
  editor.oninput = (event) => {
    event.target.removeAttribute("aria-invalid");
    event.target.removeAttribute("aria-describedby");
    err.textContent = "";
  };
  for (const chip of editor.querySelectorAll("[data-category]"))
    chip.onclick = () => {
      const field = editor.elements.category;
      field.value = chip.dataset.category;
      field.dispatchEvent(new Event("input", { bubbles: true }));
      field.focus();
    };
  editor.onsubmit = async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    err.textContent = "";
    try {
      validateFields();
      submit.disabled = true;
      submit.textContent = danger
        ? "Confirmando…"
        : action === "generate"
          ? "Gerando…"
          : "Salvando…";
      editor.setAttribute("aria-busy", "true");
      const pending = send();
      for (const control of editor.querySelectorAll(
        "#fields input,#fields select,#fields button,[data-close]",
      ))
        control.disabled = true;
      const result = await pending;
      dialog.close();
      onSuccess(
        action === "generate"
          ? `${result.generated_count} parcela(s) gerada(s) · ${result.skipped_count} já existente(s).`
          : success,
      );
    } catch (error) {
      err.textContent = error.message;
      if (error.field) {
        error.field.setAttribute("aria-invalid", "true");
        error.field.setAttribute("aria-describedby", "formError");
        error.field.focus();
      }
    } finally {
      submit.disabled = false;
      editor.removeAttribute("aria-busy");
      submit.textContent = buttonText;
      for (const control of editor.querySelectorAll(
        "#fields input,#fields select,#fields button,[data-close]",
      ))
        control.disabled = false;
    }
  };
  icons(dialog);
  dialog.showModal();
  (danger
    ? editor.querySelector("footer [data-close]")
    : editor.querySelector("#fields input")
  )?.focus();
}
dialog.addEventListener("click", (event) => {
  if (
    event.target.closest("[data-close]") &&
    !document.querySelector("#submit").disabled
  )
    dialog.close();
});
dialog.addEventListener("cancel", (event) => {
  if (document.querySelector("#submit").disabled) event.preventDefault();
});
export { openEditor };
