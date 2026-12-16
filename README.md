# Meet Recorder 🎥

A lightweight, local-first Windows application for recording Google Meet sessions (audio + screen) and generating detailed AI-powered summaries with screenshot references.

## Features

- **System Audio Capture**: Records ALL system audio via WASAPI loopback - works with speakers, earphones, headphones, Bluetooth devices
- **Screen Recording**: Captures Google Meet browser tab/window using ffmpeg gdigrab
- **8+ Hour Recording**: Segmented recording (30-min chunks) with automatic disk space monitoring
- **Local-First**: No bots joining meetings, no cloud dependencies for recording
- **AI Summarization**: Local transcription (Whisper.cpp) + LLM summarization (Ollama) with screenshot references
- **Multiple Output Formats**: Markdown, HTML (interactive), JSON reports
- **Modern GUI**: CustomTkinter interface with system tray support
- **Hotkeys**: Global keyboard shortcuts (Ctrl+R to record, Ctrl+S to stop)

## Requirements

- **Windows 10/11** (tested on Windows 11)
- **ffmpeg** (for recording) - `winget install --id Gyan.FFmpeg -e`
- **Ollama** (for AI summarization) - Download from [ollama.ai](https://ollama.ai)
- **Python 3.10+** (for development)

## Quick Start

### Option 1: Download Executable (Recommended)
1. Download `MeetRecorder.exe` from releases
2. Install ffmpeg: `winget install --id Gyan.FFmpeg -e`
3. Install Ollama from [ollama.ai](https://ollama.ai) and pull a model: `ollama pull llama3.2`
4. Run `MeetRecorder.exe`

### Option 2: Run from Source
```bash
# Clone or navigate to the meet_recorder folder
cd meet_recorder

# Install dependencies
pip install -r requirements.txt

# Install ffmpeg (required)
winget install --id Gyan.FFmpeg -e

# Install Ollama and pull model
# Download from https://ollama.ai
ollama pull llama3.2

# Run GUI
python main.py
```

### Option 3: Build Executable (Creates Desktop Shortcut Automatically)
```bash
cd meet_recorder
build.bat
# Creates dist/MeetRecorder.exe AND desktop shortcut "Meet Recorder.lnk"
```

The build script automatically creates a desktop shortcut. If you need to create it manually later:
```bash
cd meet_recorder
create_shortcut.bat
```

## Quick Launch

| Method | Action |
|--------|--------|
| **Desktop Shortcut** | Double-click `Meet Recorder.lnk` on desktop |
| **Start Menu** | Pin `MeetRecorder.exe` to Start (right-click → Pin to Start) |
| **Taskbar** | Pin to taskbar (right-click running app → Pin to taskbar) |
| **Hotkey (Record)** | `Ctrl+R` (global, works from anywhere) |
| **Hotkey (Stop)** | `Ctrl+S` (global) |
| **Command Line** | `python -m meet_recorder.main` |

## Usage

### Recording a Meeting

1. **Open Google Meet** in your browser (Chrome, Edge, Firefox)
2. **Launch Meet Recorder**
3. **Select the Meet window** from the dropdown (auto-detects Meet tabs)
4. **Click "● Start Recording"** or press `Ctrl+R`
5. **Join your meeting** - audio and screen will be recorded
6. **Click "■ Stop"** or press `Ctrl+S` when done

### Recording Settings

| Setting | Recommended | Description |
|---------|-------------|-------------|
| Quality | Medium (10fps, CRF 28, 720p) | Balance of quality and file size |
| Segment | 30 minutes | Auto-split for manageable files |
| Audio | Default (System Loopback) | Captures ALL system audio |
| Mouse | Enabled | Shows mouse cursor in recording |

### After Recording: Summarization

1. Go to **Recordings** tab
2. Click **📝 Summarize** on any recording
3. Wait for processing (transcription → frames → AI summary)
4. View **Summary** in the detail panel
5. Click **📄 View Full Report** for interactive HTML report

### Summary Features

- **Executive Summary**: 2-3 paragraph overview
- **Topic Timeline**: Each topic with timestamps, key points, screenshots
- **Action Items**: Homework, assignments, decisions
- **Key Quotes**: Notable statements with speaker attribution
- **Screenshots**: Visual references embedded in report
- **Participants**: Speaking time analysis

## CLI Usage

```bash
# Record for 1 hour
python main.py record --duration 3600 --output ./my_recordings

# Summarize existing recording
python main.py summarize --input ./recordings/session_metadata.json

# Test recording (10 seconds)
python main.py test recorder --duration 10

# Test transcription
python main.py test transcriber --model base --file audio.wav
```

## Configuration

Settings are stored in `%APPDATA%\MeetRecorder\config.yaml` and can be modified via the **Settings** tab or by editing the file directly.

### Key Settings

```yaml
recording:
  output_dir: "./recordings"      # Where recordings are saved
  segment_minutes: 30             # Segment duration
  video_fps: 10                   # Frame rate
  video_crf: 28                   # Quality (lower = better)
  video_max_width: 1280           # Max resolution width

transcription:
  model: "base"                   # tiny/base/small/medium/large-v3
  device: "auto"                  # auto/cpu/cuda
  compute_type: "int8"            # int8/float16/float32

summarization:
  ollama_host: "http://localhost:11434"
  model: "llama3.2"               # Ollama model name
  frame_interval: 30              # Screenshot interval (seconds)
  auto_summarize: false           # Auto-summarize after recording

gui:
  theme: "system"                 # system/light/dark
  minimize_to_tray: true
  hotkey_record: "ctrl+r"
  hotkey_stop: "ctrl+s"
```

## Output Structure

```
recordings/
├── 20240115_100000_000.mp4      # Segment 1
├── 20240115_100000_001.mp4      # Segment 2
├── 20240115_100000_metadata.json # Recording metadata
├── 20240115_100000_frames/       # Extracted frames
│   ├── frame_000000.jpg
│   ├── frame_000030.jpg
│   └── contact_sheet.jpg
└── 20240115_100000_summary/      # AI Summary reports
    ├── 20240115_100000_summary.json
    ├── 20240115_100000_summary.md
    ├── 20240115_100000_summary.html
    └── screenshots/              # Copied screenshots for report
```

## Performance Tips

### For 8-Hour Recording (School Day)
- **Disk Space**: Ensure 10+ GB free (Medium quality ~2-3 GB/hour)
- **Quality**: Use "Medium" preset (10fps, CRF 28) for balance
- **Segments**: 30-minute segments for easier management
- **Transcription**: Run overnight - "base" model takes ~0.5x realtime

### Recommended Models

| Model | Speed | Accuracy | VRAM | Best For |
|-------|-------|----------|------|----------|
| tiny | ~10x | Low | 1 GB | Quick tests |
| base | ~5x | Good | 1.5 GB | **Recommended** |
| small | ~3x | Better | 2.5 GB | Better accuracy |
| medium | ~1.5x | High | 5 GB | Important meetings |
| large-v3 | ~1x | Highest | 10 GB | Maximum accuracy |

## Building from Source

### Prerequisites
```bash
# Install build dependencies
pip install pyinstaller
```

### Build Process
```bash
# Run build script (creates executable and desktop shortcut)
build.bat

# Output: dist/MeetRecorder.exe
# Copy entire dist/MeetRecorder folder to distribute
```

### Build Configuration

The build uses `meet_recorder.spec` which configures:
- **Hidden imports**: faster_whisper, ollama, customtkinter, yaml, loguru, and all dependencies
- **Bundled ffmpeg**: Includes ffmpeg.exe from `assets/ffmpeg/` if present, otherwise uses system ffmpeg
- **Icon**: Uses `assets/icon.ico`
- **Single directory mode**: Outputs `dist/MeetRecorder/` folder with all dependencies
- **UAC manifest**: Configured for audio capture permissions (no admin required)
- **Excludes**: Removes unnecessary modules (matplotlib, torch, pandas, etc.) to reduce size

### Adding Bundled ffmpeg (for offline builds)
```bash
# Create ffmpeg folder
mkdir assets\ffmpeg

# Download ffmpeg from https://www.gyan.dev/ffmpeg/builds/
# Extract ffmpeg.exe and ffprobe.exe to assets\ffmpeg\
# Re-run build.bat
```

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    MeetRecorderApp                       │
│  ┌─────────┐ ┌────────────┐ ┌──────────┐               │
│  │ Record  │ │ Recordings │ │ Settings │  (Tabs)       │
│  └────┬────┘ └─────┬──────┘ └────┬─────┘               │
└───────┼─────────────┼─────────────┼────────────────────┘
        │             │             │
        ▼             ▼             ▼
┌─────────────────────────────────────────────────────────┐
│                      Core Services                       │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────────┐    │
│  │ MeetRecorder│ │ Summarizer  │ │ ConfigManager   │    │
│  │  (ffmpeg)   │ │  Pipeline   │ │   (YAML)        │    │
│  └─────────────┘ └─────────────┘ └─────────────────┘    │
└───────┬─────────────┬─────────────┬─────────────────────┘
        │             │             │
        ▼             ▼             ▼
┌─────────────────────────────────────────────────────────┐
│                    External Tools                        │
│  ┌─────────┐ ┌──────────────┐ ┌────────┐ ┌───────────┐  │
│  │  ffmpeg │ │ faster-whisper│ │ Ollama │ │CustomTkint│  │
│  └─────────┘ └──────────────┘ └────────┘ └───────────┘  │
└─────────────────────────────────────────────────────────┘
```

## Troubleshooting

### "No Google Meet window found"
- Open Google Meet in a browser tab
- Click "🔄 Refresh" in the window selector
- Or click "🎯 Auto-Detect Meet"

### "Audio not recording"
- Ensure ffmpeg is installed: `ffmpeg -version`
- Try different audio device in Settings
- Windows: Allow microphone access for the app

### "Ollama connection failed"
- Start Ollama: `ollama serve`
- Check model is pulled: `ollama list`
- Verify host in Settings (default: http://localhost:11434)

### "Out of disk space"
- Recording auto-pauses at 2 GB free
- Clean up old recordings from Recordings tab
- Lower quality preset in Settings

### "Transcription slow/failed"
- Use smaller model (tiny/base)
- Ensure sufficient RAM (4GB+ for base model)
- Check GPU drivers if using CUDA

## Privacy & Security

- **100% Local**: No data leaves your machine
- **No Cloud APIs**: Uses local Whisper.cpp and Ollama
- **School Safe**: Suitable for educational content
- **No Telemetry**: No tracking or analytics

## License

MIT License - Feel free to use for personal/educational purposes.

## Contributing

1. Fork the repository
2. Create feature branch
3. Make changes
4. Submit PR

## Support

For issues:
1. Check [Troubleshooting](#troubleshooting)
2. Check logs in `%LOCALAPPDATA%\MeetRecorder\logs\meet_recorder.log`
3. Open GitHub issue with logs and steps to reproduce

---

**Built with**: Python, ffmpeg, Whisper.cpp, Ollama, CustomTkinter