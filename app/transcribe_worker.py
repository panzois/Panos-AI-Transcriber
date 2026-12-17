from __future__ import annotations

import logging
import math
import shutil
import tempfile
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

    def _raise_if_cancelled(self) -> None:
        if self.is_cancelled():
            raise KeyboardInterrupt("Cancelled")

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
        try:
            rc, out, _, last = run_stream(
                cmd,
                cancel_check=self.is_cancelled,
                on_started=lambda proc: setattr(self, "_proc", proc),
            )
        finally:
            self._proc = None

        self._raise_if_cancelled()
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

    def _requested_extensions(self) -> tuple[str, ...]:
        if self.export_format == "both":
            return (".txt", ".srt")
        if self.export_format == "srt":
            return (".srt",)
        return (".txt",)

    def _stage_outputs(
        self,
        job_dir: Path,
        stem: str,
        text: str,
        segments: list[dict],
    ) -> list[tuple[Path, Path]]:
        """Write outputs in a private job directory before publishing them."""
        staged: list[tuple[Path, Path]] = []
        for extension in self._requested_extensions():
            staged_path = job_dir / f"{stem}{extension}"
            final_path = self.out_dir / f"{stem}{extension}"
            if extension == ".txt":
                staged_path.write_text(text + "\n", encoding="utf-8")
            else:
                staged_path.write_text(segments_to_srt(segments), encoding="utf-8")
            staged.append((staged_path, final_path))
        return staged

    def _publish_outputs(self, stem: str, staged: list[tuple[Path, Path]]) -> None:
        """Replace final outputs only after the transcription completed successfully."""
        for staged_path, _ in staged:
            if not staged_path.exists():
                raise FileNotFoundError(f"Staged output missing: {staged_path.name}")

        for staged_path, final_path in staged:
            staged_path.replace(final_path)

        requested = set(self._requested_extensions())
        for extension in (".txt", ".srt"):
            if extension not in requested:
                stale_output = self.out_dir / f"{stem}{extension}"
                if stale_output.exists():
                    stale_output.unlink()

    @staticmethod
    def _cleanup_job_dir(job_dir: Path | None) -> None:
        if job_dir and job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)

    def run(self):
        job_dir: Path | None = None
        try:
            ensure_ffmpeg_on_path()
            self.out_dir.mkdir(parents=True, exist_ok=True)
            job_dir = Path(tempfile.mkdtemp(prefix=".panos-transcriber-", dir=self.out_dir))

            in_stem = Path(self.input_file).stem

            self.status.emit("Loading model…")
            model = load_whisper_model(self.model_name)
            self._raise_if_cancelled()

            self.status.emit("Reading duration…")
            total_sec = self.get_duration_seconds()
            self._raise_if_cancelled()

            if self.language:
                effective_language = self.language
                self.log.emit(f"Language: {language_label(effective_language)} (selected in app)")
            else:
                self.status.emit("Detecting language…")
                effective_language = detect_spoken_language(model, self.input_file)
                self._raise_if_cancelled()
                self.log.emit(
                    f"Language: {language_label(effective_language)} (auto-detected from audio)"
                )

            if not self.use_chunking:
                self.overall.emit(0)
                self.eta.emit("ETA: estimating…")
                self.status.emit("Transcribing…")
                self._raise_if_cancelled()

                result = transcribe(model, self.input_file, effective_language)
                self._raise_if_cancelled()
                staged = self._stage_outputs(
                    job_dir,
                    in_stem,
                    extract_text(result),
                    extract_segments(result),
                )
                self._publish_outputs(in_stem, staged)
                self.overall.emit(100)
                self.eta.emit("ETA: 00:00")
                self.done.emit(str(self.out_dir))
                return

            chunk_sec = self.chunk_seconds
            planned = max(1, math.ceil(total_sec / chunk_sec))
            self.log.emit(f"Splitting into ~{chunk_sec // 60} min chunks (~{planned} chunks)…")

            chunks_dir = job_dir / "chunks"
            self.split_to_chunks(chunks_dir)
            chunks = sorted(chunks_dir.glob("chunk_*.mp3"))
            if not chunks:
                raise RuntimeError("FFmpeg did not create any audio chunks.")
            total_chunks = len(chunks)

            all_text_parts: list[str] = []
            all_segments: list[dict] = []
            start_all = time.time()

            for i, chunk in enumerate(chunks, start=1):
                self._raise_if_cancelled()

                audio_done_before = (i - 1) * chunk_sec
                processed_audio = min(total_sec, i * chunk_sec)
                time_offset = audio_done_before

                self.status.emit(f"Processing chunk {i}/{total_chunks}")
                self.log.emit(f"Processing chunk {i}/{total_chunks} • {chunk.name}")
                self.overall.emit(int((audio_done_before / max(1e-6, total_sec)) * 100))
                self.eta.emit("ETA: estimating…")

                result = transcribe(model, str(chunk), effective_language)
                self._raise_if_cancelled()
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
            staged = self._stage_outputs(job_dir, in_stem, combined_text, all_segments)
            self._publish_outputs(in_stem, staged)

            self.overall.emit(100)
            self.eta.emit("ETA: 00:00")
            self.done.emit(str(self.out_dir))

        except KeyboardInterrupt:
            self.cancelled.emit()
        except Exception as exc:
            logger.exception("Transcription failed")
            self.error.emit(str(exc))
        finally:
            self._proc = None
            self._cleanup_job_dir(job_dir)
