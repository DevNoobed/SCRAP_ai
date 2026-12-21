import sys
import os
import re
import html
import json
import uuid
import tempfile
import subprocess
import requests
import markdown
import shutil
import time
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QEvent, QThread, Signal, QSettings, QTimer, QStandardPaths
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QListWidget, QListWidgetItem, QFrame,
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QMessageBox,
    QFileDialog, QSizePolicy
)
from local_agent import LocalAgentWorker

BG = "#20201f"
SIDEBAR = "#191918"
PANEL = "#292927"
PANEL_HOVER = "#32322f"
BORDER = "#383835"
TEXT = "#f3f2ed"
MUTED = "#99978f"
ACCENT = "#d97757"
APP_VERSION = "0.5.1"
GITHUB_REPO = "DevNoobed/SCRAP_ai"


def version_tuple(value):
    return tuple(int(part) for part in re.findall(r"\d+", value))


class UpdateCheckWorker(QThread):
    update_available = Signal(str, str)

    def run(self):
        try:
            response = requests.get(
                f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                headers={"Accept": "application/vnd.github+json"}, timeout=8
            )
            response.raise_for_status()
            release = response.json()
            latest = release.get("tag_name", "").lstrip("v")
            if latest and version_tuple(latest) > version_tuple(APP_VERSION):
                installer = next((item.get("browser_download_url") for item in release.get("assets", [])
                                  if item.get("name", "").lower().endswith(".exe")
                                  and item.get("name", "").startswith("SCRAP-Setup-")), None)
                if installer:
                    self.update_available.emit(latest, installer)
        except Exception:
            pass


class UpdateDownloadWorker(QThread):
    downloaded = Signal(str)
    failed = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        try:
            response = requests.get(self.url, stream=True, timeout=60)
            response.raise_for_status()
            handle = tempfile.NamedTemporaryFile(prefix="SCRAP-update-", suffix=".exe", delete=False)
            with handle:
                for chunk in response.iter_content(chunk_size=1024 * 128):
                    if chunk:
                        handle.write(chunk)
            self.downloaded.emit(handle.name)
        except Exception as error:
            self.failed.emit(str(error))


class ChatWorker(QThread):
    completed = Signal(str, list)
    failed = Signal(str)
    token_received = Signal(str)

    def __init__(self, server_url, token, model, history, prompt):
        super().__init__()
        self.server_url = server_url.rstrip("/")
        self.token = token
        self.model = model
        self.history = list(history)
        self.prompt = prompt
        self.thinking_level = "Medium"

    def run(self):
        try:
            messages = [
                {"role": "system", "content": (
                    "You are SCRAP, a helpful general-purpose AI assistant. "
                    "This is normal Chat mode, not a coding-agent task. "
                    "Answer questions conversationally. Do not claim to inspect or edit local files. "
                    "If the user wants project files changed, tell them to switch to Code mode. "
                    f"Thinking level: {self.thinking_level}. "
                    "Use concise planning for Low, balanced analysis for Medium, and more careful "
                    "comparison of alternatives and verification for High."
                )}
            ]
            messages.extend(self.history[-24:])
            messages.append({"role": "user", "content": self.prompt})
            headers = {"X-SCRAP-Token": self.token} if self.token else {}
            response = requests.post(
                f"{self.server_url}/v1/ollama/chat",
                json={"model": self.model, "messages": messages, "stream": True,
                      "options": {"temperature": 0.6}},
                headers=headers, timeout=(10, 600), stream=True
            )
            response.raise_for_status()
            reply = ""
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                packet = json.loads(line)
                token = (packet.get("message") or {}).get("content", "")
                if token:
                    reply += token
                    self.token_received.emit(token)
                if packet.get("done"):
                    break
            response.close()
            reply = reply.strip()
            if not reply:
                raise RuntimeError("The model returned an empty response.")
            self.completed.emit(reply, messages[1:] + [{"role": "assistant", "content": reply}])
        except Exception as error:
            detail = error.response.text if isinstance(error, requests.RequestException) and error.response is not None else str(error)
            self.failed.emit(detail)


class ServerSettings(QDialog):
    def __init__(self, base_url, token, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SCRAP · Server connection")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.url = QLineEdit(base_url)
        self.url.setPlaceholderText("http://192.168.0.147:8000")
        self.token = QLineEdit(token)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("Your SCRAP server token")
        form.addRow("Server address", self.url)
        form.addRow("Access token", self.token)
        note = QLabel("Your PC runs the project tools. This server provides Ollama model responses.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{MUTED};font-size:11px")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)


