function initCustomSelect(wrapper) {
  const select = wrapper.querySelector("select");
  const trigger = wrapper.querySelector(".custom-select-trigger");
  const display = wrapper.querySelector(".custom-select-value");
  const menu = wrapper.querySelector(".custom-select-menu");

  menu.innerHTML = "";
  [...select.options].forEach((opt) => {
    const li = document.createElement("li");
    li.className = "custom-select-option";
    li.role = "option";
    li.tabIndex = -1;
    li.dataset.value = opt.value;
    li.textContent = opt.textContent;
    li.setAttribute("aria-selected", opt.selected ? "true" : "false");
    menu.appendChild(li);
  });

  const options = () => [...menu.querySelectorAll(".custom-select-option")];

  function setValue(value) {
    select.value = value;
    const opt = select.options[select.selectedIndex];
    display.textContent = opt.textContent;
    options().forEach((li) => {
      li.setAttribute("aria-selected", li.dataset.value === value ? "true" : "false");
    });
  }

  function open() {
    wrapper.classList.add("open");
    trigger.setAttribute("aria-expanded", "true");
    menu.hidden = false;
    const selected = menu.querySelector('[aria-selected="true"]');
    (selected || options()[0])?.focus();
  }

  function close(focusTrigger = true) {
    wrapper.classList.remove("open");
    trigger.setAttribute("aria-expanded", "false");
    menu.hidden = true;
    if (focusTrigger) trigger.focus();
  }

  setValue(select.value);
  select.addEventListener("change", () => setValue(select.value));

  function choose(value) {
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  trigger.addEventListener("click", () => {
    if (wrapper.classList.contains("open")) close(false);
    else open();
  });

  wrapper.addEventListener("focusout", (e) => {
    if (!wrapper.contains(e.relatedTarget)) close(false);
  });

  trigger.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      open();
    }
  });

  menu.addEventListener("click", (e) => {
    const li = e.target.closest(".custom-select-option");
    if (!li) return;
    choose(li.dataset.value);
    close();
  });

  menu.addEventListener("keydown", (e) => {
    const items = options();
    const idx = items.indexOf(document.activeElement);
    if (e.key === "Escape") {
      e.preventDefault();
      close();
      return;
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (idx >= 0) {
        choose(items[idx].dataset.value);
        close();
      }
      return;
    }
    if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      (e.key === "Home" ? items[0] : items[items.length - 1]).focus();
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      (items[idx + 1] || items[0]).focus();
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      (items[idx - 1] || items[items.length - 1]).focus();
    }
  });

  document.addEventListener("click", (e) => {
    if (!wrapper.contains(e.target)) close(false);
  });
}

document.querySelectorAll("[data-custom-select]").forEach(initCustomSelect);

const form = document.getElementById("profile-form");
const errorMsg = document.getElementById("error-msg");
const submitBtn = document.getElementById("submit-btn");
const btnLabel = submitBtn.querySelector(".btn-label");
const resultsSection = document.getElementById("results");
const nameInput = document.getElementById("name");
const subjectNameEl = document.getElementById("limerick-subject-name");
const limerickEl = document.getElementById("limerick");
const limerickPlaceholder = document.getElementById("limerick-placeholder");
const limerickTitle = document.getElementById("limerick-title");
const poemLoading = document.getElementById("poem-loading");
const poemStateStatus = document.getElementById("poem-state-status");
const clearFormBtn = document.getElementById("clear-form");
const clearFormStatus = document.getElementById("clear-form-status");
const clearLimerickBtn = document.getElementById("clear-limerick");
const copyLimerickBtn = document.getElementById("copy-limerick");
const copyLimerickStatus = document.getElementById("copy-limerick-status");
let copyablePoem = "";
let hasGenerated = false;
let displayedSubject = null;
const draftKey = "limerickster.form.v1";
const feedbackTimers = new WeakMap();

function showActionFeedback(element, message) {
  clearTimeout(feedbackTimers.get(element));
  element.textContent = message;
  if (message) {
    feedbackTimers.set(element, setTimeout(() => {
      element.textContent = "";
    }, 3000));
  }
}

function setCopyablePoem(text) {
  copyablePoem = text.trim() ? `${limerickTitle.textContent.trim()}\n\n${text}` : "";
  copyLimerickBtn.disabled = !copyablePoem;
  clearLimerickBtn.disabled = !copyablePoem;
  poemStateStatus.textContent = copyablePoem ? "Limerick ready." : "";
  showActionFeedback(copyLimerickStatus, "");
}

copyLimerickBtn.addEventListener("click", async () => {
  const poem = copyablePoem;
  if (!poem.trim()) return;
  try {
    await navigator.clipboard.writeText(poem);
    if (copyablePoem === poem) showActionFeedback(copyLimerickStatus, "Copied.");
  } catch {
    if (copyablePoem === poem) showActionFeedback(copyLimerickStatus, "Copy failed");
  }
});
let typewriterTimer = null;

clearLimerickBtn.addEventListener("click", () => {
  if (!copyablePoem) return;
  cancelTypewriter();
  setCopyablePoem("");
  setPoemActivity();
  limerickEl.replaceChildren();
  limerickEl.classList.remove("is-typing", "is-done");
  limerickEl.hidden = true;
  hasGenerated = false;
  displayedSubject = null;
  updateLimerickHeading();
  showError("");
  setLoading(false);
  resultsSection.focus({ preventScroll: true });
  showActionFeedback(copyLimerickStatus, "Poem cleared.");
});

