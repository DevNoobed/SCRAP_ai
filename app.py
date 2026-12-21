import sys
import os
import re
import tempfile
import subprocess
import requests
import json
import markdown
import shutil
from pathlib import Path
from PySide6.QtCore import Qt, QEvent, QThread, Signal, QSettings, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QListWidget, QFrame, QComboBox,
    QDialog, QDialogButtonBox, QFormLayout, QMessageBox, QFileDialog
)
from local_agent import LocalAgentWorker

BG = "#262624"
SIDEBAR = "#1f1e1d"
PANEL = "#30302e"
ALT = "#34332f"
BORDER = "#3d3d3a"
TEXT = "#f5f4ef"
MUTED = "#9c9a92"
ACCENT = "#d97757"

APP_VERSION = "0.3.0"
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
        self.url.setPlaceholderText("http://localhost:8000")
        self.token = QLineEdit(token)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("Your SCRAP server token")
        form.addRow("Server address", self.url)
        form.addRow("Access token", self.token)
        note = QLabel("The server provides the AI model. Project files stay on this PC and are reviewed before applying.")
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
    activity = Signal(str)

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
                f"{self.base_url}/v1/chat/stream",
                json=self.payload,
                headers=headers,
                timeout=(10, 600),
                stream=True
            )
            response.raise_for_status()
            response.encoding = "utf-8"
            result = None
            for line in response.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                event = json.loads(line[5:].strip())
                if event.get("type") == "activity":
                    self.activity.emit(event.get("message", "Working…"))
                elif event.get("type") == "result":
                    result = event.get("data", {})
                elif event.get("type") == "error":
                    raise RuntimeError(event.get("message", "Server error"))
            if result is None:
                raise RuntimeError("The server ended the stream without a result")
            self.completed.emit(result)
        except Exception as error:
            detail = error.response.text if isinstance(error, requests.RequestException) and error.response is not None else str(error)
            self.failed.emit(detail)


