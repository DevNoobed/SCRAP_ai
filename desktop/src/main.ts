import { invoke } from "@tauri-apps/api/core"
import { listen } from "@tauri-apps/api/event"
import "./styles.css"

type Activity = { kind: string; message: string; tool?: string | null; status: string }
type ChatMessage = { role: "user" | "assistant"; content: string; activities?: Activity[]; pending?: boolean }
type Conversation = { id: number; title: string; messages: ChatMessage[] }

const app = document.querySelector<HTMLDivElement>("#app")
if (!app) throw new Error("SCRAP could not find its application root.")

let conversations: Conversation[] = [{ id: 1, title: "New chat", messages: [] }]
let activeConversationId = 1
let nextConversationId = 2
let selectedProject = ""
let selectedModel = ""
let availableModels: string[] = []
let modelLoadError = ""
let busy = false
let runningMessage: ChatMessage | null = null
let serverUrl = localStorage.getItem("scrap.serverUrl") || "http://192.168.0.147:8000"
let serverToken = localStorage.getItem("scrap.serverToken") || ""

const activityListener = listen<Activity>("scrap-agent-activity", event => {
  if (!runningMessage) return
  runningMessage.activities = runningMessage.activities || []
  runningMessage.activities.push(event.payload)
  render()
void refreshInstalledModels().catch(() => {})
})

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, character => {
    const entities: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }
    return entities[character]
  })
}

function activeConversation(): Conversation {
  return conversations.find(chat => chat.id === activeConversationId) || conversations[0]
}

function renderSidebar(): string {
  const projectName = selectedProject ? selectedProject.split(/[\\/]/).filter(Boolean).pop() || selectedProject : ""
  let chats = conversations.filter(chat => chat.id !== activeConversationId).map(chat =>
    '<button class="sidebar-item chat-item" data-chat-id="' + chat.id + '"><span class="item-title">' + escapeHtml(chat.title) + '</span></button>'
  ).join("")
  if (!chats) chats = '<div class="empty-sidebar">Your other chats will appear here.</div>'

  return '<aside class="sidebar">' +
    '<div class="brand">SCRAP</div>' +
    '<button class="new-chat" id="new-chat" ' + (busy ? "disabled" : "") + '><span>＋</span> New Chat</button>' +
    '<section class="sidebar-section"><div class="section-title">Projects</div>' +
    '<button class="sidebar-item project-item" id="choose-project" ' + (busy ? "disabled" : "") + '>' +
    '<span class="item-title">' + (projectName ? escapeHtml(projectName) : "Add a project") + '</span>' +
    '<span class="item-subtitle">' + (selectedProject ? escapeHtml(selectedProject) : "Choose a folder to get started") + '</span></button></section>' +
    '<section class="sidebar-section other-chats"><div class="section-title">Other Chats</div>' + chats + '</section>' +
    '<div class="sidebar-bottom"><button class="settings-button" id="settings-button">Server Settings</button>' +
    '<div class="sidebar-version">SCRAP 0.6.1 · LOCAL AGENT</div></div></aside>'
}

function renderActivity(activities: Activity[] = []): string {
  if (!activities.length) return ""
  const rows = activities.map(activity => {
    const mark = activity.status === "success" ? "✓" : activity.status === "error" ? "×" : activity.status === "warning" ? "!" : "·"
    return '<div class="activity-row ' + escapeHtml(activity.status) + '"><span class="activity-mark">' + mark + '</span><span>' + escapeHtml(activity.message) + '</span></div>'
  }).join("")
  return '<details class="agent-activity" open><summary>Agent activity · ' + activities.length + ' steps</summary><div class="activity-list">' + rows + '</div></details>'
}

function renderMessages(): string {
  const messages = activeConversation().messages
  if (!messages.length) {
    return '<div class="empty-state"><div class="empty-brand">SCRAP</div><div class="empty-title">What are we building?</div>' +
      '<div class="empty-description">Choose a project. SCRAP can inspect files, edit code and run supported checks.</div></div>'
  }
  return messages.map(message => {
    if (message.role === "user") return '<div class="message-row user-row"><div class="user-message">' + escapeHtml(message.content) + '</div></div>'
    return '<div class="assistant-message"><div class="assistant-name">SCRAP ' + (message.pending ? '<span class="working-label">working…</span>' : "") + '</div>' +
      renderActivity(message.activities) + '<div class="assistant-content">' + escapeHtml(message.content) + '</div></div>'
  }).join("")
}

