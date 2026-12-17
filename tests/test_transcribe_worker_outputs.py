from pathlib import Path

from app.transcribe_worker import TranscribeWorker


def make_worker(tmp_path: Path, export_format: str = "txt") -> TranscribeWorker:
    return TranscribeWorker(
        input_file="sample.mp3",
        model="tiny",
        out_dir=str(tmp_path),
        use_chunking=False,
        chunk_min=10,
        export_format=export_format,
    )


def test_staging_does_not_replace_existing_output(tmp_path):
    existing = tmp_path / "sample.txt"
    existing.write_text("previous transcript\n", encoding="utf-8")
    job_dir = tmp_path / ".job"
    job_dir.mkdir()
    worker = make_worker(tmp_path)

    staged = worker._stage_outputs(job_dir, "sample", "new transcript", [])

    assert existing.read_text(encoding="utf-8") == "previous transcript\n"
    assert staged[0][0].read_text(encoding="utf-8") == "new transcript\n"


def test_publish_replaces_output_after_success(tmp_path):
    existing = tmp_path / "sample.txt"
    existing.write_text("previous transcript\n", encoding="utf-8")
    job_dir = tmp_path / ".job"
    job_dir.mkdir()
    worker = make_worker(tmp_path)

    staged = worker._stage_outputs(job_dir, "sample", "new transcript", [])
    worker._publish_outputs("sample", staged)

    assert existing.read_text(encoding="utf-8") == "new transcript\n"


def test_publish_both_outputs_and_preserves_srt_timestamps(tmp_path):
    job_dir = tmp_path / ".job"
    job_dir.mkdir()
    worker = make_worker(tmp_path, export_format="both")
    segments = [{"start": 0.5, "end": 1.0, "text": "Hello"}]

    staged = worker._stage_outputs(job_dir, "sample", "Hello", segments)
    worker._publish_outputs("sample", staged)

    assert (tmp_path / "sample.txt").read_text(encoding="utf-8") == "Hello\n"
    assert "00:00:00,500 --> 00:00:01,000" in (tmp_path / "sample.srt").read_text(
        encoding="utf-8"
    )


def test_publish_removes_stale_unselected_format(tmp_path):
    stale_srt = tmp_path / "sample.srt"
    stale_srt.write_text("old subtitles", encoding="utf-8")
    job_dir = tmp_path / ".job"
    job_dir.mkdir()
    worker = make_worker(tmp_path, export_format="txt")

    staged = worker._stage_outputs(job_dir, "sample", "new transcript", [])
    worker._publish_outputs("sample", staged)

    assert not stale_srt.exists()


def test_cleanup_removes_private_job_directory(tmp_path):
    job_dir = tmp_path / ".panos-transcriber-test"
    job_dir.mkdir()
    (job_dir / "chunk.mp3").write_bytes(b"temporary audio")

    TranscribeWorker._cleanup_job_dir(job_dir)

    assert not job_dir.exists()
