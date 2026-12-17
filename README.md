# Panos AI Transcriber

Local AI transcription desktop application for macOS and Windows.

**Developed by Panagiotis Zois**  
MSc in Information & Communication Technology

## Overview

Panos AI Transcriber turns audio and video files into text or SRT subtitles by running OpenAI Whisper on the user's computer. It is a portfolio project focused on applied AI integration, background job processing, operational reliability, and cross-platform desktop packaging.

The application is intended for recordings such as interviews, meetings, research notes, and other workflows where local processing is preferable to uploading media to a transcription API.

## Core capabilities

- Local speech-to-text inference with OpenAI Whisper
- Audio and video input through file selection or drag and drop
- Automatic language detection or manual language selection
- Chunk-based processing for long recordings
- Background processing with progress and ETA updates
- Cancellation and job-state feedback
- Plain text and SRT subtitle export
- Standalone macOS and Windows builds

## Privacy model

Audio processing and transcription run locally. The application does not upload media or transcripts to an external transcription API.

The selected Whisper model may need to be downloaded the first time it is used. After the model is available in the local Whisper cache, transcription can run offline.

During a job, temporary audio chunks are stored in a private job directory inside the selected output folder. The directory is removed after completion, cancellation, or error. Final TXT and SRT files are written only after transcription completes successfully.

## Architecture

```mermaid
flowchart TD
    UI[PySide6 interface] --> Worker[Background transcription worker]
    Worker --> Media[FFmpeg and FFprobe]
    Worker --> Whisper[Local Whisper model]
    Worker --> Stage[Private temporary job directory]
    Stage --> Output[TXT and SRT outputs]
```

The codebase separates five responsibilities:

1. **User interface** — file selection, settings, progress, and job controls.
2. **Job orchestration** — chunk scheduling, ETA calculation, cancellation, and lifecycle handling.
3. **AI integration** — model loading, language detection, and transcription.
4. **Media processing** — FFmpeg discovery, duration reading, and audio segmentation.
5. **Output handling** — staged writes followed by publication of completed TXT and SRT files.

## Technology stack

- Python 3.11
- PySide6
- OpenAI Whisper
- FFmpeg and FFprobe
- PyInstaller
- pytest and Ruff
- GitHub Actions

## Release status

The latest packaged release is **v1.1.0**, with standalone builds for macOS and Windows x64. The `main` branch also contains post-release improvements, including the modular application structure, automatic language detection, SRT export, tests, and CI.

Download packaged builds from [GitHub Releases](https://github.com/panzois/Panos-AI-Transcriber/releases).

## Development setup

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m app.main
```

FFmpeg must be available on the development machine. Packaged releases bundle the required FFmpeg and FFprobe binaries.

Run the quality checks:

```bash
ruff check app tests
pytest -q
```

Build the macOS application locally:

```bash
./scripts/build_macos.sh
```

Windows and macOS release workflows are stored under `.github/workflows`.

## Hardware and performance

Transcription speed depends on the selected Whisper model and the available CPU, GPU, and memory. Smaller models are faster and require fewer resources; larger models may improve accuracy but can be impractical on older hardware.

The application follows a CPU-compatible execution path so it can run on systems without a supported GPU. Performance benchmarking across hardware tiers is planned for a future release.

## Current limitations

- Cancellation is immediate during FFmpeg processing but may need to wait for the current Whisper inference step to finish.
- Whisper model files are downloaded separately and are not included in the application package.
- macOS and Windows packages are not currently code-signed or notarized.
- The application processes one media file per job.
- Speaker diarization is not included.

## Roadmap

- Release the current `main` improvements as v1.2.0
- Add repeatable hardware and model benchmarks
- Expand orchestration and cleanup test coverage
- Add multi-file batch processing
- Add a short visual product demo

## Business and learning value

This project demonstrates how an AI model can be embedded in a complete operational workflow rather than used as an isolated script. It combines local data processing, long-running job visibility, failure handling, desktop delivery, and cross-platform packaging.

The project is also a learning platform for understanding Python application structure, AI model integration, testing, build automation, and the trade-offs between privacy, performance, and usability.

## License

MIT License
