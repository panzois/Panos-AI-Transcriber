from __future__ import annotations

import logging
import math
import shutil
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from app.export_formats import segments_to_srt
from app.ffmpeg_tools import ensure_ffmpeg_on_path, get_tool, run_capture, run_stream
from app.whisper_service import (
    detect_spoken_language,
    extract_segments,
    extract_text,
    language_label,
    load_whisper_model,
    transcribe,
)

logger = logging.getLogger(__name__)


class TranscribeWorker(QThread):
    log = Signal(str)
    status = Signal(str)
    overall = Signal(int)
    eta = Signal(str)
    done = Signal(str)
    error = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        input_file: str,
        model: str,
        out_dir: str,
        use_chunking: bool,
        chunk_min: int,
        language: str | None = None,
        export_format: str = "txt",
    ):
        super().__init__()
        self.input_file = input_file
        self.model_name = model
        self.out_dir = Path(out_dir)
        self.use_chunking = use_chunking
        self.chunk_seconds = int(chunk_min) * 60
        self.language = None if language in (None, "", "auto") else language
        self.export_format = export_format
        self._cancel = False
        self._proc = None

    def request_cancel(self):
        self._cancel = True
        proc = self._proc
        if proc and proc.poll() is None:
            from app.ffmpeg_tools import _terminate_process

            _terminate_process(proc)

    def is_cancelled(self) -> bool:
        return self._cancel

    def get_duration_seconds(self) -> float:
        ffprobe = get_tool("ffprobe")
        rc, out = run_capture([
            ffprobe, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            self.input_file,
        ])
        if rc != 0:
            raise RuntimeError(out)
        return float(out.strip())

    def split_to_chunks(self, chunks_dir: Path):
        ffmpeg = get_tool("ffmpeg")
        chunks_dir.mkdir(parents=True, exist_ok=True)
        out_pattern = str(chunks_dir / "chunk_%03d.mp3")
        cmd = [
            ffmpeg,
            "-hide_banner", "-nostats", "-loglevel", "error",
            "-y", "-i", self.input_file,
            "-vn", "-ac", "1", "-ar", "16000",
            "-f", "segment", "-segment_time", str(self.chunk_seconds),
            out_pattern,
        ]
        self.status.emit("Splitting audio into chunks…")
        rc, out, proc, last = run_stream(cmd, cancel_check=self.is_cancelled)
        self._proc = proc
        if self.is_cancelled():
            raise KeyboardInterrupt("Cancelled")
        if rc != 0:
            msg = "\n".join(last[-10:]) if last else out
            raise RuntimeError(f"ffmpeg failed.\n{msg}")

    @staticmethod
    def fmt_eta(seconds: float) -> str:
        seconds = int(max(0, seconds))
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        if h > 0:
            return f"ETA: {h:02d}:{m:02d}:{s:02d}"
        return f"ETA: {m:02d}:{s:02d}"

    def _write_outputs(self, stem: str, text: str, segments: list[dict]) -> None:
        write_txt = self.export_format in ("txt", "both")
        write_srt = self.export_format in ("srt", "both")

        if write_txt:
            out_txt = self.out_dir / f"{stem}.txt"
            out_txt.write_text(text + "\n", encoding="utf-8")

        if write_srt:
            out_srt = self.out_dir / f"{stem}.srt"
            out_srt.write_text(segments_to_srt(segments), encoding="utf-8")

    def _cleanup_chunks(self, chunks_dir: Path) -> None:
        if chunks_dir.exists():
            shutil.rmtree(chunks_dir, ignore_errors=True)

    def run(self):
        try:
            ensure_ffmpeg_on_path()
            self.out_dir.mkdir(parents=True, exist_ok=True)

            in_stem = Path(self.input_file).stem
            for ext in (".txt", ".srt"):
                existing = self.out_dir / f"{in_stem}{ext}"
                if existing.exists():
                    existing.unlink()

            self.status.emit("Loading model…")
            model = load_whisper_model(self.model_name)

            self.status.emit("Reading duration…")
            total_sec = self.get_duration_seconds()

            if self.language:
                effective_language = self.language
                self.log.emit(f"Language: {language_label(effective_language)} (selected in app)")
            else:
                self.status.emit("Detecting language…")
                effective_language = detect_spoken_language(model, self.input_file)
                self.log.emit(
                    f"Language: {language_label(effective_language)} (auto-detected from audio)"
                )

            if not self.use_chunking:
                self.overall.emit(0)
                self.eta.emit("ETA: estimating…")
                self.status.emit("Transcribing…")
                if self.is_cancelled():
                    raise KeyboardInterrupt("Cancelled")

                result = transcribe(model, self.input_file, effective_language)
                self._write_outputs(in_stem, extract_text(result), extract_segments(result))
                self.overall.emit(100)
                self.eta.emit("ETA: 00:00")
                self.done.emit(str(self.out_dir))
                return

            chunk_sec = self.chunk_seconds
            planned = max(1, math.ceil(total_sec / chunk_sec))
            self.log.emit(f"Splitting into ~{chunk_sec // 60} min chunks (~{planned} chunks)…")

            chunks_dir = self.out_dir / "_chunks"
            self.split_to_chunks(chunks_dir)
            chunks = sorted(chunks_dir.glob("chunk_*.mp3"))
            total_chunks = max(1, len(chunks))

            all_text_parts: list[str] = []
            all_segments: list[dict] = []
            start_all = time.time()

            for i, chunk in enumerate(chunks, start=1):
                if self.is_cancelled():
                    raise KeyboardInterrupt("Cancelled")

                audio_done_before = (i - 1) * chunk_sec
                processed_audio = min(total_sec, i * chunk_sec)
                time_offset = audio_done_before

                self.status.emit(f"Processing chunk {i}/{total_chunks}")
                self.log.emit(f"Processing chunk {i}/{total_chunks} • {chunk.name}")
                self.overall.emit(int((audio_done_before / max(1e-6, total_sec)) * 100))
                self.eta.emit("ETA: estimating…")

                result = transcribe(model, str(chunk), effective_language)
                text = extract_text(result)
                if text:
                    all_text_parts.append(text)

                for segment in extract_segments(result):
                    shifted = dict(segment)
                    shifted["start"] = float(segment.get("start", 0.0)) + time_offset
                    shifted["end"] = float(segment.get("end", 0.0)) + time_offset
                    all_segments.append(shifted)

                overall_frac = processed_audio / max(1e-6, total_sec)
                self.overall.emit(int(overall_frac * 100))

                elapsed = max(1e-6, time.time() - start_all)
                speed = processed_audio / elapsed
                remaining = max(0.0, total_sec - processed_audio)
                self.eta.emit(self.fmt_eta(remaining / max(1e-6, speed)))

            combined_text = "\n".join(all_text_parts)
            self._write_outputs(in_stem, combined_text, all_segments)
            self._cleanup_chunks(chunks_dir)

            self.overall.emit(100)
            self.eta.emit("ETA: 00:00")
            self.done.emit(str(self.out_dir))

        except KeyboardInterrupt:
            self.cancelled.emit()
        except Exception as exc:
            logger.exception("Transcription failed")
            self.error.emit(str(exc))
