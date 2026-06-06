import sys
from pathlib import Path


def resource_path(relative_path: str) -> str:
    """Resolve asset paths for dev and PyInstaller bundles."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base = Path(meipass)
    else:
        base = Path(__file__).resolve().parent.parent
    return str(base / relative_path)


def app_base_dir() -> Path:
    """Directory containing the packaged executable or cwd in dev."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()
