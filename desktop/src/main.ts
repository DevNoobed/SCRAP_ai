import { invoke } from "@tauri-apps/api/core"
import "./styles.css"

type ChatMessage = {
  role: "user" | "assistant"
  content: string
}

type Conversation = {
  id: number
  title: string
  messages: ChatMessage[]
}

const app = document.querySelector<HTMLDivElement>("#app")

if (!app) {
  throw new Error("SCRAP could not find its application root.")
}

let conversations: Conversation[] = []
let activeConversationId = 1
let nextConversationId = 2
let selectedProject = ""
let selectedModel = "qwen3:4b"

conversations.push({
  id: 1,
  title: "New chat",
  messages: []
})

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, character => {
    const entities: Record<string, string> = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#039;"
    }
    return entities[character]
  })
}

function activeConversation(): Conversation {
  return conversations.find(chat => chat.id === activeConversationId) ?? conversations[0]
}

function renderSidebar(): string {
  const projectName = selectedProject
    ? selectedProject.split(/[\\/]/).filter(Boolean).at(-1) ?? selectedProject
    : ""

  return `
    <aside class="sidebar">
      <div class="brand">SCRAP</div>
      <button class="new-chat" id="new-chat"><span>＋</span> New Chat</button>

      <section class="sidebar-section">
        <div class="section-title">Projects</div>
        <button class="sidebar-item project-item" id="choose-project">
          <span class="item-title">${projectName ? escapeHtml(projectName) : "Add a project"}</span>
          <span class="item-subtitle">${selectedProject ? escapeHtml(selectedProject) : "Choose a folder to get started"}</span>
        </button>
      </section>

      <section class="sidebar-section other-chats">
        <div class="section-title">Other Chats</div>
        ${conversations
          .filter(chat => chat.id !== activeConversationId)
          .map(chat => `
            <button class="sidebar-item chat-item" data-chat-id="${chat.id}">
              <span class="item-title">${escapeHtml(chat.title)}</span>
            </button>
          `).join("")}
        ${conversations.length === 1 ? '<div class="empty-sidebar">Your other chats will appear here.</div>' : ""}
      </section>

      <div class="sidebar-bottom">
        <button class="settings-button" id="settings-button">Settings</button>
        <div class="sidebar-version">SCRAP 0.6.0 · DEVELOPMENT</div>
      </div>
    </aside>
  `
}

function renderMessages(): string {
  const messages = activeConversation().messages

  if (messages.length === 0) {
    return `
      <div class="empty-state">
        <div class="empty-brand">SCRAP</div>
        <div class="empty-title">What are we building?</div>
        <div class="empty-description">Choose a project and describe what you want to create or change.</div>
      </div>
    `
  }

  return messages.map(message => {
    if (message.role === "user") {
      return `<div class="message-row user-row"><div class="user-message">${escapeHtml(message.content)}</div></div>`
    }

    return `
      <div class="assistant-message">
        <div class="assistant-name">SCRAP</div>
        <div class="assistant-content">${escapeHtml(message.content)}</div>
      </div>
    `
  }).join("")
}

function render(): void {
  const chat = activeConversation()

  app!.innerHTML = `
    <div class="app-shell">
      ${renderSidebar()}
      <main class="main-panel">
        <header class="topbar">
          <div class="project-context">${selectedProject ? escapeHtml(selectedProject.split(/[\\/]/).filter(Boolean).at(-1) ?? "") : "New Chat"}</div>
          <div class="topbar-status"><span class="status-dot"></span> Local-first</div>
        </header>

        <section class="conversation" id="conversation">
          <div class="message-list">${renderMessages()}</div>
        </section>

        <footer class="composer-area">
          <div class="composer">
            <textarea id="prompt-input" rows="1" placeholder="Ask anything" aria-label="Message SCRAP"></textarea>
            <div class="composer-actions">
              <select id="model-picker" aria-label="Select model">
                <option value="qwen3:4b" ${selectedModel === "qwen3:4b" ? "selected" : ""}>Qwen 3:4b</option>
                <option value="qwen2.5-coder:3b" ${selectedModel === "qwen2.5-coder:3b" ? "selected" : ""}>Qwen 2.5 Coder:3b</option>
              </select>
              <button class="send-button" id="send-button" aria-label="Send message">↑</button>
            </div>
          </div>
          <div class="composer-note">SCRAP 0.6.0 is under development. Your projects stay on your machine.</div>
        </footer>
      </main>
    </div>
  `

  bindEvents()
  const conversation = document.querySelector("#conversation")
  conversation?.scrollTo({ top: conversation.scrollHeight })
  const input = document.querySelector<HTMLTextAreaElement>("#prompt-input")
  input?.addEventListener("input", () => {
    input.style.height = "auto"
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`
  })
  input?.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault()
      sendMessage()
    }
  })
}

function bindEvents(): void {
  document.querySelector("#new-chat")?.addEventListener("click", () => {
    const conversation: Conversation = {
      id: nextConversationId++,
      title: "New chat",
      messages: []
    }
    conversations.unshift(conversation)
    activeConversationId = conversation.id
    render()
  })

  document.querySelector("#choose-project")?.addEventListener("click", async () => {
    try {
      const folder = await invoke<string | null>("select_project_folder")
      if (folder) {
        selectedProject = folder
        render()
      }
    } catch (error) {
      console.error("Could not select project folder:", error)
    }
  })

  document.querySelectorAll<HTMLButtonElement>("[data-chat-id]").forEach(button => {
    button.addEventListener("click", () => {
      activeConversationId = Number(button.dataset.chatId)
      render()
    })
  })

  document.querySelector("#send-button")?.addEventListener("click", sendMessage)
  document.querySelector("#model-picker")?.addEventListener("change", event => {
    selectedModel = (event.target as HTMLSelectElement).value
  })

  document.querySelector("#settings-button")?.addEventListener("click", () => {
    window.alert("Server connection and preferences will be implemented in a later 0.6.0 milestone.")
  })
}

function sendMessage(): void {
  const input = document.querySelector<HTMLTextAreaElement>("#prompt-input")
  const content = input?.value.trim()

  if (!content || !input) return

  const chat = activeConversation()
  chat.messages.push({ role: "user", content })
  if (chat.title === "New chat") {
    chat.title = content.length > 28 ? `${content.slice(0, 28)}…` : content
  }

  chat.messages.push({
    role: "assistant",
    content: "The new SCRAP agent engine is not connected yet. This is the 0.6.0 interface foundation."
  })

  render()
}

render()