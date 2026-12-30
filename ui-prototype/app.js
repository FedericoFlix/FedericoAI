const form = document.querySelector("#chatForm");
const input = document.querySelector("#messageInput");
const chatContent = document.querySelector("#chatContent");
const chatArea = document.querySelector("#chatArea");
const toast = document.querySelector("#toast");
const sidebar = document.querySelector("#sidebar");
const backdrop = document.querySelector("#backdrop");
let toastTimer;

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("visible"), 2400);
}

function escapeHtml(value) {
  return value.replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function addMessage(text, role, content) {
  const article = document.createElement("article");
  article.className = `message ${role}-message`;
  article.innerHTML = content(text);
  chatContent.append(article);
  chatArea.scrollTop = chatArea.scrollHeight;
}

function addUserMessage(text) {
  const safeText = escapeHtml(text).replace(/\n/g, "<br>");
  addMessage(text, "user", () => `
    <div class="message-body">
      <div class="message-meta"><span>Vos</span><time>ahora</time></div>
      <div class="user-bubble">${safeText}</div>
    </div>
    <div class="avatar message-avatar">F</div>
  `);
}

function addAssistantMessage(text) {
  window.setTimeout(async () => {
    const placeholder = document.createElement("article");
    placeholder.className = "message assistant-message pending-message";
    placeholder.innerHTML = `
      <div class="assistant-mark" aria-hidden="true">
        <svg viewBox="0 0 32 32" fill="none"><path d="M16 3.5 27 9.75v12.5L16 28.5 5 22.25V9.75L16 3.5Z" stroke="currentColor" stroke-width="1.5"/><path d="m11 20 5-10 5 10m-7.5-4h5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </div>
      <div class="message-body">
        <div class="message-meta"><span>FedericoAI</span><time>ahora</time><span class="reply-status"><i></i> Pensando</span></div>
        <div class="assistant-copy"><p>Consultando el modelo local...</p></div>
      </div>`;
    chatContent.append(placeholder);
    chatArea.scrollTop = chatArea.scrollHeight;

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      const result = await response.json();
      placeholder.remove();
      if (!response.ok || result.status === "error") {
        throw new Error(result.message || "No se pudo consultar Ollama.");
      }
      addMessage("", "assistant", () => `
        <div class="assistant-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" fill="none"><path d="M16 3.5 27 9.75v12.5L16 28.5 5 22.25V9.75L16 3.5Z" stroke="currentColor" stroke-width="1.5"/><path d="m11 20 5-10 5 10m-7.5-4h5" stroke="currentColor" stroke-width="1.7" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>
        </div>
        <div class="message-body">
          <div class="message-meta"><span>FedericoAI</span><time>ahora</time><span class="reply-status"><i></i> Ollama</span></div>
          <div class="assistant-copy">${escapeHtml(result.message).replace(/\n/g, "<br>")}</div>
          <div class="message-tools"><button class="tool-button" aria-label="Copiar respuesta" title="Copiar respuesta">▢</button></div>
        </div>
      `);
    } catch (error) {
      placeholder.remove();
      addMessage("", "assistant", () => `
        <div class="assistant-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" fill="none"><path d="M16 3.5 27 9.75v12.5L16 28.5 5 22.25V9.75L16 3.5Z" stroke="currentColor" stroke-width=\"1.5\"/><path d=\"m11 20 5-10 5 10m-7.5-4h5\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>
        </div>
        <div class="message-body">
          <div class="message-meta"><span>FedericoAI</span><time>ahora</time><span class="reply-status"><i></i> Sin conexión</span></div>
          <div class="assistant-copy"><p>${escapeHtml(error.message)}</p></div>
        </div>
      `);
    }
  }, 420);
}

async function refreshOllamaStatus() {
  const label = document.querySelector(".local-top");
  const on = document.querySelector(".local-on");
  if (!label || !on) return;
  try {
    const response = await fetch("/api/status");
    const status = await response.json();
    if (status.status === "ready") {
      on.textContent = "ACTIVA";
      label.title = `${status.provider}: ${status.model}`;
    } else if (status.status === "model_missing") {
      on.textContent = "MODELO";
      label.title = `Descargá ${status.model} con: ollama pull ${status.model}`;
      showToast(`Modelo no encontrado: ${status.model}`);
    } else {
      on.textContent = "OFFLINE";
      label.title = "Ollama no está disponible";
    }
  } catch {
    on.textContent = "OFFLINE";
  }
}

function sendMessage(text) {
  const value = text.trim();
  if (!value) return;
  document.querySelector("#suggestionRow")?.remove();
  addUserMessage(value);
  input.value = "";
  input.style.height = "auto";
  addAssistantMessage(value);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(input.value);
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => sendMessage(button.dataset.prompt));
});

document.querySelector("#newChat").addEventListener("click", () => {
  fetch("/api/reset", { method: "POST" }).catch(() => {});
  chatContent.innerHTML = `
    <div class="date-divider"><span></span><small>NUEVA CONVERSACIÓN</small><span></span></div>
    <div class="empty-state"><div class="assistant-mark"><svg viewBox="0 0 32 32" fill="none"><path d="M16 3.5 27 9.75v12.5L16 28.5 5 22.25V9.75L16 3.5Z" stroke="currentColor" stroke-width="1.5"/><path d="m11 20 5-10 5 10m-7.5-4h5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg></div><h1>¿En qué te puedo ayudar?</h1><p>Preguntá lo que necesites. FedericoAI te acompaña en tu trabajo.</p></div>
    <div class="suggestion-row" id="suggestionRow"><span class="suggestion-label">PARA EMPEZAR</span><button class="suggestion" data-prompt="¿Qué tareas podés ayudarme a resolver?">✳ <span>¿Qué podés hacer?</span></button><button class="suggestion" data-prompt="Mostrame un resumen de actividad">◫ <span>Ver actividad reciente</span></button></div>`;
  chatContent.querySelectorAll(".suggestion").forEach((button) => {
    button.addEventListener("click", () => sendMessage(button.dataset.prompt));
  });
  input.focus();
  closeSidebar();
});

function closeSidebar() {
  sidebar.classList.remove("open");
  backdrop.classList.remove("visible");
}

document.querySelector("#openSidebar").addEventListener("click", () => {
  sidebar.classList.add("open");
  backdrop.classList.add("visible");
});
document.querySelector("#closeSidebar").addEventListener("click", closeSidebar);
backdrop.addEventListener("click", closeSidebar);

document.querySelectorAll(".conversation").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".conversation").forEach((item) => item.classList.remove("selected"));
    button.classList.add("selected");
    showToast("Las conversaciones se conectarán al backend.");
    closeSidebar();
  });
});

refreshOllamaStatus();

chatContent.addEventListener("click", async (event) => {
  const button = event.target.closest(".tool-button[aria-label^='Copiar']");
  if (button) {
    const text = button.closest(".message-body")?.querySelector(".assistant-copy")?.innerText;
    if (!text) {
      showToast("Todavía no hay una respuesta para copiar.");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      showToast("Respuesta copiada.");
    } catch {
      showToast("No se pudo acceder al portapapeles.");
    }
  }
});
