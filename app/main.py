import logging
import os
import sys

from PySide6.QtWidgets import QApplication

from app.branding import apply_app_branding
from app.main_window import MainWindow
from app.single_instance import ensure_single_instance

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def configure_stdio() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)


def main() -> int:
    configure_stdio()
    configure_logging()

    if sys.platform == "win32":
        from app.branding import _set_windows_app_user_model_id

        _set_windows_app_user_model_id()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    apply_app_branding(app)

    server_name = (
        f"com.panos.ai-transcriber.instance.{os.getuid()}"
        if hasattr(os, "getuid")
        else "com.panos.ai-transcriber.instance"
    )

    is_primary, server = ensure_single_instance(server_name)
    if not is_primary:
        return 0

    window = MainWindow()
    window.show()

    def on_new_connection():
        connection = server.nextPendingConnection()
        if connection:
            connection.readAll()
            connection.disconnectFromServer()
        window.show()
        window.raise_()
        window.activateWindow()

    server.newConnection.connect(on_new_connection)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
