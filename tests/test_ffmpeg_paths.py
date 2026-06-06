import os
import sys
from pathlib import Path
from unittest.mock import patch

from app.ffmpeg_tools import bundled_paths_for_tool


def test_bundled_paths_returns_path_objects():
    paths = bundled_paths_for_tool("ffmpeg")
    assert len(paths) >= 1
    assert all(isinstance(p, Path) for p in paths)


def test_bundled_paths_include_macos_bundle_locations():
    with patch.object(sys, "platform", "darwin"), patch.object(os, "name", "posix"), patch.object(
        sys, "executable", "/Applications/App.app/Contents/MacOS/App"
    ), patch.object(sys, "frozen", True, create=True):
        paths = bundled_paths_for_tool("ffmpeg")
        joined = " ".join(str(p) for p in paths)
        assert "Resources/ffmpeg" in joined
        assert "MacOS/ffmpeg" in joined
        assert "Frameworks/ffmpeg" in joined
