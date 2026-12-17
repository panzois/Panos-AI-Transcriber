from __future__ import annotations

import logging
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.paths import resource_path

logger = logging.getLogger(__name__)

APP_ID = "Panos.AITranscriber.1.0"
APP_NAME = "Panos AI Transcriber"
LOGO_ASSET = "assets/panos_whisper_logo_last.png"


def logo_path() -> str:
    return resource_path(LOGO_ASSET)


def icon_path() -> str:
    if sys.platform == "darwin":
        return resource_path("assets/panos_whisper_logo_last.icns")
    if sys.platform == "win32":
        return resource_path("assets/panos_whisper_logo_last.ico")
    return logo_path()


def _set_windows_app_user_model_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError) as exc:
        logger.debug("Could not set Windows AppUserModelID: %s", exc)


def _set_macos_process_name() -> None:
    """Best-effort rename when running via `python -m app.main` (Dock may still say Python)."""
    if sys.platform != "darwin":
        return
    try:
        from Foundation import NSProcessInfo

        NSProcessInfo.processInfo().setProcessName_(APP_NAME)
    except ImportError:
        logger.debug("Foundation not available for process rename")


def _set_macos_dock_icon(path: str) -> None:
    if sys.platform != "darwin":
        return
    try:
        from AppKit import NSApplication, NSImage
    except ImportError:
        logger.debug("AppKit not available; dock icon needs a built .app or pyobjc")
        return

    image = NSImage.alloc().initWithContentsOfFile_(path)
    if image is not None:
        NSApplication.sharedApplication().setApplicationIconImage_(image)


def apply_app_branding(app: QApplication) -> None:
    """Set dock/taskbar icon for dev runs and packaged builds."""
    _set_windows_app_user_model_id()

    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("Panos")

    icon = QIcon(icon_path())
    if icon.isNull():
        icon = QIcon(logo_path())
    if not icon.isNull():
        app.setWindowIcon(icon)

    if sys.platform == "darwin":
        _set_macos_process_name()
        _set_macos_dock_icon(icon_path())
