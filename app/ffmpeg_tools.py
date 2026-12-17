from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

logger = logging.getLogger(__name__)


def bundled_paths_for_tool(name: str) -> list[Path]:
    """Return possible absolute paths for a bundled ffmpeg/ffprobe binary."""
    paths: list[Path] = []
    frozen = getattr(sys, "frozen", False)
    exe_dir = Path(sys.executable).resolve().parent if frozen else Path.cwd()

    if frozen and sys.platform == "darwin":
        contents_dir = exe_dir.parent
        for sub in ("Resources", "MacOS", "Frameworks"):
            paths.append(contents_dir / sub / name)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            paths.append(Path(meipass) / name)

    if os.name == "nt":
        if name.lower().endswith(".exe"):
            paths.append(exe_dir / name)
        else:
            paths.append(exe_dir / f"{name}.exe")
            paths.append(exe_dir / name)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            if name.lower().endswith(".exe"):
                paths.append(Path(meipass) / name)
            else:
                paths.append(Path(meipass) / f"{name}.exe")
                paths.append(Path(meipass) / name)
    else:
        paths.append(exe_dir / name)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            paths.append(Path(meipass) / name)

    return paths


def get_tool(name: str) -> str:
    """Find ffmpeg/ffprobe: bundled binary first, then PATH."""
    for p in bundled_paths_for_tool(name):
        try:
            if p.exists() and p.is_file():
                return str(p)
        except OSError as exc:
            logger.debug("Cannot access %s: %s", p, exc)

    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt" and not name.lower().endswith(".exe"):
        found = shutil.which(f"{name}.exe")
        if found:
            return found

    if sys.platform == "darwin":
        for candidate in (
            Path(f"/opt/homebrew/bin/{name}"),
            Path(f"/usr/local/bin/{name}"),
            Path.home() / ".local/bin" / name,
        ):
            if candidate.exists():
                return str(candidate)

    if name in ("ffmpeg", "ffprobe", "ffmpeg.exe", "ffprobe.exe"):
        raise FileNotFoundError(
            f"{name} not found.\n\n"
            "This app requires FFmpeg.\n"
            "- Windows: put ffmpeg.exe & ffprobe.exe next to the app .exe\n"
            "- macOS: bundle ffmpeg inside the .app or install via Homebrew\n"
        )
    raise FileNotFoundError(f"{name} not found.")


def ensure_ffmpeg_on_path() -> bool:
    """Prepend bundled ffmpeg directories to PATH when frozen."""
    if not getattr(sys, "frozen", False):
        return False

    exe_dir = Path(sys.executable).resolve().parent
    if os.name == "nt":
        os.environ["PATH"] = str(exe_dir) + os.pathsep + os.environ.get("PATH", "")
        return True

    if sys.platform == "darwin":
        contents_dir = exe_dir.parent
        prefix = os.pathsep.join([
            str(contents_dir / "Resources"),
            str(contents_dir / "MacOS"),
        ])
        os.environ["PATH"] = prefix + os.pathsep + os.environ.get("PATH", "")
        return True

    return False


def run_capture(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.run(\n        cmd,\n        check=False,\n        stdout=subprocess.PIPE,\n        stderr=subprocess.STDOUT,\n        text=True,\n    )
    return proc.returncode, proc.stdout


def run_stream(cmd, on_line=None, cancel_check=None, on_started=None):
    """Run a command, expose its process immediately, and stream output lines."""
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )
    if on_started:
        on_started(proc)

    full: list[str] = []
    last_lines: list[str] = []
    try:
        for line in proc.stdout:
            raw = line.rstrip()
            full.append(line)
            if raw.strip():
                last_lines.append(raw)
                last_lines = last_lines[-25:]
            if raw.strip() and on_line:
                on_line(raw)
            if cancel_check and cancel_check():
                _terminate_process(proc)
                break
    finally:
        try:
            proc.stdout.close()
        except OSError:
            pass

    return proc.wait(), "".join(full), proc, last_lines


def _terminate_process(proc: subprocess.Popen) -> None:
    try:
        proc.terminate()
        time.sleep(0.2)
        if proc.poll() is None:
            proc.kill()
    except OSError as exc:
        logger.debug("Failed to terminate process: %s", exc)
