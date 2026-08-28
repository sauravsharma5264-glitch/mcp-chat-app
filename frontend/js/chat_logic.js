/**
 * Frontend Chat Logic
 * Coordinates asynchronous fetch communication with FastAPI backend,
 * manages conversation state, renders user & AI messages, and displays MCP tool calls.
 */

const API_BASE_URL = "http://127.0.0.1:8000";

// State
let conversationHistory = [];
let isProcessing = false;

// DOM Elements
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const sendButton = document.getElementById("sendButton");
const messagesContainer = document.getElementById("messagesContainer");
const chatScrollArea = document.getElementById("chatScrollArea");
const welcomeBanner = document.getElementById("welcomeBanner");
const loadingIndicator = document.getElementById("loadingIndicator");
const loadingStatusText = document.getElementById("loadingStatusText");
const clearChatBtn = document.getElementById("clearChatBtn");
const viewToolsBtn = document.getElementById("viewToolsBtn");
const toolsModal = document.getElementById("toolsModal");
const closeToolsModal = document.getElementById("closeToolsModal");
const toolsListContainer = document.getElementById("toolsListContainer");
const statusDot = document.getElementById("statusDot");
const statusPing = document.getElementById("statusPing");
const statusText = document.getElementById("statusText");

// Initialize
document.addEventListener("DOMContentLoaded", () => {
  setupEventListeners();
  checkBackendHealth();
  // Periodically check health every 15s
  setInterval(checkBackendHealth, 15000);
});

function setupEventListeners() {
  // Input adjustments
  messageInput.addEventListener("input", handleInputChange);
  messageInput.addEventListener("keydown", handleKeyDown);

  // Form submit
  chatForm.addEventListener("submit", handleFormSubmit);

  // Clear chat
  clearChatBtn.addEventListener("click", clearConversation);

  // Quick Prompt Chips
  document.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const prompt = btn.getAttribute("data-prompt");
      if (prompt) {
        messageInput.value = prompt;
        handleInputChange();
        submitMessage(prompt);
      }
    });
  });

  // Tools Modal
  viewToolsBtn.addEventListener("click", openToolsModal);
  closeToolsModal.addEventListener("click", () => toolsModal.classList.add("hidden"));
  toolsModal.addEventListener("click", (e) => {
    if (e.target === toolsModal) toolsModal.classList.add("hidden");
  });
}

function handleInputChange() {
  // Auto grow textarea height
  messageInput.style.height = "auto";
  messageInput.style.height = Math.min(messageInput.scrollHeight, 140) + "px";

  // Enable/disable send button
  sendButton.disabled = isProcessing || !messageInput.value.trim();
}

function handleKeyDown(e) {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    if (!sendButton.disabled && !isProcessing) {
      handleFormSubmit(e);
    }
  }
}

async function handleFormSubmit(e) {
  if (e) e.preventDefault();
  const text = messageInput.value.trim();
  if (!text || isProcessing) return;

  messageInput.value = "";
  messageInput.style.height = "auto";
  sendButton.disabled = true;

  await submitMessage(text);
}

/**
 * Main function to submit user message and process response from backend
 */
