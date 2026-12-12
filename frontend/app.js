"use strict";

const form = document.querySelector("#editor");
const title = document.querySelector("#editor-title");
const cancel = document.querySelector("#cancel");
const items = document.querySelector("#items");
const status = document.querySelector("#status");
let editing = null;
let busy = false;

async function request(path = "", options) {
  const response = await fetch("/api/items" + path, options);
  if (!response.ok) throw new Error(`Помилка API (HTTP ${response.status})`);
  return response.status === 204 ? null : response.json();
}

function resetEditor() {
  editing = null;
  form.reset();
  title.textContent = "Новий запис";
  cancel.hidden = true;
}

function button(label, handler) {
  const element = document.createElement("button");
  element.textContent = label;
  element.className = "secondary";
  element.addEventListener("click", handler);
  return element;
}

async function refresh(message = "") {
  const records = await request();
  items.replaceChildren();
  for (const record of records) {
    const row = document.createElement("li");
    const name = document.createElement("strong");
    const description = document.createElement("p");
    name.textContent = record.name;
    description.textContent = record.description || "Без опису";
    const actions = document.createElement("div");
    actions.className = "actions";
    actions.append(
      button("Редагувати", () => {
        editing = record.id;
        form.elements.name.value = record.name;
        form.elements.description.value = record.description || "";
        title.textContent = "Редагування запису";
        cancel.hidden = false;
        form.elements.name.focus();
      }),
      button("Видалити", () => operate(async () => {
        if (!window.confirm(`Видалити запис «${record.name}»?`)) return;
        await request("/" + record.id, { method: "DELETE" });
        if (editing === record.id) resetEditor();
        await refresh("Запис видалено.");
      }))
    );
    row.append(name, description, actions);
    items.append(row);
  }
  status.textContent = [message, records.length ? `Записів: ${records.length}` : "Записів ще немає."].filter(Boolean).join(" ");
}

async function operate(action) {
  if (busy) return;
  busy = true;
  const buttons = [...document.querySelectorAll("button")];
  buttons.forEach((element) => { element.disabled = true; });
  try {
    await action();
  } catch (error) {
    status.textContent = error.message || "Не вдалося виконати запит.";
  } finally {
    busy = false;
    buttons.forEach((element) => { element.disabled = false; });
  }
}

cancel.addEventListener("click", resetEditor);
form.addEventListener("submit", (event) => {
  event.preventDefault();
  operate(async () => {
    const fields = new FormData(form);
    const name = fields.get("name").trim();
    if (!name) throw new Error("Введіть назву запису.");
    await request(editing === null ? "" : "/" + editing, {
      method: editing === null ? "POST" : "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, description: fields.get("description").trim() || null }),
    });
    resetEditor();
    await refresh("Запис збережено.");
  });
});
operate(refresh);
