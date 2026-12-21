import sys
from pathlib import Path
from PySide6.QtCore import Qt, QEvent, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFormLayout, QLabel, QPushButton, QTextEdit, QFileDialog, QListWidget, QFrame, QComboBox, QDialog, QDialogButtonBox
from agent import ScrapAgent

BG, PANEL, ALT, BORDER = "#111113", "#19191d", "#202025", "#2c2c32"
TEXT, MUTED, ACCENT = "#eeeeef", "#92929c", "#b8a2ff"


class ApprovalDialog(QDialog):
    def __init__(self, command, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SCRAP · Command approval")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        title = QLabel("Allow terminal command?")
        title.setStyleSheet("font-size:17px;font-weight:650")
        detail = QLabel("This will run inside your selected workspace. Only approve commands you understand.")
        detail.setWordWrap(True)
        detail.setStyleSheet(f"color:{MUTED}")
        code = QLabel(command)
        code.setWordWrap(True)
        code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        code.setStyleSheet(f"background:{BG};border:1px solid {BORDER};padding:12px;border-radius:8px")
        buttons = QDialogButtonBox(QDialogButtonBox.Yes | QDialogButtonBox.No)
        buttons.button(QDialogButtonBox.Yes).setText("Run command")
        buttons.button(QDialogButtonBox.No).setText("Cancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(title)
        layout.addWidget(detail)
        layout.addWidget(code)
        layout.addWidget(buttons)


class AgentWorker(QThread):
    answer = Signal(str)
    activity = Signal(str)
    approval = Signal(str, object)
    failed = Signal(str)

    def __init__(self, agent, prompt):
        super().__init__()
        self.agent, self.prompt = agent, prompt

    def run(self):
        try:
            self.answer.emit(self.agent.run(self.prompt, self.activity.emit, self.ask_approval))
        except Exception as error:
            self.failed.emit(str(error))

    def ask_approval(self, command):
        result = {"waiting": True, "approved": False}
        self.approval.emit(command, result)
        while result["waiting"]:
            self.msleep(40)
        return result["approved"]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SCRAP")
        self.resize(1180, 780)
        self.workspace = Path.home()
        self.agent = ScrapAgent(self.workspace)
        self.worker = None
        self.build_ui()
        self.refresh_models()

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        side_frame = QFrame()
        side_frame.setFixedWidth(246)
        side_frame.setStyleSheet(f"background:{PANEL};border-right:1px solid {BORDER}")
        side = QVBoxLayout(side_frame)
        side.setContentsMargins(16, 18, 16, 16)
        side.setSpacing(12)

        brand = QHBoxLayout()
        mark = QLabel("S")
        mark.setFixedSize(30, 30)
        mark.setAlignment(Qt.AlignCenter)
        mark.setStyleSheet(f"background:{ACCENT};color:#17131f;font-weight:900;border-radius:9px;font-size:17px")
        name = QLabel("SCRAP")
        name.setStyleSheet("font-size:18px;font-weight:800;letter-spacing:2px")
        brand.addWidget(mark)
        brand.addWidget(name)
        brand.addStretch()
        side.addLayout(brand)

        new_task = QPushButton("+   New task")
        new_task.clicked.connect(self.new_chat)
        side.addWidget(new_task)
        side.addWidget(self.section("WORKSPACE"))
        self.workspace_label = QLabel(str(self.workspace))
        self.workspace_label.setWordWrap(True)
        self.workspace_label.setStyleSheet(f"background:{ALT};border:1px solid {BORDER};border-radius:7px;padding:9px")
        side.addWidget(self.workspace_label)
        choose = QPushButton("Choose folder")
        choose.clicked.connect(self.choose_folder)
        side.addWidget(choose)
        side.addWidget(self.section("SESSIONS"))
        sessions = QListWidget()
        sessions.addItem("Current task")
        sessions.setStyleSheet(f"background:transparent;border:0;color:{MUTED}")
        side.addWidget(sessions)
        side.addStretch()
        side.addWidget(self.section("LOCAL MODEL"))
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.addItems(["qwen2.5-coder:1.5b", "qwen2.5-coder:3b"])
        self.model_box.setCurrentText(self.agent.model)
        self.model_box.currentTextChanged.connect(self.set_model)
        side.addWidget(self.model_box)
        self.connection = QLabel("Checking Ollama…")
        self.connection.setStyleSheet(f"color:{MUTED};font-size:11px")
        side.addWidget(self.connection)
        layout.addWidget(side_frame)

        main = QWidget()
        main.setStyleSheet(f"background:{BG};color:{TEXT}")
        body = QVBoxLayout(main)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        top = QFrame()
        top.setFixedHeight(58)
        top.setStyleSheet(f"border-bottom:1px solid {BORDER}")
        top_row = QHBoxLayout(top)
        top_row.setContentsMargins(24, 0, 24, 0)
        heading = QLabel("New task")
        heading.setStyleSheet("font-weight:650")
        top_row.addWidget(heading)
        top_row.addStretch()
        preview = QLabel("LOCAL AGENT  /  PREVIEW")
        preview.setStyleSheet(f"color:{MUTED};font-size:10px;letter-spacing:1px")
        top_row.addWidget(preview)
        body.addWidget(top)

        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setStyleSheet(f"background:{BG};border:0;padding:28px 8%;font-size:14px")
        self.chat.setHtml(f'<div style="margin:70px auto"><p style="color:{ACCENT};letter-spacing:2px">YOUR LOCAL CODING AGENT</p><h1 style="font-size:30px">What are we building?</h1><p style="color:{MUTED}">Describe a task. SCRAP can inspect and edit files in your selected workspace.</p><p style="color:{MUTED}">Start with a small task while testing your local model.</p></div>')
        body.addWidget(self.chat, 1)

        composer = QWidget()
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(24, 10, 24, 22)
        self.prompt = QTextEdit()
        self.prompt.setFixedHeight(94)
        self.prompt.setPlaceholderText("Ask SCRAP to build, debug, or explain something…")
        self.prompt.setStyleSheet(f"background:{PANEL};border:1px solid {BORDER};border-radius:11px;padding:12px;font-size:14px")
        self.prompt.installEventFilter(self)
        row = QHBoxLayout()
        hint = QLabel("Enter to send  ·  Shift + Enter for a new line")
        hint.setStyleSheet(f"color:{MUTED};font-size:11px")
        row.addWidget(hint)
        row.addStretch()
        self.send_button = QPushButton("Run task  ↗")
        self.send_button.clicked.connect(self.send)
        row.addWidget(self.send_button)
        composer_layout.addWidget(self.prompt)
        composer_layout.addLayout(row)
        body.addWidget(composer)
        layout.addWidget(main, 1)

        self.setStyleSheet(f"""
            QMainWindow{{background:{BG}}}
            QPushButton{{background:{ALT};color:{TEXT};border:1px solid {BORDER};border-radius:7px;padding:9px 12px;text-align:left}}
            QPushButton:hover{{background:#2a2931;border-color:#55505f}}
            QPushButton:disabled{{color:#666}}
            QComboBox{{background:{ALT};color:{TEXT};border:1px solid {BORDER};border-radius:7px;padding:8px}}
        """)

    def section(self, value):
        label = QLabel(value)
        label.setStyleSheet(f"color:{MUTED};font-size:10px;font-weight:700;letter-spacing:1.5px;margin-top:12px")
        return label

    def eventFilter(self, obj, event):
        if obj is self.prompt and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
                self.send()
                return True
        return super().eventFilter(obj, event)

    def append_message(self, speaker, message, color=TEXT):
        safe = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
        self.chat.append(f'<p style="color:{ACCENT if speaker == "YOU" else MUTED};font-size:10px;font-weight:bold;letter-spacing:1.2px;margin-top:22px">{speaker}</p><p style="color:{color};line-height:1.55">{safe}</p>')

    def send(self):
        prompt = self.prompt.toPlainText().strip()
        if not prompt or (self.worker and self.worker.isRunning()):
            return
        self.prompt.clear()
        self.append_message("YOU", prompt)
        self.append_message("SCRAP", "Working…", MUTED)
        self.send_button.setEnabled(False)
        self.worker = AgentWorker(self.agent, prompt)
        self.worker.answer.connect(self.finished)
        self.worker.activity.connect(lambda line: self.append_message("ACTIVITY", line, MUTED))
        self.worker.approval.connect(self.approve_command)
        self.worker.failed.connect(self.failed)
        self.worker.start()

    def approve_command(self, command, result):
        dialog = ApprovalDialog(command, self)
        result["approved"] = dialog.exec() == QDialog.Accepted
        result["waiting"] = False

    def finished(self, answer):
        self.append_message("SCRAP", answer)
        self.send_button.setEnabled(True)

    def failed(self, error):
        self.append_message("ERROR", error, "#ff8e8e")
        self.send_button.setEnabled(True)

    def new_chat(self):
        self.agent.reset_history()
        self.chat.clear()
        self.append_message("SCRAP", "Fresh session. What should we work on?")

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder", str(self.workspace))
        if folder:
            self.workspace = Path(folder)
            self.workspace_label.setText(folder)
            self.agent.set_workspace(self.workspace)

    def set_model(self, model):
        if model.strip():
            self.agent.model = model.strip()

    def refresh_models(self):
        try:
            models = self.agent.list_models()
            if models:
                current = self.model_box.currentText()
                self.model_box.clear()
                self.model_box.addItems(models)
                if current in models:
                    self.model_box.setCurrentText(current)
                self.connection.setText("●  Ollama connected")
                self.connection.setStyleSheet("color:#8fceaa;font-size:11px")
            else:
                self.connection.setText("●  Ollama running · no models installed")
        except Exception:
            self.connection.setText("●  Ollama not detected")
            self.connection.setStyleSheet("color:#e49b9b;font-size:11px")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("SCRAP")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
