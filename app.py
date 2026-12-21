import sys
import os
import re
import tempfile
import subprocess
import requests
from PySide6.QtCore import Qt, QEvent, QThread, Signal, QSettings, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QListWidget, QFrame, QComboBox,
    QDialog, QDialogButtonBox, QFormLayout, QMessageBox
)

BG = "#111113"
PANEL = "#19191d"
ALT = "#202025"
BORDER = "#2c2c32"
TEXT = "#eeeeef"
MUTED = "#92929c"
ACCENT = "#b8a2ff"

APP_VERSION = "0.2.3"
GITHUB_REPO = "DevNoobed/SCRAP_ai"


def version_tuple(value):
    numbers = re.findall(r"\d+", value)
    return tuple(int(number) for number in numbers)


class UpdateCheckWorker(QThread):
    update_available = Signal(str, str)
    finished_check = Signal()

    def run(self):
        try:
            response = requests.get(
                f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                headers={"Accept": "application/vnd.github+json"},
                timeout=8
            )
            response.raise_for_status()
            release = response.json()
            latest = release.get("tag_name", "").lstrip("v")
            if latest and version_tuple(latest) > version_tuple(APP_VERSION):
                installer = next(
                    (asset.get("browser_download_url") for asset in release.get("assets", [])
                     if asset.get("name", "").lower().endswith(".exe")
                     and asset.get("name", "").startswith("SCRAP-Setup-")),
                    None
                )
                if installer:
                    self.update_available.emit(latest, installer)
        except Exception:
            pass
        finally:
            self.finished_check.emit()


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
            handle = tempfile.NamedTemporaryFile(
                prefix="SCRAP-update-", suffix=".exe", delete=False
            )
            with handle:
                for chunk in response.iter_content(chunk_size=1024 * 128):
                    if chunk:
                        handle.write(chunk)
            self.downloaded.emit(handle.name)
        except Exception as error:
            self.failed.emit(str(error))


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
        note = QLabel("The server runs the AI model and accesses its own workspace folders. Keep your access token private.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{MUTED};font-size:11px")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)


