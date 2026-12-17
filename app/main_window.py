from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.transcribe_worker import TranscribeWorker

LANGUAGE_OPTIONS = [
    ("auto", "Match spoken language"),
    ("el", "Greek (force)"),
    ("en", "English (force)"),
    ("de", "German"),
    ("fr", "French"),
    ("es", "Spanish"),
    ("it", "Italian"),
]

EXPORT_OPTIONS = [
    ("txt", "Plain text (.txt)"),
    ("srt", "Subtitles (.srt)"),
    ("both", "Text + SRT"),
]

MEDIA_SUFFIXES = {".mp4", ".m4a", ".mp3", ".wav", ".mov", ".mkv", ".webm", ".flac", ".aac"}
SETTINGS_VERSION = 2


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setWindowTitle("Panos AI Transcriber")
        self.resize(900, 540)

        self.settings = QSettings("Panos", "Panos AI Transcriber")
        self.selected_file = None
        self.out_dir_path = str(Path.home() / "Desktop" / "WhisperOutputs")
        self.worker = None

        self.lbl_selected = QLabel("No file selected. Drag & drop a media file here.")
        self.btn_choose = QPushButton("Choose Video/Audio…")
        self.btn_start = QPushButton("Start")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_open_output = QPushButton("Open Output Folder")
        self.btn_outdir = QPushButton("Output Folder…")
        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(False)

        self.model_combo = QComboBox()
        self.model_combo.addItems(["tiny", "base", "small", "medium", "large", "turbo"])

        self.language_combo = QComboBox()
        for code, label in LANGUAGE_OPTIONS:
            self.language_combo.addItem(label, code)

        self.export_combo = QComboBox()
        for code, label in EXPORT_OPTIONS:
            self.export_combo.addItem(label, code)

        self.chk_chunking = QCheckBox("Use chunking (recommended)")
        self.chk_chunking.setChecked(True)
        self.spin_chunk = QSpinBox()
        self.spin_chunk.setRange(1, 60)
        self.spin_chunk.setValue(10)

        self.lbl_outdir = QLabel(self.out_dir_path)
        self.status_label = QLabel("Status: Idle")
        self.eta_label = QLabel("ETA: --:--")
        self.overall_label = QLabel("Overall: 0%")
        self.progress_overall = QProgressBar()
        self.progress_overall.setRange(0, 100)
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)

        self._dots_timer = QTimer(self)
        self._dots_timer.timeout.connect(self._animate_status_dots)
        self._dots_state = 0
        self._base_status = "Idle"

        root = QVBoxLayout()
        root.addWidget(self.lbl_selected)

        row1 = QHBoxLayout()
        row1.addWidget(self.btn_choose)
        row1.addWidget(self.btn_start)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Model:"))
        row2.addWidget(self.model_combo)
        row2.addSpacing(12)
        row2.addWidget(QLabel("Language:"))
        row2.addWidget(self.language_combo)
        root.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Export:"))
        row3.addWidget(self.export_combo)
        row3.addSpacing(12)
        row3.addWidget(self.chk_chunking)
        row3.addWidget(QLabel("Chunk:"))
        row3.addWidget(self.spin_chunk)
        row3.addWidget(QLabel("min"))
        root.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addWidget(self.btn_outdir)
        row4.addWidget(self.lbl_outdir, 1)
        root.addLayout(row4)

        root.addWidget(self.status_label)
        root.addWidget(self.eta_label)
        root.addWidget(self.overall_label)
        root.addWidget(self.progress_overall)
        root.addWidget(self.log_box, 1)

        row5 = QHBoxLayout()
        row5.addWidget(self.btn_cancel)
        row5.addWidget(self.btn_open_output)
        root.addLayout(row5)

        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        self.btn_choose.clicked.connect(self.choose_file)
        self.btn_outdir.clicked.connect(self.choose_outdir)
        self.btn_start.clicked.connect(self.start_job)
        self.btn_cancel.clicked.connect(self.cancel_job)
        self.btn_open_output.clicked.connect(self.open_output_folder)
        self.chk_chunking.toggled.connect(self.on_chunking_toggled)

        self.load_settings()
        self.on_chunking_toggled(self.chk_chunking.isChecked())

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.is_file() and path.suffix.lower() in MEDIA_SUFFIXES:
                self.set_selected_file(str(path))
                break

    def on_chunking_toggled(self, checked: bool):
        self.spin_chunk.setEnabled(checked)

    def _animate_status_dots(self):
        self._dots_state = (self._dots_state + 1) % 4
        dots = "." * self._dots_state
        self.status_label.setText(f"Status: {self._base_status}{dots}")

    def set_running_ui(self, running: bool):
        if running:
            self._dots_state = 0
            self._dots_timer.start(350)
            QApplication.setOverrideCursor(Qt.WaitCursor)
        else:
            self._dots_timer.stop()
            try:
                QApplication.restoreOverrideCursor()
            except RuntimeError:
                pass

    def append_log(self, text: str):
        self.log_box.append(text)

    def set_controls_enabled(self, enabled: bool):
        self.btn_choose.setEnabled(enabled)
        self.btn_start.setEnabled(enabled and self.selected_file is not None)
        self.model_combo.setEnabled(enabled)
        self.language_combo.setEnabled(enabled)
        self.export_combo.setEnabled(enabled)
        self.chk_chunking.setEnabled(enabled)
        self.spin_chunk.setEnabled(enabled and self.chk_chunking.isChecked())
        self.btn_outdir.setEnabled(enabled)
        self.btn_cancel.setEnabled(not enabled)

    def set_selected_file(self, path: str):
        self.selected_file = path
        self.lbl_selected.setText(f"Selected: {path}")
        self.btn_start.setEnabled(True)

    def choose_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose audio/video",
            str(Path.home() / "Downloads"),
            "Media files (*.mp4 *.m4a *.mp3 *.wav *.mov *.mkv);;All files (*.*)",
        )
        if file_path:
            self.set_selected_file(file_path)

    def choose_outdir(self):
        directory = QFileDialog.getExistingDirectory(self, "Choose output folder", self.out_dir_path)
        if directory:
            self.out_dir_path = directory
            self.lbl_outdir.setText(directory)
            self.save_settings()

    def open_output_folder(self):
        out_dir = Path(self.out_dir_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_dir)))

    def cancel_job(self):
        if self.worker:
            self.append_log("Cancellation requested. The current model step may need to finish first.")
            self.set_status_text("Cancelling…")
            self.worker.request_cancel()

    def start_job(self):
        if not self.selected_file:
            return

        self.log_box.clear()
        self.progress_overall.setValue(0)
        self.eta_label.setText("ETA: estimating…")
        self.set_controls_enabled(False)
        self.set_status_text("Transcribing…")
        self.set_running_ui(True)
        self.save_settings()

        self.worker = TranscribeWorker(
            input_file=self.selected_file,
            model=self.model_combo.currentText(),
            out_dir=self.out_dir_path,
            use_chunking=self.chk_chunking.isChecked(),
            chunk_min=int(self.spin_chunk.value()),
            language=self.selected_language_code(),
            export_format=self.selected_export_format(),
        )
        self.worker.log.connect(self.append_log)
        self.worker.status.connect(self.set_status_text)
        self.worker.overall.connect(self.on_overall_update)
        self.worker.eta.connect(self.eta_label.setText)
        self.worker.done.connect(self.on_done)
        self.worker.error.connect(self.on_error)
        self.worker.cancelled.connect(self.on_cancelled)
        self.worker.start()

    def set_status_text(self, text: str):
        self._base_status = text.replace("…", "").replace("...", "").strip()
        self.status_label.setText(f"Status: {self._base_status}")

    def on_overall_update(self, value: int):
        self.progress_overall.setValue(value)
        self.overall_label.setText(f"Overall: {value}%")

    def on_done(self, out_dir: str):
        self.append_log(f"Done ✅ Output: {out_dir}")
        self._base_status = "Done ✅"
        self.status_label.setText("Status: Done ✅")
        self.progress_overall.setValue(100)
        self.eta_label.setText("ETA: 00:00")
        self.set_running_ui(False)
        self.set_controls_enabled(True)

    def on_error(self, message: str):
        self.append_log(f"ERROR: {message}")
        self._base_status = "Error ❌"
        self.status_label.setText("Status: Error ❌")
        self.set_running_ui(False)
        self.set_controls_enabled(True)

    def on_cancelled(self):
        self.append_log("Cancelled.")
        self._base_status = "Cancelled"
        self.status_label.setText("Status: Cancelled")
        self.set_running_ui(False)
        self.set_controls_enabled(True)

    def selected_language_code(self) -> str:
        code = self.language_combo.currentData(Qt.ItemDataRole.UserRole)
        if code is None:
            code = self.language_combo.itemData(
                self.language_combo.currentIndex(), Qt.ItemDataRole.UserRole
            )
        return str(code or "auto")

    def selected_export_format(self) -> str:
        code = self.export_combo.currentData(Qt.ItemDataRole.UserRole)
        if code is None:
            code = self.export_combo.itemData(
                self.export_combo.currentIndex(), Qt.ItemDataRole.UserRole
            )
        return str(code or "txt")

    def load_settings(self):
        old_settings = QSettings("Panos", "Panos Whisper")
        if not self.settings.contains("language") and old_settings.contains("language"):
            old_language = str(old_settings.value("language", "auto"))
            if old_language == "el":
                old_language = "auto"
            self.settings.setValue("language", old_language)

        version = self.settings.value("settings_version", 1, type=int)
        if version < SETTINGS_VERSION:
            if str(self.settings.value("language", "el")) == "el":
                self.settings.setValue("language", "auto")
            self.settings.setValue("settings_version", SETTINGS_VERSION)

        model = str(self.settings.value("model", "small"))
        language = str(self.settings.value("language", "auto"))
        export_format = str(self.settings.value("export_format", "txt"))
        chunking = self.settings.value("chunking", True, type=bool)
        chunk_min = self.settings.value("chunk_min", 10, type=int)
        out_dir = self.settings.value("out_dir", self.out_dir_path)

        model_index = self.model_combo.findText(model)
        if model_index >= 0:
            self.model_combo.setCurrentIndex(model_index)

        language_index = self.language_combo.findData(language)
        if language_index >= 0:
            self.language_combo.setCurrentIndex(language_index)

        export_index = self.export_combo.findData(export_format)
        if export_index >= 0:
            self.export_combo.setCurrentIndex(export_index)

        self.chk_chunking.setChecked(chunking)
        self.spin_chunk.setValue(int(chunk_min))
        self.out_dir_path = str(out_dir)
        self.lbl_outdir.setText(self.out_dir_path)

    def save_settings(self):
        self.settings.setValue("settings_version", SETTINGS_VERSION)
        self.settings.setValue("model", self.model_combo.currentText())
        self.settings.setValue("language", self.selected_language_code())
        self.settings.setValue("export_format", self.selected_export_format())
        self.settings.setValue("chunking", self.chk_chunking.isChecked())
        self.settings.setValue("chunk_min", int(self.spin_chunk.value()))
        self.settings.setValue("out_dir", self.out_dir_path)