function setPoemActivity(label = "") {
  poemLoading.hidden = !label;
  if (label) poemStateStatus.textContent = `${label}.`;
}

function cancelTypewriter() {
  if (typewriterTimer !== null) {
    clearTimeout(typewriterTimer);
    typewriterTimer = null;
  }
}

function typeLimerick(el, text) {
  cancelTypewriter();
  const fullText = (text || "").replace(/\r\n?/g, "\n");
  limerickPlaceholder.hidden = true;
  setPoemActivity();
  el.hidden = false;
  el.classList.remove("is-done");
  el.replaceChildren();

  function addLine(content = "") {
    const line = document.createElement("span");
    line.className = "limerick-line";
    const value = document.createTextNode(content);
    line.append(value);
    if (el.childNodes.length) el.append(document.createTextNode("\n"));
    el.append(line);
    return { line, value };
  }

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    fullText.split("\n").forEach((line) => addLine(line));
    el.classList.add("is-done");
    setCopyablePoem(fullText);
    return;
  }
  let current = addLine();
  const cursor = document.createElement("span");
  cursor.className = "limerick-cursor";
  cursor.setAttribute("aria-hidden", "true");
  current.line.append(cursor);
  el.classList.add("is-typing");

  let index = 0;
  const charDelay = 32;
  const newlineDelay = 140;

  function finish() {
    typewriterTimer = null;
    el.classList.remove("is-typing");
    el.classList.add("is-done");
    cursor.remove();
    setCopyablePoem(fullText);
  }

  function tick() {
    if (index >= fullText.length) {
      finish();
      return;
    }
    const ch = fullText[index++];
    if (ch === "\n") {
      current = addLine();
      current.line.append(cursor);
    } else {
      current.value.appendData(ch);
    }
    const delay = ch === "\n" ? newlineDelay : charDelay;
    typewriterTimer = window.setTimeout(tick, delay);
  }

  tick();
}

function updateLimerickHeading() {
  const display = displayedSubject ?? nameInput.value.trim();
  subjectNameEl.textContent = display ? ` ${display}` : "…";
}

function syncFormSelects() {
  form.querySelectorAll("select").forEach((select) => select.dispatchEvent(new Event("change")));
}

function restoreDraft() {
  try {
    const stored = JSON.parse(localStorage.getItem(draftKey) || "{}");
    for (const [name, value] of Object.entries(stored)) {
      const field = form.elements.namedItem(name);
      if (!field || typeof value !== "string") continue;
      if (field instanceof HTMLSelectElement && ![...field.options].some((opt) => opt.value === value)) continue;
      field.value = field.maxLength >= 0
        ? value.slice(0, field.maxLength).replace(/[\uD800-\uDBFF]$/, "")
        : value;
    }
  } catch {
    // The form still works when storage is blocked or the draft is malformed.
  }
  syncFormSelects();
  updateLimerickHeading();
}

function saveDraft() {
  try {
    localStorage.setItem(draftKey, JSON.stringify(Object.fromEntries(new FormData(form))));
  } catch {
    // Draft persistence is optional in private or restricted browser contexts.
  }
}

nameInput.addEventListener("input", updateLimerickHeading);
form.addEventListener("input", saveDraft);
form.addEventListener("change", saveDraft);
clearFormBtn.addEventListener("click", () => {
  form.reset();
  syncFormSelects();
  form.querySelector("details")?.removeAttribute("open");
  try {
    localStorage.removeItem(draftKey);
  } catch {
    // Clearing the visible form still works.
  }
  updateLimerickHeading();
  nameInput.focus();
  showActionFeedback(clearFormStatus, "Form cleared.");
});
restoreDraft();

function setLoading(loading) {
  submitBtn.disabled = loading;
  if (loading) {
    setPoemActivity("Composing limerick");
    limerickEl.hidden = true;
    limerickPlaceholder.hidden = false;
    limerickPlaceholder.textContent = "Five lines are happening…";
    btnLabel.textContent = "Composing…";
  } else {
    limerickPlaceholder.textContent = "Five lines are waiting to happen.";
    btnLabel.textContent = hasGenerated ? "Regenerate Limerick" : "Generate Limerick";
  }
}

function showError(message) {
  errorMsg.textContent = message;
  errorMsg.hidden = !message;
  if (message) {
    poemStateStatus.textContent = "";
    cancelTypewriter();
    setPoemActivity();
    limerickPlaceholder.hidden = true;
    limerickEl.hidden = true;
    limerickEl.classList.remove("is-typing", "is-done");
  } else if (limerickEl.hidden) {
    limerickPlaceholder.hidden = false;
  }
}

function focusLimerick() {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  resultsSection.focus({ preventScroll: true });
  resultsSection.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
}

function renderKit(kit, name) {
  displayedSubject = name;
  updateLimerickHeading();
  showError("");
  typeLimerick(limerickEl, kit.limerick || "");
  hasGenerated = true;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  setCopyablePoem("");
  cancelTypewriter();
  showError("");
  setLoading(true);
  focusLimerick();

  const data = Object.fromEntries(new FormData(form));

  try {
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });

    const payload = await res.json();
    if (!res.ok) {
      throw new Error(
        payload.error
          || (res.status === 429
            ? "Too many requests. Please wait a moment and try again."
            : "Something went wrong.")
      );
    }

    renderKit(payload.kit, payload.profile?.name || data.name.trim());
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});

if ("scrollRestoration" in history) {
  history.scrollRestoration = "manual";
}
window.scrollTo(0, 0);
