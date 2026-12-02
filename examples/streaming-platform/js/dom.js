// Tiny DOM helpers. All dynamic text goes through html`` escaping or
// textContent; raw() is reserved for markup the app generated itself.

export function esc(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function raw(markup) {
  return { trusted: true, markup };
}

export function html(strings, ...values) {
  return strings.reduce((out, str, i) => {
    const value = values[i - 1];
    if (Array.isArray(value)) return out + value.join("") + str;
    const text = value?.trusted ? value.markup : esc(value ?? "");
    return out + text + str;
  });
}

export function el(markup) {
  const template = document.createElement("template");
  template.innerHTML = markup.trim();
  return template.content.firstElementChild;
}

export function $(selector, root = document) {
  return root.querySelector(selector);
}

export function $$(selector, root = document) {
  return Array.from(root.querySelectorAll(selector));
}

let toastTimer;
export function toast(message) {
  const node = $("#toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("show"), 2200);
}

export function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}