class ChangeReviewDialog(QDialog):
    def __init__(self, changes, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SCRAP · Review changes")
        self.resize(900, 650)
        layout = QVBoxLayout(self)
        heading = QLabel(f"Review {len(changes)} proposed file change(s)")
        heading.setStyleSheet("font-size:16px;font-weight:600")
        note = QLabel("Review the proposed edits. Your original project stays untouched until you apply them.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{MUTED}")
        self.diff_view = QTextEdit()
        self.diff_view.setReadOnly(True)
        self.diff_view.setLineWrapMode(QTextEdit.NoWrap)
        self.diff_view.setPlainText("\n\n".join(change["diff"] for change in changes))
        self.diff_view.setStyleSheet(f"background:{PANEL};border:1px solid {BORDER};padding:12px;font-family:Consolas,monospace;font-size:11px")
        buttons = QDialogButtonBox()
        apply_button = buttons.addButton("Apply changes", QDialogButtonBox.AcceptRole)
        discard_button = buttons.addButton("Discard", QDialogButtonBox.DestructiveRole)
        apply_button.clicked.connect(self.accept)
        discard_button.clicked.connect(self.reject)
        layout.addWidget(heading)
        layout.addWidget(note)
        layout.addWidget(self.diff_view, 1)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("SCRAP", "Desktop")
        self.server_url = self.settings.value("server_url", "http://localhost:8000")
        self.server_token = self.settings.value("server_token", "")
        self.model = self.settings.value("model", "qwen2.5-coder:1.5b")
        self.thinking_level = self.settings.value("thinking_level", "Medium")
        self.agent_step_limit = int(self.settings.value("agent_step_limit", 24))
        self.project_path = self.settings.value("project_path", "")
        self.mode = self.settings.value("mode", "chat")
        self.worker = None
        self.request_busy = False
        self.request_started_at = 0
        self.busy_timer = QTimer(self)
        self.busy_timer.setInterval(1000)
        self.busy_timer.timeout.connect(self.update_busy_status)
        self.shimmer_timer = QTimer(self)
        self.shimmer_timer.setInterval(520)
        self.shimmer_phase = False
        self.shimmer_timer.timeout.connect(self.animate_activity)
        self.update_worker = None
        self.download_worker = None
        self.conversations = {}
        app_data = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        app_data.mkdir(parents=True, exist_ok=True)
        self.history_file = app_data / "conversations.json"
        self.load_conversations()
        self.active_chat_id = None
        self.setWindowTitle("SCRAP")
        self.resize(1320, 860)
        self.setMinimumSize(980, 680)
        self.build_ui()
        self.refresh_history_list()
        self.set_mode(self.mode)
        self.check_server()
        QTimer.singleShot(1800, self.check_for_updates)
        if self.conversations:
            latest = max(self.conversations.items(), key=lambda pair: pair[1].get("updated", ""))[0]
            for index in range(self.history_list.count()):
                item = self.history_list.item(index)
                if item.data(Qt.UserRole) == latest:
                    self.open_conversation(item)
                    break
        else:
            self.new_chat()

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setFixedWidth(258)
        sidebar.setStyleSheet(f"background:{SIDEBAR};border-right:1px solid {BORDER}")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 18, 14, 14)
        side.setSpacing(8)

        brand = QHBoxLayout()
        mark = QLabel("✳")
        mark.setStyleSheet(f"color:{ACCENT};font-size:24px")
        logo = QLabel("SCRAP")
        logo.setStyleSheet("font-size:20px;font-weight:700;letter-spacing:1px")
        brand.addWidget(mark)
        brand.addWidget(logo)
        brand.addStretch()
        side.addLayout(brand)

        self.new_chat_button = QPushButton("＋   New chat")
        self.new_chat_button.setMinimumHeight(40)
        self.new_chat_button.clicked.connect(self.new_chat)
        side.addWidget(self.new_chat_button)

        self.search_history = QLineEdit()
        self.search_history.setPlaceholderText("Search conversations")
        self.search_history.textChanged.connect(self.filter_history)
        side.addWidget(self.search_history)

        side.addWidget(self.section("RECENTS"))
        self.history_list = QListWidget()
        self.history_list.setSpacing(3)
        self.history_list.itemClicked.connect(self.open_conversation)
        self.history_list.setStyleSheet(f"background:transparent;border:0;color:{TEXT};font-size:12px")
        side.addWidget(self.history_list, 1)

        side.addWidget(self.section("WORKSPACE"))
        self.workspace_input = QLineEdit(self.project_path)
        self.workspace_input.setReadOnly(True)
        self.workspace_input.setPlaceholderText("No project selected")
        self.workspace_input.setToolTip("Selected folder on this PC")
        side.addWidget(self.workspace_input)
        self.choose_project_button = QPushButton("Choose project folder…")
        self.choose_project_button.clicked.connect(self.choose_project)
        side.addWidget(self.choose_project_button)

        bottom = QHBoxLayout()
        self.connection = QLabel("Checking server…")
        self.connection.setStyleSheet(f"color:{MUTED};font-size:11px")
        bottom.addWidget(self.connection)
        bottom.addStretch()
        self.settings_button = QPushButton("⚙")
        self.settings_button.setFixedWidth(38)
        self.settings_button.setToolTip("Server settings")
        self.settings_button.clicked.connect(self.open_settings)
        bottom.addWidget(self.settings_button)
        side.addLayout(bottom)
        layout.addWidget(sidebar)

        main = QWidget()
        main.setStyleSheet(f"background:{BG};color:{TEXT}")
        body = QVBoxLayout(main)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        header = QFrame()
        header.setFixedHeight(58)
        header.setStyleSheet(f"background:{BG};border-bottom:1px solid {BORDER}")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(28, 0, 28, 0)
        self.heading = QLabel("New chat")
        self.heading.setStyleSheet("font-size:14px;font-weight:600")
        header_row.addWidget(self.heading)
        header_row.addStretch()
        self.busy_label = QLabel("")
        self.busy_label.setStyleSheet(f"color:{MUTED};font-size:11px")
        header_row.addWidget(self.busy_label)
        self.mode_label = QLabel("CHAT")
        self.mode_label.setStyleSheet(f"color:{ACCENT};font-size:10px;font-weight:700;letter-spacing:1.5px")
        header_row.addWidget(self.mode_label)
        body.addWidget(header)

        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setObjectName("chatView")
        self.chat.setFrameShape(QFrame.NoFrame)
        self.chat.document().setDefaultStyleSheet(
            "pre { background:#292927; border:1px solid #383835; border-radius:8px; padding:12px; } "
            "code { background:#292927; color:#e7b49e; font-family:Consolas,monospace; } "
            "blockquote { border-left:3px solid #d97757; padding-left:12px; color:#99978f; } "
            "a { color:#e69a7f; } table { border-collapse:collapse; } "
            "th,td { border:1px solid #383835; padding:6px 9px; }"
        )
        self.chat.setStyleSheet(f"background:{BG};border:0;padding:28px 8%;font-size:14px")
        body.addWidget(self.chat, 1)

        composer_shell = QFrame()
        composer_shell.setStyleSheet(f"background:{BG};border-top:0")
        composer_layout = QVBoxLayout(composer_shell)
        composer_layout.setContentsMargins(30, 8, 30, 20)
        composer_layout.setSpacing(8)
        self.activity_label = QLabel("")
        self.activity_label.setAlignment(Qt.AlignCenter)
        self.activity_label.setStyleSheet(f"color:{MUTED};font-size:11px;padding:3px")
        self.activity_label.hide()
        composer_layout.addWidget(self.activity_label)

        self.composer = QFrame()
        self.composer.setObjectName("composer")
        self.composer.setStyleSheet(f"QFrame#composer {{background:{PANEL};border:1px solid #444440;border-radius:16px}}")
        composer_inner = QVBoxLayout(self.composer)
        composer_inner.setContentsMargins(14, 10, 12, 10)
        composer_inner.setSpacing(8)
        self.prompt = QTextEdit()
        self.prompt.setFixedHeight(74)
        self.prompt.setPlaceholderText("Message SCRAP…")
        self.prompt.setStyleSheet("background:transparent;border:0;padding:5px;font-size:14px")
        self.prompt.installEventFilter(self)
        composer_inner.addWidget(self.prompt)

        controls = QHBoxLayout()
        self.chat_mode_button = QPushButton("Chat")
        self.code_mode_button = QPushButton("Code")
        for button in (self.chat_mode_button, self.code_mode_button):
            button.setCheckable(True)
            button.setMinimumHeight(32)
        self.chat_mode_button.clicked.connect(lambda: self.set_mode("chat"))
        self.code_mode_button.clicked.connect(lambda: self.set_mode("code"))
        controls.addWidget(self.chat_mode_button)
        controls.addWidget(self.code_mode_button)
        mode_divider = QLabel("·")
        mode_divider.setStyleSheet(f"color:{MUTED}")
        controls.addWidget(mode_divider)
        self.project_hint = QLabel("No project selected")
        self.project_hint.setStyleSheet(f"color:{MUTED};font-size:11px")
        controls.addWidget(self.project_hint)
        controls.addStretch()
        self.model_box = QComboBox()
        self.model_box.setMinimumWidth(190)
        self.model_box.setMaximumWidth(260)
        self.model_box.addItem(self.model)
        self.model_box.setToolTip("Choose the Ollama model for this conversation")
        self.model_box.currentTextChanged.connect(self.save_model)
        controls.addWidget(self.model_box)
        self.thinking_box = QComboBox()
        self.thinking_box.addItems(["Low", "Medium", "High"])
        self.thinking_box.setCurrentText(self.thinking_level)
        self.thinking_box.setToolTip("Choose how much planning and verification SCRAP should do")
        self.thinking_box.currentTextChanged.connect(self.save_thinking)
        controls.addWidget(self.thinking_box)
        self.step_limit_box = QComboBox()
        self.step_limit_box.addItems(["8", "16", "24", "32", "48", "64"])
        self.step_limit_box.setCurrentText(str(self.agent_step_limit))
        self.step_limit_box.setToolTip("Maximum agent iterations for each Code mode task")
        self.step_limit_box.currentTextChanged.connect(self.save_agent_step_limit)
        controls.addWidget(self.step_limit_box)
        self.send_button = QPushButton("↑")
        self.send_button.setObjectName("sendButton")
        self.send_button.setFixedSize(38, 36)
        self.send_button.setToolTip("Send message (Enter)")
        self.send_button.clicked.connect(self.send)
        controls.addWidget(self.send_button)
        composer_inner.addLayout(controls)
        composer_layout.addWidget(self.composer, 0, Qt.AlignHCenter)
        self.composer.setMaximumWidth(900)
        hint = QLabel("AI can make mistakes. In Code mode, review changes before applying them.")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(f"color:#77756f;font-size:10px")
        composer_layout.addWidget(hint)
        body.addWidget(composer_shell)
        layout.addWidget(main, 1)

        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background:{BG}; color:{TEXT}; }}
            QPushButton {{
                background:{PANEL}; color:{TEXT}; border:1px solid {BORDER};
                border-radius:9px; padding:8px 11px; text-align:left; font-size:12px;
            }}
            QPushButton:hover {{ background:{PANEL_HOVER}; border-color:#55554f; }}
            QPushButton:checked {{ background:#49352e; border-color:{ACCENT}; color:#f3c4b2; }}
            QPushButton:disabled {{ color:#77736d; background:#252523; }}
            QPushButton#sendButton {{ background:{ACCENT}; color:white; border:0; border-radius:11px; font-size:20px; font-weight:700; }}
            QPushButton#sendButton:hover {{ background:#e18464; }}
            QComboBox, QLineEdit {{
                background:{PANEL}; color:{TEXT}; border:1px solid {BORDER};
                border-radius:10px; padding:8px 10px; selection-background-color:{ACCENT};
            }}
            QTextEdit#chatView {{ background:{BG}; }}
            QComboBox:focus, QLineEdit:focus {{ border:1px solid #71675f; }}
            QComboBox::drop-down {{ border:0; width:22px; }}
            QTextEdit {{ color:{TEXT}; selection-background-color:#75503f; }}
            QListWidget {{ outline:0; }}
            QListWidget::item {{ padding:9px 10px; border-radius:7px; }}
            QListWidget::item:hover {{ background:{PANEL_HOVER}; }}
            QListWidget::item:selected {{ background:#38332f; color:{TEXT}; }}
            QScrollBar:vertical {{ background:transparent; width:7px; margin:2px; }}
            QScrollBar::handle:vertical {{ background:#55534d; border-radius:3px; min-height:24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        """)

    def section(self, value):
        label = QLabel(value)
        label.setStyleSheet(f"color:{MUTED};font-size:10px;font-weight:700;letter-spacing:1.3px;margin:12px 4px 3px")
        return label

    def load_conversations(self):
        try:
            data = json.loads(self.history_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self.conversations = data
        except (OSError, ValueError):
            self.conversations = {}

    def save_conversations(self):
        try:
            self.history_file.write_text(json.dumps(self.conversations, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as error:
            self.connection.setToolTip(f"Could not save chat history: {error}")

    def refresh_history_list(self):
        self.history_list.clear()
        ordered = sorted(self.conversations.items(), key=lambda pair: pair[1].get("updated", ""), reverse=True)
        query = self.search_history.text().strip().lower() if hasattr(self, "search_history") else ""
        for chat_id, conversation in ordered:
            title = conversation.get("title", "New chat")
            if query and query not in title.lower():
                continue
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, chat_id)
            item.setToolTip(f"{conversation.get('mode', 'chat').title()} · {conversation.get('updated', '')}")
            self.history_list.addItem(item)
            if chat_id == self.active_chat_id:
                self.history_list.setCurrentItem(item)

    def new_chat(self):
        if self.request_busy:
            return
        self.save_active_conversation()
        chat_id = str(uuid.uuid4())
        self.conversations[chat_id] = {
            "title": "New chat", "mode": self.mode, "model": self.model,
            "messages": [], "history": [], "updated": datetime.now().isoformat(timespec="seconds")
        }
        self.active_chat_id = chat_id
        self.heading.setText("New chat")
        self.chat.clear()
        self.show_welcome()
        self.refresh_history_list()
        self.save_conversations()
        self.prompt.setFocus()

    def save_active_conversation(self):
        if not self.active_chat_id or self.active_chat_id not in self.conversations:
            return
        conversation = self.conversations[self.active_chat_id]
        conversation["mode"] = self.mode
        conversation["model"] = self.model
        conversation["updated"] = datetime.now().isoformat(timespec="seconds")
        self.save_conversations()

    def open_conversation(self, item):
        if self.request_busy:
            return
        chat_id = item.data(Qt.UserRole)
        if chat_id == self.active_chat_id:
            return
        self.save_active_conversation()
        conversation = self.conversations.get(chat_id)
        if not conversation:
            return
        self.active_chat_id = chat_id
        self.mode = conversation.get("mode", "chat")
        self.model = conversation.get("model", self.model)
        self.history = conversation.get("chat_history" if self.mode == "chat" else "code_history", [])
        self.heading.setText(conversation.get("title", "New chat"))
        self.set_mode(self.mode, persist=False)
        self.render_messages(conversation.get("messages", []))
        if self.model_box.findText(self.model) >= 0:
            self.model_box.setCurrentText(self.model)
        self.refresh_history_list()

    def filter_history(self, _text):
        self.refresh_history_list()

    def render_messages(self, messages):
        if not messages:
            self.show_welcome()
            return
        parts = []
        for message in messages:
            speaker = message.get("role", "assistant")
            content = message.get("content", "")
            parts.append(self.message_html("YOU" if speaker == "user" else "SCRAP", content))
        self.chat.setHtml("<div style='max-width:820px;margin:0 auto'>" + "".join(parts) + "</div>")
        self.chat.moveCursor(QTextCursor.MoveOperation.End)

    def message_html(self, speaker, message):
        safe_message = html.escape(str(message))
        rendered = markdown.markdown(safe_message, extensions=["fenced_code", "tables", "sane_lists"])
        if speaker == "YOU":
            return (
                f'<table width="100%" cellspacing="0" cellpadding="0"><tr><td align="right">'
                f'<div style="display:inline-block;max-width:76%;background:#34322f;border:1px solid #45423d;'
                f'border-radius:17px;padding:12px 16px;margin:12px 0 18px;color:{TEXT};'
                f'line-height:1.7;font-size:14px">{rendered}</div></td></tr></table>'
            )
        return (
            f'<div style="max-width:780px;margin:20px auto 30px;color:{TEXT};'
            f'line-height:1.8;font-size:14px">{rendered}</div>'
        )

    def append_message(self, speaker, message):
        if self.chat.document().isEmpty():
            self.chat.setHtml("<div style='max-width:820px;margin:0 auto'></div>")
        cursor = self.chat.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertHtml(self.message_html(speaker, message))
        self.chat.setTextCursor(cursor)
        self.chat.ensureCursorVisible()

    def show_welcome(self):
        if self.mode == "code":
            title = "What should we build?"
            subtitle = "SCRAP can inspect your selected project, edit files, and run approved commands. You'll review changes before they touch your originals."
            suggestions = ["Explain how this project works", "Find bugs and suggest fixes", "Build a new feature"]
        else:
            title = "What's on your mind?"
            subtitle = "Ask questions, explore ideas, learn something new, or just think out loud."
            suggestions = ["Explain something simply", "Help me plan a project", "Brainstorm ideas with me"]
        chips = "".join(
            f'<div style="display:inline-block;background:{PANEL};border:1px solid {BORDER};border-radius:9px;padding:10px 13px;margin:5px;color:{MUTED};font-size:12px">{html.escape(item)}</div>'
            for item in suggestions
        )
        self.chat.setHtml(
            f'<div style="max-width:700px;margin:90px auto 0">'
            f'<p style="color:{ACCENT};font-size:11px;font-weight:700;letter-spacing:2px">✳ SCRAP</p>'
            f'<h1 style="font-size:34px;font-weight:600;margin:12px 0">{title}</h1>'
            f'<p style="color:{MUTED};font-size:14px;line-height:1.8;max-width:600px">{subtitle}</p>'
            f'<div style="margin-top:24px">{chips}</div></div>'
        )

    def set_mode(self, mode, persist=True):
        self.mode = mode if mode in ("chat", "code") else "chat"
        self.chat_mode_button.setChecked(self.mode == "chat")
        self.code_mode_button.setChecked(self.mode == "code")
        self.mode_label.setText("CHAT" if self.mode == "chat" else "CODE AGENT")
        self.project_hint.setText(
            Path(self.project_path).name if self.project_path else "No project selected"
        )
        self.prompt.setPlaceholderText(
            "Message SCRAP…" if self.mode == "chat"
            else "Describe what to inspect, build, change, or fix…"
        )
        if self.active_chat_id and self.active_chat_id in self.conversations and persist:
            self.conversations[self.active_chat_id]["mode"] = self.mode
            self.save_conversations()
        if self.chat.document().isEmpty() or not self.conversations.get(self.active_chat_id, {}).get("messages"):
            self.show_welcome()

    def check_for_updates(self):
        self.update_worker = UpdateCheckWorker()
        self.update_worker.update_available.connect(self.offer_update)
        self.update_worker.start()

    def offer_update(self, version, download_url):
        answer = QMessageBox.question(
            self, "SCRAP update available",
            f"SCRAP {version} is available. You are using {APP_VERSION}.\n\nInstall the update now?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if answer == QMessageBox.Yes:
            self.download_worker = UpdateDownloadWorker(download_url)
            self.download_worker.downloaded.connect(self.install_update)
            self.download_worker.failed.connect(lambda error: QMessageBox.warning(self, "Update failed", error))
            self.download_worker.start()

    def install_update(self, installer_path):
        try:
            subprocess.Popen([installer_path, "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
            QApplication.quit()
        except Exception as error:
            QMessageBox.warning(self, "Update failed", str(error))

    def headers(self):
        return {"X-SCRAP-Token": self.server_token} if self.server_token else {}

    def check_server(self):
        try:
            response = requests.get(f"{self.server_url.rstrip('/')}/v1/models", headers=self.headers(), timeout=4)
            response.raise_for_status()
            data = response.json()
            models = data.get("models", [])
            current = self.model
            self.model_box.blockSignals(True)
            self.model_box.clear()
            self.model_box.addItems(models)
            if current in models:
                self.model_box.setCurrentText(current)
            elif models:
                self.model = data.get("default") if data.get("default") in models else models[0]
                self.model_box.setCurrentText(self.model)
            self.model_box.blockSignals(False)
            self.connection.setText("● Connected")
            self.connection.setStyleSheet("color:#8fceaa;font-size:11px")
        except Exception:
            self.model_box.blockSignals(False)
            self.connection.setText("● Offline")
            self.connection.setStyleSheet("color:#e49b9b;font-size:11px")
            self.connection.setToolTip("Check your server address, token, and that Ollama is running.")

    def open_settings(self):
        dialog = ServerSettings(self.server_url, self.server_token, self)
        if dialog.exec() == QDialog.Accepted:
            self.server_url = dialog.url.text().strip().rstrip("/")
            self.server_token = dialog.token.text().strip()
            self.settings.setValue("server_url", self.server_url)
            self.settings.setValue("server_token", self.server_token)
            self.check_server()

    def choose_project(self):
        if self.request_busy:
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose a project folder", self.project_path or os.path.expanduser("~"))
        if folder:
            self.project_path = folder
            self.workspace_input.setText(folder)
            self.settings.setValue("project_path", folder)
            self.project_hint.setText(Path(folder).name)
            self.append_system_notice(f"Project selected: {folder}")

    def save_thinking(self, level):
        self.thinking_level = level
        self.settings.setValue("thinking_level", level)

    def save_agent_step_limit(self, value):
        if value.isdigit():
            self.agent_step_limit = max(1, min(64, int(value)))
            self.settings.setValue("agent_step_limit", self.agent_step_limit)

    def save_model(self, model):
        if model.strip():
            self.model = model.strip()
            self.settings.setValue("model", self.model)
            if self.active_chat_id and self.active_chat_id in self.conversations:
                self.conversations[self.active_chat_id]["model"] = self.model
                self.save_conversations()

    def append_system_notice(self, message):
        self.activity_label.setText("✳  " + message)
        self.activity_label.show()
        if not self.shimmer_timer.isActive():
            self.shimmer_timer.start()

    def animate_activity(self):
        self.shimmer_phase = not self.shimmer_phase
        color = "#c8a99d" if self.shimmer_phase else MUTED
        self.activity_label.setStyleSheet(f"color:{color};font-size:11px;padding:3px")

    def eventFilter(self, obj, event):
        if obj is self.prompt and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
                self.send()
                return True
        return super().eventFilter(obj, event)

    def send(self):
        self.stream_started = False
        prompt = self.prompt.toPlainText().strip()
        if self.request_busy or not prompt or (self.worker and self.worker.isRunning()):
            return
        if self.mode == "code" and (not self.project_path or not Path(self.project_path).is_dir()):
            QMessageBox.information(self, "Choose a project", "Select a project folder before using Code mode.")
            return
        if not self.active_chat_id:
            self.new_chat()
        conversation = self.conversations[self.active_chat_id]
        if not conversation.get("messages"):
            title = prompt[:42].strip()
            conversation["title"] = title + ("…" if len(prompt) > 42 else "")
            self.heading.setText(conversation["title"])
        self.prompt.clear()
        conversation.setdefault("messages", []).append({"role": "user", "content": prompt})
        self.append_message("YOU", prompt)
        self.set_request_busy(True)
        self.save_active_conversation()
        self.refresh_history_list()

        if self.mode == "chat":
            self.worker = ChatWorker(self.server_url, self.server_token, self.model, conversation.get("chat_history", []), prompt)
            self.worker.thinking_level = self.thinking_level
            self.worker.completed.connect(self.chat_finished)
            self.worker.token_received.connect(self.chat_token_received)
            self.worker.failed.connect(self.request_failed)
        else:
            self.append_system_notice("Inspecting your selected project and preparing a working copy…")
            self.worker = LocalAgentWorker(
                self.server_url, self.server_token, self.model,
                self.project_path, prompt, conversation.get("code_history", []),
                self.thinking_level, self.agent_step_limit
            )
            self.worker.activity.connect(self.update_activity)
            self.worker.approval_requested.connect(self.approve_command)
            self.worker.completed.connect(self.code_finished)
            self.worker.failed.connect(self.request_failed)
        self.worker.finished.connect(self.worker_thread_finished)
        try:
            self.worker.start()
        except Exception as error:
            self.request_failed(str(error))

    def chat_token_received(self, token):
        if not hasattr(self, "stream_started") or not self.stream_started:
            self.append_message("SCRAP", "")
            self.stream_started = True
        cursor = self.chat.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(token)
        self.chat.setTextCursor(cursor)
        self.chat.ensureCursorVisible()

    def chat_finished(self, reply, history):
        conversation = self.conversations[self.active_chat_id]
        conversation["chat_history"] = history
        conversation["messages"].append({"role": "assistant", "content": reply})
        if not self.stream_started:
            self.append_message("SCRAP", reply)
        self.stream_started = False
        self.finish_request()

    def update_activity(self, message):
        self.activity_label.setText("✳  " + message)
        self.activity_label.show()
        if not self.shimmer_timer.isActive():
            self.shimmer_timer.start()

    def approve_command(self, details, approval):
        ready, answer, permission_type = approval
        dialog = QMessageBox(self)
        if permission_type == "read":
            dialog.setWindowTitle("SCRAP · File access")
            dialog.setText(details)
            dialog.setInformativeText("Allowing always applies to this session only.")
            once = dialog.addButton("Allow once", QMessageBox.AcceptRole)
            always = dialog.addButton("Allow always", QMessageBox.AcceptRole)
            dialog.addButton("Deny", QMessageBox.RejectRole)
            dialog.exec()
            clicked = dialog.clickedButton()
            answer["choice"] = "once" if clicked == once else "always" if clicked == always else "deny"
        elif permission_type == "write":
            dialog.setWindowTitle("SCRAP · Edit permission")
            dialog.setText(details)
            dialog.setInformativeText("Your original files are not changed until you review and apply the proposed changes.")
            once = dialog.addButton("Allow once", QMessageBox.AcceptRole)
            always = dialog.addButton("Allow always", QMessageBox.AcceptRole)
            dialog.addButton("Deny", QMessageBox.RejectRole)
            dialog.exec()
            clicked = dialog.clickedButton()
            answer["choice"] = "once" if clicked == once else "always" if clicked == always else "deny"
        else:
            dialog.setWindowTitle("SCRAP · Command approval")
            dialog.setText(details)
            dialog.setInformativeText("This runs with your Windows account permissions. It is not a full sandbox. Only approve commands you understand.")
            once = dialog.addButton("Allow once", QMessageBox.AcceptRole)
            dialog.addButton("Deny", QMessageBox.RejectRole)
            dialog.exec()
            answer["choice"] = "once" if dialog.clickedButton() == once else "deny"
        ready.set()

    def code_finished(self, result):
        conversation = self.conversations[self.active_chat_id]
        conversation["code_history"] = result.get("history", conversation.get("code_history", []))
        reply = result.get("reply", "The agent returned an empty response.")
        conversation["messages"].append({"role": "assistant", "content": reply})
        self.append_message("SCRAP", reply)
        changes = result.get("changes", [])
        if changes:
            self.append_system_notice(f"SCRAP proposed {len(changes)} file change(s). Opening review…")
            dialog = ChangeReviewDialog(changes, self)
            if dialog.exec() == QDialog.Accepted:
                project = Path(result["project"]).resolve()
                applied = 0
                for change in changes:
                    relative = Path(change["path"])
                    target = (project / relative).resolve()
                    if target != project and project not in target.parents:
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(change["staged"], target)
                    applied += 1
                self.append_system_notice(f"Applied {applied} reviewed file change(s).")
                conversation["messages"].append({"role": "assistant", "content": f"Applied {applied} reviewed file change(s)."})
            else:
                self.append_system_notice("Changes discarded. Your original project was left untouched.")
        stage = result.get("stage")
        if stage:
            shutil.rmtree(Path(stage).parent, ignore_errors=True)
        self.finish_request()

    def set_request_busy(self, busy):
        self.request_busy = busy
        self.send_button.setEnabled(not busy)
        self.thinking_box.setEnabled(not busy)
        self.step_limit_box.setEnabled(not busy)
        self.send_button.setText("…" if busy else "↑")
        self.prompt.setEnabled(not busy)
        self.model_box.setEnabled(not busy)
        self.chat_mode_button.setEnabled(not busy)
        self.code_mode_button.setEnabled(not busy)
        self.new_chat_button.setEnabled(not busy)
        self.history_list.setEnabled(not busy)
        self.choose_project_button.setEnabled(not busy)
        self.settings_button.setEnabled(not busy)
        if busy:
            self.request_started_at = time.monotonic()
            self.busy_label.setText("SCRAP is thinking · 0s")
            self.append_system_notice("Thinking through your request…")
            self.busy_timer.start()
        else:
            self.busy_timer.stop()
            self.busy_label.clear()
            self.activity_label.clear()
            self.activity_label.hide()
            self.shimmer_timer.stop()

    def update_busy_status(self):
        if not self.request_busy:
            return
        elapsed = int(time.monotonic() - self.request_started_at)
        self.busy_label.setText(f"SCRAP is working · {elapsed // 60}m {elapsed % 60:02d}s")

    def finish_request(self):
        if not self.request_busy:
            return
        self.set_request_busy(False)
        self.save_active_conversation()
        self.refresh_history_list()

    def request_failed(self, error):
        self.append_system_notice("SCRAP could not finish this request. " + error)
        self.finish_request()

    def worker_thread_finished(self):
        if self.request_busy:
            self.append_system_notice("The background task ended without returning a result. Try again or choose a smaller model.")
            self.finish_request()

    def closeEvent(self, event):
        if self.request_busy:
            answer = QMessageBox.question(self, "SCRAP is working", "A request is still running. Close SCRAP anyway?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                event.ignore()
                return
        self.save_active_conversation()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("SCRAP")
    app.setOrganizationName("SCRAP")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