function render(): void {
  const projectName = selectedProject ? selectedProject.split(/[\\/]/).filter(Boolean).pop() || "" : "New Chat"
  const options = availableModels.length
    ? availableModels.map(model => '<option value="' + escapeHtml(model) + '" ' + (selectedModel === model ? "selected" : "") + '>' + escapeHtml(model) + '</option>').join("")
    : '<option value="">No installed models found</option>'
  app!.innerHTML = '<div class="app-shell">' + renderSidebar() +
    '<main class="main-panel"><header class="topbar"><div class="project-context">' + escapeHtml(projectName) + '</div>' +
    '<div class="topbar-status"><span class="status-dot"></span> ' + (busy ? "Agent running" : "Connected locally") + '</div></header>' +
    '<section class="conversation" id="conversation"><div class="message-list">' + renderMessages() + '</div></section>' +
    '<footer class="composer-area"><div class="composer"><textarea id="prompt-input" rows="1" placeholder="Ask SCRAP to inspect or build something…" aria-label="Message SCRAP" ' + (busy ? "disabled" : "") + '></textarea>' +
    '<div class="composer-actions"><select id="model-picker" aria-label="Select model" ' + (busy ? "disabled" : "") + '>' + options + '</select>' +
    '<button class="send-button" id="send-button" aria-label="Send message" ' + (busy ? "disabled" : "") + '>' + (busy ? "…" : "↑") + '</button></div></div>' +
    '<div class="composer-note">' + (modelLoadError ? escapeHtml(modelLoadError) : availableModels.length ? "Installed Ollama models · " + availableModels.length : "Connecting to Ollama and loading installed models…") + ' · ' + (selectedProject ? "Project files stay on your machine. Terminal commands are restricted to supported checks." : "Choose a project folder to enable coding tools.") + '</div></footer></main></div>'

  bindEvents()
  const conversation = document.querySelector("#conversation")
  conversation?.scrollTo({ top: conversation.scrollHeight })
  const input = document.querySelector<HTMLTextAreaElement>("#prompt-input")
  input?.addEventListener("input", () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 180) + "px" })
  input?.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); sendMessage() }
  })
}

function bindEvents(): void {
  document.querySelector("#new-chat")?.addEventListener("click", () => {
    const chat = { id: nextConversationId++, title: "New chat", messages: [] as ChatMessage[] }
    conversations.unshift(chat)
    activeConversationId = chat.id
    render()
  })

  document.querySelector("#choose-project")?.addEventListener("click", async () => {
    try {
      const folder = await invoke<string | null>("select_project_folder")
      if (folder) { selectedProject = folder; render() }
    } catch (error) { window.alert("Could not select project folder: " + String(error)) }
  })

  document.querySelectorAll<HTMLButtonElement>("[data-chat-id]").forEach(button => {
    button.addEventListener("click", () => { activeConversationId = Number(button.dataset.chatId); render() })
  })
  document.querySelector("#send-button")?.addEventListener("click", sendMessage)
  document.querySelector("#model-picker")?.addEventListener("change", event => { selectedModel = (event.target as HTMLSelectElement).value })
  document.querySelector("#settings-button")?.addEventListener("click", configureServer)
}

async function configureServer(): Promise<void> {
  const nextUrl = window.prompt("SCRAP Server URL", serverUrl)
  if (nextUrl === null || !nextUrl.trim()) return
  const nextToken = window.prompt("SCRAP Server token (leave empty if not configured)", serverToken)
  if (nextToken === null) return
  serverUrl = nextUrl.trim().replace(/\/+$/, "")
  serverToken = nextToken.trim()
  localStorage.setItem("scrap.serverUrl", serverUrl)
  localStorage.setItem("scrap.serverToken", serverToken)
  try {
    await refreshInstalledModels()
  } catch (error) { window.alert("Saved server settings, but model discovery failed: " + String(error)) }
}

async function refreshInstalledModels(): Promise<void> {
  try {
    const result = await invoke<{ models: Array<{ name: string }> }>("get_server_models", { serverUrl, token: serverToken })
    availableModels = result.models.map(model => model.name).filter(Boolean)
    modelLoadError = availableModels.length ? "" : "Ollama is reachable, but no models are installed."
    if (!availableModels.includes(selectedModel)) selectedModel = availableModels[0] || ""
  } catch (error) {
    availableModels = []
    selectedModel = ""
    modelLoadError = "Could not load installed models: " + String(error)
    throw error
  } finally {
    render()
  }
}

async function sendMessage(): Promise<void> {
  if (busy) return
  const input = document.querySelector<HTMLTextAreaElement>("#prompt-input")
  const content = input?.value.trim()
  if (!content || !input) return
  if (!selectedProject) { window.alert("Choose a project folder first so SCRAP knows which files it is allowed to access."); return }

  const chat = activeConversation()
  chat.messages.push({ role: "user", content })
  if (chat.title === "New chat") chat.title = content.length > 28 ? content.slice(0, 28) + "…" : content
  const assistantMessage: ChatMessage = { role: "assistant", content: "", activities: [], pending: true }
  chat.messages.push(assistantMessage)
  runningMessage = assistantMessage
  busy = true
  render()

  try {
    await activityListener
    const history = chat.messages.filter(message => message !== assistantMessage).map(message => ({ role: message.role, content: message.content }))
    const result = await invoke<{ content: string }>("send_message", {
      serverUrl, token: serverToken, model: selectedModel, projectPath: selectedProject, messages: history
    })
    assistantMessage.content = result.content || "The model returned an empty response."
  } catch (error) {
    assistantMessage.content = "I couldn't complete that request: " + String(error)
  } finally {
    assistantMessage.pending = false
    runningMessage = null
    busy = false
    render()
  }
}

render()