class ChangeReviewDialog(QDialog):
    def __init__(self, changes, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SCRAP · Review changes")
        self.resize(900, 650)
        layout = QVBoxLayout(self)
        heading = QLabel(f"Review {len(changes)} proposed file change(s)")
        heading.setStyleSheet("font-size:16px;font-weight:600")
        note = QLabel("These edits are in a temporary copy. Apply them to your project only if the diff looks right.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{MUTED}")
        self.diff_view = QTextEdit()
        self.diff_view.setReadOnly(True)
        self.diff_view.setLineWrapMode(QTextEdit.NoWrap)
        self.diff_view.setPlainText("\n\n".join(change["diff"] for change in changes))
        self.diff_view.setStyleSheet(f"background:{PANEL};border:1px solid {BORDER};padding:10px;font-family:Consolas,monospace;font-size:11px")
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
        self.project_path = self.settings.value("project_path", "")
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
        sidebar.setFixedWidth(256)
        sidebar.setStyleSheet(f"background:{SIDEBAR};border-right:1px solid {BORDER}")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 18, 16, 14)
        side.setSpacing(8)

        brand = QHBoxLayout()
        logo = QLabel("✺")
        logo.setStyleSheet(f"color:{ACCENT};font-size:25px")
        name = QLabel("SCRAP")
        name.setStyleSheet("font-family:Georgia;font-size:21px;font-weight:500")
        brand.addWidget(logo)
        brand.addWidget(name)
        brand.addStretch()
        side.addLayout(brand)

        new_task = QPushButton("＋   New task")
        new_task.setMinimumHeight(40)
        new_task.clicked.connect(self.new_chat)
        side.addWidget(new_task)

        side.addWidget(self.section("PROJECT"))
        self.workspace_input = QLineEdit(self.project_path)
        self.workspace_input.setReadOnly(True)
        self.workspace_input.setPlaceholderText("No project selected")
        self.workspace_input.setToolTip("Project folder on this PC")
        choose_project = QPushButton("Choose project…")
        choose_project.clicked.connect(self.choose_project)
        side.addWidget(self.workspace_input)
        side.addWidget(choose_project)

        side.addWidget(self.section("CHANGED FILES"))
        self.changed_files = QListWidget()
        self.changed_files.setMinimumHeight(150)
        self.changed_files.setStyleSheet(
            f"background:transparent;border:0;color:{TEXT};font-size:12px"
        )
        self.changed_files.addItem("No changes yet")
        side.addWidget(self.changed_files, 1)

        side.addWidget(self.section("MODEL"))
        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.addItems([self.model])
        self.model_box.setCurrentText(self.model)
        self.model_box.currentTextChanged.connect(self.save_model)
        side.addWidget(self.model_box)

        self.connection = QLabel("Checking server…")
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
        top.setFixedHeight(52)
        top.setStyleSheet(f"border-bottom:1px solid {BORDER}")
        top_row = QHBoxLayout(top)
        top_row.setContentsMargins(22, 0, 22, 0)
        self.heading = QLabel("New task")
        self.heading.setStyleSheet("font-size:14px;font-weight:600")
        top_row.addWidget(self.heading)
        top_row.addStretch()
        self.server_badge = QLabel("AI SERVER")
        self.server_badge.setStyleSheet(
            f"color:{MUTED};font-size:10px;letter-spacing:1px"
        )
        top_row.addWidget(self.server_badge)
        body.addWidget(top)

        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.document().setDefaultStyleSheet("pre { background:#30302e; border:1px solid #3d3d3a; border-radius:8px; padding:12px; } code { background:#30302e; color:#e7b49e; font-family:Consolas,monospace; } blockquote { border-left:3px solid #d97757; padding-left:12px; color:#9c9a92; } a { color:#d97757; } table { border-collapse:collapse; } th,td { border:1px solid #3d3d3a; padding:6px 9px; }")
        self.chat.setStyleSheet(
            f"background:{BG};border:0;padding:26px 8%;font-size:14px"
        )
        self.show_welcome()
        body.addWidget(self.chat, 1)

        composer = QWidget()
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(24, 10, 24, 20)
        self.prompt = QTextEdit()
        self.prompt.setFixedHeight(112)
        self.prompt.setPlaceholderText(
            "Tell SCRAP what to build, change, or fix in your project…"
        )
        self.prompt.setStyleSheet(
            f"background:{PANEL};border:1px solid {BORDER};"
            "border-radius:18px;padding:14px;font-size:14px"
        )
        self.prompt.installEventFilter(self)

        row = QHBoxLayout()
        hint = QLabel("Enter to run  ·  Shift + Enter for a new line")
        hint.setStyleSheet(f"color:{MUTED};font-size:11px")
        row.addWidget(hint)
        row.addStretch()
        self.send_button = QPushButton("Run task  ↗")
        self.send_button.setMinimumHeight(36)
        self.send_button.clicked.connect(self.send)
        row.addWidget(self.send_button)
        composer_layout.addWidget(self.prompt)
        composer_layout.addLayout(row)
        body.addWidget(composer)
        layout.addWidget(main, 1)

        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background:{BG}; color:{TEXT}; }}
            QFrame {{ border:0; }}
            QPushButton {{
                background:{PANEL}; color:{TEXT}; border:1px solid {BORDER};
                border-radius:9px; padding:9px 12px; text-align:left;
                font-size:12px;
            }}
            QPushButton:hover {{ background:{ALT}; border-color:#5a5954; }}
            QPushButton:pressed {{ background:#3a3935; }}
            QPushButton:disabled {{ color:#77736d; background:#292825; }}
            QComboBox, QLineEdit {{
                background:{PANEL}; color:{TEXT}; border:1px solid {BORDER};
                border-radius:8px; padding:9px 10px;
                selection-background-color:{ACCENT};
            }}
            QComboBox:focus, QLineEdit:focus, QTextEdit:focus {{
                border:1px solid #71675f;
            }}
            QTextEdit {{ color:{TEXT}; selection-background-color:#75503f; }}
            QListWidget {{ background:transparent; border:0; outline:0; }}
            QScrollBar:vertical {{ background:transparent; width:7px; margin:2px; }}
            QScrollBar::handle:vertical {{
                background:#55534d; border-radius:3px; min-height:24px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        """)

    def show_welcome(self):
        self.chat.setHtml(
            f'<div style="margin:72px auto 0;max-width:720px">'
            f'<p style="color:{ACCENT};font-size:13px;letter-spacing:2px">✺  SCRAP CODING AGENT</p>'
            f'<h1 style="font-family:Georgia;font-size:36px;font-weight:400;margin:18px 0 12px">'
            'What are we building?</h1>'
            f'<p style="color:{MUTED};font-size:14px;line-height:1.7">'
            'Describe a feature, ask for a bug fix, or let SCRAP work through your project. '
            'It works in a temporary copy of your selected PC project and shows you the changes before applying them.</p>'
            f'<p style="color:{MUTED};font-size:12px;margin-top:24px">'
            'The AI model runs on your configured server. Your project files stay on this PC.</p></div>'
        )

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
        label.setStyleSheet(f"color:{MUTED};font-size:11px;font-weight:600;letter-spacing:1.2px;margin-top:14px")
        return label

    def eventFilter(self, obj, event):
        if obj is self.prompt and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ShiftModifier:
                self.send()
                return True
        return super().eventFilter(obj, event)

    def append_message(self, speaker, message, color=TEXT):
        rendered = markdown.markdown(str(message), extensions=["fenced_code", "tables", "sane_lists"])
        self.chat.append(f'<p style="color:{ACCENT if speaker == "YOU" else MUTED};font-size:10px;font-weight:600;letter-spacing:1.2px;margin-top:22px">{speaker}</p><div style="color:{color};line-height:1.6">{rendered}</div>')

    def update_activity(self, message):
        self.append_message("WORKING", message, MUTED)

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

    def choose_project(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Choose a project folder",
            self.project_path or os.path.expanduser("~")
        )
        if folder:
            self.project_path = folder
            self.workspace_input.setText(folder)
            self.settings.setValue("project_path", folder)
            self.changed_files.clear()
            self.changed_files.addItem("Project selected")

    def save_model(self, model):
        if model.strip():
            self.model = model.strip()
            self.settings.setValue("model", self.model)

    def send(self):
        prompt = self.prompt.toPlainText().strip()
        if not prompt or (self.worker and self.worker.isRunning()):
            return
        if not self.project_path or not Path(self.project_path).is_dir():
            QMessageBox.information(self, "Choose a project", "Choose a project folder on this PC before starting a task.")
            return
        self.prompt.clear()
        self.append_message("YOU", prompt)
        self.append_message("SCRAP", "Planning task and creating a safe working copy…", MUTED)
        self.send_button.setEnabled(False)
        self.worker = LocalAgentWorker(
            self.server_url, self.server_token, self.model,
            self.project_path, prompt, list(self.history)
        )
        self.worker.activity.connect(self.update_activity)
        self.worker.approval_requested.connect(self.approve_command)
        self.worker.completed.connect(self.request_finished)
        self.worker.failed.connect(self.request_failed)
        self.worker.start()

    def approve_command(self, details, approval):
        ready, answer = approval
        choice = QMessageBox.question(
            self, "SCRAP wants to run a command",
            details + "\n\nThis command runs in a temporary project copy, but may still access other resources available to your Windows account. Only approve commands you understand.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        answer["approved"] = choice == QMessageBox.Yes
        ready.set()

    def request_finished(self, result):
        self.history = result.get("history", self.history)
        reply = result.get("reply", "The agent returned an empty response.")
        changes = result.get("changes", [])
        self.changed_files.clear()
        for change in changes:
            self.changed_files.addItem(change["path"])
        if not changes:
            self.changed_files.addItem("No changes in this task")
        self.append_message("SCRAP", reply)

        if changes:
            dialog = ChangeReviewDialog(changes, self)
            if dialog.exec() == QDialog.Accepted:
                project = Path(result["project"]).resolve()
                for change in changes:
                    relative = Path(change["path"])
                    target = (project / relative).resolve()
                    if target != project and project not in target.parents:
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(change["staged"], target)
                self.append_message("REVIEW", f"Applied {len(changes)} reviewed file change(s) to your project.", ACCENT)
            else:
                self.append_message("REVIEW", "Changes discarded. Your original project was left untouched.", MUTED)
        stage = result.get("stage")
        if stage:
            shutil.rmtree(Path(stage).parent, ignore_errors=True)
        self.send_button.setEnabled(True)

    def request_failed(self, error):
        self.append_message("TASK FAILED", error, "#ff8e8e")
        self.send_button.setEnabled(True)

    def new_chat(self):
        self.history = []
        self.chat.clear()
        self.changed_files.clear()
        self.changed_files.addItem("No changes yet")
        self.heading.setText("New task")
        self.show_welcome()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("SCRAP")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
