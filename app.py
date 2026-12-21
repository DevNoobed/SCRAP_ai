import sys
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QFileDialog, QListWidget, QListWidgetItem,
    QFrame, QMessageBox, QComboBox, QDialog, QDialogButtonBox
)
from agent import ScrapAgent

APP_NAME = "SCRAP"
BG = "#111113"
PANEL = "#19191d"
PANEL_ALT = "#202025"
BORDER = "#2c2c32"
TEXT = "#eeeeef"
MUTED = "#92929c"
ACCENT = "#b8a2ff"


class ApprovalDialog(QDialog):
    def __init__(self, command, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SCRAP wants to run a command")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        title = QLabel("Allow terminal command?")
        title.setStyleSheet("font-size: 17px; font-weight: 650;")
        detail = QLabel("Review this command before SCRAP runs it in your selected workspace.")
        detail.setStyleSheet(f"color: {MUTED};")
        code = QLabel(command)
        code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        code.setWordWrap(True)
        code.setStyleSheet(f"background: {BG}; border: 1px solid {BORDER}; padding: 12px; border-radius: 8px;")
        layout.addWidget(title)
        layout.addWidget(detail)
        layout.addWidget(code)
        buttons = QDialogButtonBox(QDialogButtonBox.Yes | QDialogButtonBox.No)
        buttons.button(QDialogButtonBox.Yes).setText("Run command")
        buttons.button(QDialogButtonBox.No).setText("Cancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AgentWorker(QThread):
    answer = Signal(str)
    activity = Signal(str)
    approval = Signal(str, object)
    failed = Signal(str)

    def __init__(self, agent, prompt):
        super().__init__()
        self.agent = agent
        self.prompt = prompt

    def run(self):
        try:
            result = self.agent.run(self.prompt, self.activity.emit, self.ask_approval)
            self.answer.emit(result)
        except Exception as error:
            self.failed.emit(str(error))

    def ask_approval(self, command):
        box = {"approved": False}
        self.approval.emit(command, box)
        while "waiting" in box:
            self.msleep(50)
        return box["approved"]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SCRAP")
        self.resize(1180, 780)
        self.workspace = Path.home()
        self.agent = ScrapAgent(self.workspace)
        self.worker = None
        self._build_ui()
        self._refresh_models()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main = QHBoxLayout(root)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        sidebar = QFrame()
        sidebar.setFixedWidth(246)
        sidebar.setStyleSheet(f"background:{PANEL}; border-right:1px solid {BORDER};")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 18, 16, 16)
        side.setSpacing(12)

        brand = QHBoxLayout()
        logo = QLabel("S")
        logo.setFixedSize(30, 30)
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(f"background:{ACCENT}; color:#17131f; font-weight:900; border-radius:9px; font-size:17px;")
        name = QLabel("SCRAP")
        name.setStyleSheet("font-size:18px; font-weight:800; letter-spacing:2px;")
        brand.addWidget(logo)
        brand.addWidget(name)
        brand.addStretch()
        side.addLayout(brand)

        new_chat = QPushButton("+   New task")
        new_chat.clicked.connect(self._new_chat)
        side.addWidget(new_chat)
        section = QLabel("WORKSPACE")
        section.setStyleSheet(f"color:{MUTED}; font-size:10px; font-weight:700; letter-spacing:1.5px; margin-top:14px;")
        side.addWidget(section)
        self.workspace_label = QLabel(str(self.workspace))
        self.workspace_label.setWordWrap(True)
        self.workspace_label.setStyleSheet(f"color:{TEXT}; background:{PANEL_ALT}; border:1px solid {BORDER}; border-radius:7px; padding:9px;")
        side.addWidget(self.workspace_label)
        choose = QPushButton("Choose folder")
        choose.clicked.connect(self._choose_folder)
        side.addWidget(choose)

        section2 = QLabel("SESSIONS")
        section2.setStyleSheet(f"color:{MUTED}; font-size:10px; font-weight:700; letter-spacing:1.5px; margin-top:18px;")
        side.addWidget(section2)
        sessions = QListWidget()
        sessions.addItem("Current task")
        sessions.setStyleSheet(f"background:transparent; border:0; color:{MUTED};")
        side.addWidget(sessions)
        side.addStretch()

        local = QLabel("LOCAL MODEL")
        local.setStyleSheet(f"color:{MUTED}; font-size:10px; font-weight:700; letter-spacing:1.5px;")
        side.addWidget(local)
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.addItems(["qwen2.5-coder:1.5b", "qwen2.5-coder:3b"])
        self.model_box.setCurrentText("qwen2.5-coder:1.5b")
        self.model_box.currentTextChanged.connect(self._set_model)
        side.addWidget(self.model_box)
        self.connection = QLabel("●  Checking Ollama…")
        self.connection.setStyleSheet(f"color:{MUTED}; font-size:11px;")
        side.addWidget(self.connection)
        main.addWidget(side)

        content = QWidget()
        content.setStyleSheet(f"background:{BG}; color:{TEXT};")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        top = QFrame()
        top.setFixedHeight(58)
        top.setStyleSheet(f"background:{BG}; border-bottom:1px solid {BORDER};")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(24, 0, 24, 0)
        page = QLabel("New task")
        page.setStyleSheet("font-size:14px; font-weight:650;")
        top_layout.addWidget(page)
        top_layout.addStretch()
        version = QLabel("LOCAL AGENT  /  PREVIEW")
        version.setStyleSheet(f"color:{MUTED}; font-size:10px; letter-spacing:1px;")
        top_layout.addWidget(version)
        body.addWidget(top)

        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setAcceptRichText(True)
        self.chat.setPlaceholderText("Your conversation will appear here.")
        self.chat.setStyleSheet(f"QTextEdit {{ background:{BG}; border:0; padding:28px 8%; color:{TEXT}; font-size:14px; selection-background-color:#514477; }}")
        self.chat.setHtml(f'<div style="max-width:760px; margin:70px auto; color:{TEXT};"><div style="font-size:12px; color:{ACCENT}; letter-spacing:2px; font-weight:bold;">YOUR LOCAL CODING AGENT</div><h1 style="font-size:30px; margin-bottom:8px;">What are we building?</h1><p style="color:{MUTED}; font-size:14px;">Describe a task. SCRAP can inspect and edit files in your selected workspace.</p><p style="color:{MUTED}; font-size:12px; margin-top:30px;">Tip: start with a small task while testing your local model.</p></div>')
        body.addWidget(self.chat, 1)

        composer_wrap = QWidget()
        composer_wrap.setStyleSheet(f"background:{BG};")
        composer = QVBoxLayout(composer_wrap)
        composer.setContentsMargins(24, 10, 24, 22)
        composer.setSpacing(8)
        self.prompt = QTextEdit()
        self.prompt.setFixedHeight(94)
        self.prompt.setPlaceholderText("Ask SCRAP to build, debug, or explain something…")
        self.prompt.setStyleSheet(f"QTextEdit {{ background:{PANEL}; border:1px solid {BORDER}; border-radius:11px; padding:12px; color:{TEXT}; font-size:14px; }}")
        self.prompt.installEventFilter(self)
        row = QHBoxLayout()
        hint = QLabel("Enter to send  ·  Shift + Enter for a new line")
        hint.setStyleSheet(f"color:{MUTED}; font-size:11px;")
        row.addWidget(hint)
        row.addStretch()
        self.send_button = QPushButton("Run task  ↗")
        self.send_button.clicked.connect(self._send)
        row.addWidget(self.send_button)
        composer.addWidget(self.prompt)
        composer.addLayout(row)
        body.addWidget(composer_wrap)
        main.addWidget(content, 1)

        self.setStyleSheet(self.styleSheet() + f"""
            QMainWindow {{ background:{BG}; }}
            QPushButton {{ background:{PANEL_ALT}; color:{TEXT}; border:1px solid {BORDER}; border-radius:7px; padding:9px 12px; text-align:left; }}
            QPushButton:hover {{ background:#2a2931; border-color:#55505f; }}
            QPushButton:disabled {{ color:#666; }}
            QComboBox {{ background:{PANEL_ALT}; color:{TEXT}; border:1px solid {BORDER}; border-radius:7px; padding:8px; }}
        """)

    def eventFilter(self, obj, event):
        if obj is self.prompt and event.type() == event.Type.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
                self._send()
                return True
        return super().eventFilter(obj, event)

    def _append(self, speaker, message, color=TEXT):
        safe = (message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>"))
        self.chat.append(f'<p style="color:{ACCENT if speaker == "YOU" else MUTED}; font-size:10px; font-weight:bold; letter-spacing:1.2px; margin-top:22px;">{speaker}</p><p style="color:{color}; font-size:14px; line-height:1.55;">{safe}</p>')

    def _send(self):
        prompt = self.prompt.toPlainText().strip()
        if not prompt or (self.worker and self.worker.isRunning()):
            return
        self.prompt.clear()
        self._append("YOU", prompt)
        self.send_button.setEnabled(False)
        self._append("SCRAP", "Working…", MUTED)
        self.worker = AgentWorker(self.agent, prompt)
        self.worker.answer.connect(self._finished)
        self.worker.activity.connect(lambda line: self._append("ACTIVITY", line, MUTED))
        self.worker.approval.connect(self._approve_command)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _approve_command(self, command, result):
        result["waiting"] = True
        dialog = ApprovalDialog(command, self)
        result["approved"] = dialog.exec() == QDialog.Accepted
        result.pop("waiting", None)

    def _finished(self, answer):
        self._append("SCRAP", answer)
        self.send_button.setEnabled(True)

    def _failed(self, error):
        self._append("ERROR", error, "#ff8e8e")
        self.send_button.setEnabled(True)

    def _new_chat(self):
        self.agent.reset_history()
        self.chat.clear()
        self._append("SCRAP", "Fresh session. What should we work on?")

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder", str(self.workspace))
        if folder:
            self.workspace = Path(folder)
            self.workspace_label.setText(folder)
            self.agent.set_workspace(self.workspace)

    def _set_model(self, model):
        if model.strip():
            self.agent.model = model.strip()

    def _refresh_models(self):
        try:
            models = self.agent.list_models()
            if models:
                current = self.model_box.currentText()
                self.model_box.clear()
                self.model_box.addItems(models)
                if current in models:
                    self.model_box.setCurrentText(current)
                self.connection.setText("●  Ollama connected")
                self.connection.setStyleSheet("color:#8fceaa; font-size:11px;")
            else:
                self.connection.setText("●  Ollama is running, no models found")
        except Exception:
            self.connection.setText("●  Ollama not detected")
            self.connection.setStyleSheet("color:#e49b9b; font-size:11px;")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