async function submitMessage(userText) {
  if (isProcessing) return;
  isProcessing = true;

  // Hide welcome banner on first message
  if (welcomeBanner) {
    welcomeBanner.classList.add("hidden");
  }

  // 1. Render User Message
  appendUserMessage(userText);
  conversationHistory.push({ role: "user", content: userText });

  // 2. Show Loading State
  showLoading(true, "Consulting MCP Agent & checking tools...");
  scrollToBottom();

  try {
    const response = await fetch(`${API_BASE_URL}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        message: userText,
        history: conversationHistory.slice(-10), // Send last 10 messages for context
      }),
    });

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || `Server returned HTTP ${response.status}`);
    }

    const data = await response.json();

    // 3. Render Assistant Message with any tools used
    appendAssistantMessage(data.reply, data.tools_used, data.provider);
    conversationHistory.push({ role: "assistant", content: data.reply });

  } catch (error) {
    console.error("Chat API Error:", error);
    appendErrorMessage(
      `Could not communicate with the backend at ${API_BASE_URL}. Please ensure FastAPI is running.\n\n` +
      `**Error details:** ${error.message}`
    );
  } finally {
    showLoading(false);
    isProcessing = false;
    handleInputChange();
    scrollToBottom();
  }
}

/**
 * Render User Message Bubble (Right-aligned)
 */
function appendUserMessage(text) {
  const wrapper = document.createElement("div");
  wrapper.className = "flex justify-end items-start space-x-3 message-appear";

  const bubble = document.createElement("div");
  bubble.className = "bg-gradient-to-r from-indigo-600 to-indigo-700 text-white px-4 py-3 rounded-2xl rounded-tr-none max-w-[85%] sm:max-w-[75%] shadow-lg shadow-indigo-500/10 text-sm whitespace-pre-wrap leading-relaxed";
  bubble.textContent = text;

  const avatar = document.createElement("div");
  avatar.className = "w-8 h-8 rounded-lg bg-indigo-500 flex items-center justify-center text-white text-xs font-bold flex-shrink-0 shadow-md";
  avatar.innerHTML = '<i class="fa-solid fa-user"></i>';

  wrapper.appendChild(bubble);
  wrapper.appendChild(avatar);
  messagesContainer.appendChild(wrapper);
}

/**
 * Render Assistant Message Bubble (Left-aligned) with Tool Execution Badges
 */
function appendAssistantMessage(replyText, toolsUsed = [], provider = "MCP Agent") {
  const wrapper = document.createElement("div");
  wrapper.className = "flex items-start space-x-3 message-appear";

  const avatar = document.createElement("div");
  avatar.className = "w-8 h-8 rounded-lg bg-gradient-to-tr from-indigo-600 to-cyan-500 flex items-center justify-center text-white text-xs flex-shrink-0 shadow-md mt-1";
  avatar.innerHTML = '<i class="fa-solid fa-robot"></i>';

  const card = document.createElement("div");
  card.className = "bg-slate-900 border border-slate-800 rounded-2xl rounded-tl-none p-4 max-w-[90%] sm:max-w-[85%] shadow-xl space-y-3";

  // Header with provider info
  const header = document.createElement("div");
  header.className = "flex items-center justify-between text-[11px] text-slate-400 border-b border-slate-800/80 pb-2";
  header.innerHTML = `
    <span class="font-semibold text-indigo-300 flex items-center gap-1.5">
      <i class="fa-solid fa-microchip"></i> ${escapeHtml(provider)}
    </span>
    <span class="text-slate-500 font-mono">${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
  `;
  card.appendChild(header);

  // Render MCP Tool Execution Badges if tools were invoked
  if (toolsUsed && toolsUsed.length > 0) {
    const toolsContainer = document.createElement("div");
    toolsContainer.className = "space-y-2";

    toolsUsed.forEach((tool) => {
      const toolBox = document.createElement("details");
      toolBox.className = "tool-badge-details group bg-slate-950/80 border border-indigo-900/40 rounded-xl overflow-hidden text-xs";

      const summary = document.createElement("summary");
      summary.className = "p-2.5 px-3 cursor-pointer flex items-center justify-between hover:bg-indigo-950/20 transition select-none";
      summary.innerHTML = `
        <div class="flex items-center space-x-2">
          <span class="px-2 py-0.5 rounded-md bg-indigo-500/20 text-indigo-300 font-mono font-bold text-[10px] border border-indigo-500/30 flex items-center gap-1">
            <i class="fa-solid fa-bolt text-amber-400"></i> MCP TOOL
          </span>
          <span class="font-semibold text-slate-200 font-mono">${escapeHtml(tool.name)}</span>
        </div>
        <div class="flex items-center space-x-1 text-slate-400 group-open:rotate-180 transition-transform duration-200">
          <i class="fa-solid fa-chevron-down text-[10px]"></i>
        </div>
      `;

      const detailsBody = document.createElement("div");
      detailsBody.className = "p-3 border-t border-slate-800 bg-slate-950 space-y-2 text-[11px]";
      
      let argsPretty = "";
      try {
        argsPretty = JSON.stringify(tool.arguments, null, 2);
      } catch {
        argsPretty = String(tool.arguments);
      }

      detailsBody.innerHTML = `
        <div>
          <span class="text-slate-400 font-semibold block mb-0.5">Parameters:</span>
          <pre class="bg-slate-900 p-2 rounded border border-slate-800 text-cyan-300 font-mono text-[10px] overflow-x-auto">${escapeHtml(argsPretty)}</pre>
        </div>
        ${tool.result_preview ? `
        <div>
          <span class="text-slate-400 font-semibold block mb-0.5">Result Sample:</span>
          <pre class="bg-slate-900 p-2 rounded border border-slate-800 text-emerald-300 font-mono text-[10px] overflow-x-auto">${escapeHtml(tool.result_preview)}</pre>
        </div>` : ''}
      `;

      toolBox.appendChild(summary);
      toolBox.appendChild(detailsBody);
      toolsContainer.appendChild(toolBox);
    });

    card.appendChild(toolsContainer);
  }

  // Markdown content
  const content = document.createElement("div");
  content.className = "prose-content";
  
  if (typeof marked !== "undefined") {
    // Parse with Marked.js
    content.innerHTML = marked.parse(replyText);
  } else {
    content.textContent = replyText;
  }
  card.appendChild(content);

  wrapper.appendChild(avatar);
  wrapper.appendChild(card);
  messagesContainer.appendChild(wrapper);
}

/**
 * Render Error Message
 */
function appendErrorMessage(text) {
  const wrapper = document.createElement("div");
  wrapper.className = "flex items-start space-x-3 message-appear";

  const avatar = document.createElement("div");
  avatar.className = "w-8 h-8 rounded-lg bg-rose-950 border border-rose-800 text-rose-400 flex items-center justify-center text-xs flex-shrink-0 mt-1";
  avatar.innerHTML = '<i class="fa-solid fa-triangle-exclamation"></i>';

  const card = document.createElement("div");
  card.className = "bg-rose-950/30 border border-rose-900/60 rounded-2xl rounded-tl-none p-4 max-w-[85%] text-rose-200 text-xs leading-relaxed space-y-2";
  
  if (typeof marked !== "undefined") {
    card.innerHTML = marked.parse(text);
  } else {
    card.textContent = text;
  }

  wrapper.appendChild(avatar);
  wrapper.appendChild(card);
  messagesContainer.appendChild(wrapper);
}

/**
 * Loading indicator control
 */
function showLoading(show, status = "Processing...") {
  if (show) {
    loadingStatusText.textContent = status;
    loadingIndicator.classList.remove("hidden");
  } else {
    loadingIndicator.classList.add("hidden");
  }
}

/**
 * Auto-scroll to bottom of chat
 */
function scrollToBottom() {
  chatScrollArea.scrollTop = chatScrollArea.scrollHeight;
}

/**
 * Clear chat history
 */
function clearConversation() {
  if (confirm("Are you sure you want to clear this conversation?")) {
    conversationHistory = [];
    messagesContainer.innerHTML = "";
    if (welcomeBanner) {
      welcomeBanner.classList.remove("hidden");
    }
  }
}

/**
 * Check backend health & update status badge
 */
async function checkBackendHealth() {
  try {
    const res = await fetch(`${API_BASE_URL}/api/health`, { method: "GET" });
    if (res.ok) {
      const data = await res.json();
      statusDot.className = "relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500";
      statusPing.className = "animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75";
      statusText.textContent = data.mcp_connected ? "MCP Online" : "MCP Connected";
      statusText.className = "text-emerald-300 font-medium";
    } else {
      throw new Error();
    }
  } catch {
    statusDot.className = "relative inline-flex rounded-full h-2.5 w-2.5 bg-amber-500";
    statusPing.className = "hidden";
    statusText.textContent = "Backend Offline";
    statusText.className = "text-amber-400 font-medium";
  }
}

/**
 * Fetch and display registered tools in modal
 */
async function openToolsModal() {
  toolsModal.classList.remove("hidden");
  toolsListContainer.innerHTML = '<div class="text-center py-4 text-slate-400"><i class="fa-solid fa-spinner animate-spin mr-2"></i> Loading tools...</div>';

  try {
    const res = await fetch(`${API_BASE_URL}/api/tools`);
    if (!res.ok) throw new Error("Failed to fetch tools");
    const data = await res.json();

    if (!data.tools || data.tools.length === 0) {
      toolsListContainer.innerHTML = '<div class="text-slate-400 text-center py-4">No MCP tools currently registered.</div>';
      return;
    }

    toolsListContainer.innerHTML = data.tools.map((t) => {
      const fn = t.function || t;
      const params = fn.parameters ? JSON.stringify(fn.parameters.properties || {}, null, 2) : "None";
      return `
        <div class="p-3 bg-slate-950 rounded-xl border border-slate-800 space-y-1.5">
          <div class="flex items-center justify-between">
            <span class="font-mono font-bold text-indigo-400">${escapeHtml(fn.name)}</span>
            <span class="px-2 py-0.5 bg-indigo-500/20 text-indigo-300 text-[10px] rounded border border-indigo-500/30">MCP Tool</span>
          </div>
          <p class="text-slate-300 text-xs">${escapeHtml(fn.description || "No description provided.")}</p>
          <details class="text-[11px] text-slate-500 mt-1">
            <summary class="cursor-pointer hover:text-slate-400">Schema</summary>
            <pre class="bg-slate-900 p-2 rounded mt-1 text-cyan-300 font-mono text-[10px] overflow-x-auto">${escapeHtml(params)}</pre>
          </details>
        </div>
      `;
    }).join("");

  } catch (err) {
    toolsListContainer.innerHTML = `<div class="text-rose-400 text-center py-4">Error loading MCP tools: ${err.message}</div>`;
  }
}

function escapeHtml(str) {
  if (typeof str !== "string") return str;
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