class RequestWorker(QThread):
    completed = Signal(dict)
    failed = Signal(str)

    def __init__(self, base_url, token, prompt, model, workspace, history):
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.payload = {
            "prompt": prompt,
            "model": model,
            "workspace": workspace,
            "history": history
        }

    def run(self):
        try:
            headers = {}
            if self.token:
                headers["X-SCRAP-Token"] = self.token
            response = requests.post(
                f"{self.base_url}/v1/chat",
                json=self.payload,
                headers=headers,
                timeout=300
            )
            response.raise_for_status()
            self.completed.emit(response.json())
        except requests.RequestException as error:
            detail = error.response.text if error.response is not None else str(error)
            self.failed.emit(detail)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("SCRAP", "Desktop")
        self.server_url = self.settings.value("server_url", "http://192.168.0.147:8000")
        self.server_token = self.settings.value("server_token", "")
        self.model = self.settings.value("model", "qwen2.5-coder:1.5b")
        self.workspace = self.settings.value("workspace", "default")
        self.history = []
        self.worker = None
        self.setWindowTitle("SCRAP")
        self.resize(1180, 780)
        self.build_ui()
        self.check_server()
        self.update_worker = None
        self.download_worker = None
        QTimer.singleShot(1800, self.check_for_updates)

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setFixedWidth(258)
        sidebar.setStyleSheet(f"background:{PANEL};border-right:1px solid {BORDER}")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 20, 18, 18)
        side.setSpacing(10)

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
        new_task.setMinimumHeight(40)
        new_task.clicked.connect(self.new_chat)
        side.addWidget(new_task)
        side.addWidget(self.section("SERVER WORKSPACE"))
        self.workspace_input = QLineEdit(self.workspace)
        self.workspace_input.setPlaceholderText("default")
        self.workspace_input.setStyleSheet(f"background:{ALT};border:1px solid {BORDER};border-radius:7px;padding:9px")
        self.workspace_input.editingFinished.connect(self.save_workspace)
        side.addWidget(self.workspace_input)
        workspace_hint = QLabel("Folder on your Ubuntu server")
        workspace_hint.setStyleSheet(f"color:{MUTED};font-size:10px")
        side.addWidget(workspace_hint)
        side.addWidget(self.section("SESSIONS"))
        sessions = QListWidget()
        sessions.addItem("Current task")
        sessions.setStyleSheet(f"background:transparent;border:0;color:{MUTED}")
        side.addWidget(sessions)
        side.addStretch()
        side.addWidget(self.section("MODEL"))
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.addItems([self.model])
        self.model_box.setCurrentText(self.model)
        self.model_box.currentTextChanged.connect(self.save_model)
        side.addWidget(self.model_box)
        self.connection = QLabel("●  Checking server…")
        self.connection.setStyleSheet(f"color:{MUTED};font-size:11px")
        side.addWidget(self.connection)
        settings_button = QPushButton("⚙   Server settings")
        settings_button.clicked.connect(self.open_settings)
        side.addWidget(settings_button)
        layout.addWidget(sidebar)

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
        self.server_badge = QLabel("REMOTE SERVER")
        self.server_badge.setStyleSheet(f"color:{ACCENT};font-size:10px;letter-spacing:1px")
        top_row.addWidget(self.server_badge)
        body.addWidget(top)

        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setStyleSheet(f"background:{BG};border:0;padding:28px 8%;font-size:14px")
        self.chat.setHtml(f'<div style="margin:70px auto"><p style="color:{ACCENT};letter-spacing:2px">YOUR REMOTE CODING AGENT</p><h1 style="font-size:30px">What are we building?</h1><p style="color:{MUTED}">SCRAP runs on your Ubuntu server. Choose a server workspace and describe what you want to build.</p><p style="color:{MUTED}">Your Windows PC is the interface. Your ProDesk handles the AI.</p></div>')
        body.addWidget(self.chat, 1)

        composer = QWidget()
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(24, 10, 24, 22)
        self.prompt = QTextEdit()
        self.prompt.setFixedHeight(112)
        self.prompt.setPlaceholderText("Ask SCRAP to build, debug, or explain something…")
        self.prompt.setStyleSheet(f"background:{PANEL};border:1px solid {BORDER};border-radius:11px;padding:12px;font-size:14px")
        self.prompt.installEventFilter(self)
        row = QHBoxLayout()
        hint = QLabel("Enter to send  ·  Shift + Enter for a new line")
        hint.setStyleSheet(f"color:{MUTED};font-size:11px")
        row.addWidget(hint)
        row.addStretch()
        self.send_button = QPushButton("Run task  ↗")
        self.send_button.setMinimumHeight(38)
        self.send_button.clicked.connect(self.send)
        row.addWidget(self.send_button)
        composer_layout.addWidget(self.prompt)
        composer_layout.addLayout(row)
        body.addWidget(composer)
        layout.addWidget(main, 1)

        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background: {BG}; color: {TEXT}; }}
            QFrame {{ border: 0; }}
            QPushButton {{
                background: {ALT};
                color: {TEXT};
                border: 1px solid {BORDER};
                border-radius: 8px;
                padding: 10px 13px;
                text-align: left;
                font-size: 12px;
            }}
            QPushButton:hover {{ background: #292832; border-color: #514b61; }}
            QPushButton:pressed {{ background: #302d3a; }}
            QPushButton:disabled {{ color: #666; background: #1b1b20; }}
            QComboBox, QLineEdit {{
                background: {ALT};
                color: {TEXT};
                border: 1px solid {BORDER};
                border-radius: 8px;
                padding: 9px 10px;
                selection-background-color: {ACCENT};
            }}
            QComboBox:focus, QLineEdit:focus, QTextEdit:focus {{
                border: 1px solid #75669b;
            }}
            QTextEdit {{
                color: {TEXT};
                selection-background-color: #51466c;
            }}
            QListWidget {{
                background: transparent;
                border: 0;
                outline: 0;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical {{
                background: #393841;
                border-radius: 4px;
                min-height: 28px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
        """)

    def check_for_updates(self):
        self.update_worker = UpdateCheckWorker(self)
        self.update_worker.update_available.connect(self.offer_update)
        self.update_worker.start()

    def offer_update(self, version, download_url):
        answer = QMessageBox.question(
            self,
            "SCRAP update available",
            f"SCRAP {version} is available. You are using {APP_VERSION}.\\n\\nDownload and install the update now?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        if answer == QMessageBox.Yes:
            self.append_message("SCRAP", f"Downloading update {version}…", MUTED)
            self.download_worker = UpdateDownloadWorker(download_url)
            self.download_worker.downloaded.connect(self.install_update)
            self.download_worker.failed.connect(self.update_failed)
            self.download_worker.start()

    def install_update(self, installer_path):
        try:
            subprocess.Popen([
                installer_path,
                "/CLOSEAPPLICATIONS",
                "/RESTARTAPPLICATIONS"
            ])
            QApplication.quit()
        except Exception as error:
            self.update_failed(str(error))

    def update_failed(self, error):
        QMessageBox.warning(
            self,
            "SCRAP update failed",
            f"The update could not be installed.\\n\\n{error}"
        )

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

    def headers(self):
        if self.server_token:
            return {"X-SCRAP-Token": self.server_token}
        return {}

    def check_server(self):
        try:
            response = requests.get(f"{self.server_url.rstrip('/')}/v1/models", headers=self.headers(), timeout=4)
            response.raise_for_status()
            data = response.json()
            models = data.get("models", [])
            current = self.model_box.currentText()
            self.model_box.clear()
            self.model_box.addItems(models or [current])
            if current in models:
                self.model_box.setCurrentText(current)
            elif data.get("default"):
                self.model_box.setCurrentText(data["default"])
                self.model = data["default"]
            self.connection.setText("●  Server connected")
            self.connection.setStyleSheet("color:#8fceaa;font-size:11px")
        except Exception:
            self.connection.setText("●  Server unavailable")
            self.connection.setStyleSheet("color:#e49b9b;font-size:11px")

    def open_settings(self):
        dialog = ServerSettings(self.server_url, self.server_token, self)
        if dialog.exec() == QDialog.Accepted:
            self.server_url = dialog.url.text().strip().rstrip("/")
            self.server_token = dialog.token.text().strip()
            self.settings.setValue("server_url", self.server_url)
            self.settings.setValue("server_token", self.server_token)
            self.check_server()

    def save_workspace(self):
        self.workspace = self.workspace_input.text().strip() or "default"
        self.settings.setValue("workspace", self.workspace)

    def save_model(self, model):
        if model.strip():
            self.model = model.strip()
            self.settings.setValue("model", self.model)

    def send(self):
        prompt = self.prompt.toPlainText().strip()
        if not prompt or (self.worker and self.worker.isRunning()):
            return
        self.save_workspace()
        self.prompt.clear()
        self.append_message("YOU", prompt)
        self.append_message("SCRAP", "Working on your server…", MUTED)
        self.send_button.setEnabled(False)
        self.worker = RequestWorker(self.server_url, self.server_token, prompt, self.model, self.workspace, list(self.history))
        self.worker.completed.connect(self.request_finished)
        self.worker.failed.connect(self.request_failed)
        self.worker.start()

    def request_finished(self, result):
        allowed_tools = {"list_files", "read_file", "write_file"}
        for item in result.get("activity", []):
            if any(item == f"Using {name}" for name in allowed_tools):
                self.append_message("TOOL", item, MUTED)

        self.history = result.get("history", self.history)
        reply = result.get("reply", "The server returned an empty response.")

        # Older server builds or small models may leak an invalid tool-call
        # representation into the reply. Show a useful message instead of
        # displaying internal serialization/debug output.
        if isinstance(reply, str) and (
            "<nil>" in reply
            or re.search(r'"name"\\s*:\\s*"[^"]+"\\s*,\\s*"arguments"\\s*:\\s*(?:null|<nil>)', reply)
        ):
            reply = (
                "SCRAP received an invalid action from the model and safely stopped it. "
                "Please try rephrasing your request. If this keeps happening, try a model "
                "with stronger tool-calling support."
            )

        self.append_message("SCRAP", reply)
        self.send_button.setEnabled(True)

    def request_failed(self, error):
        self.append_message("CONNECTION ERROR", error, "#ff8e8e")
        self.send_button.setEnabled(True)

    def new_chat(self):
        self.history = []
        self.chat.clear()
        self.append_message("SCRAP", "Fresh session. What should we work on?")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("SCRAP")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
