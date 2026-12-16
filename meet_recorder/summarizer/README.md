# Meet Recorder - Summarization Pipeline

Complete AI-powered meeting summarization pipeline for Google Meet recordings.

## Features

- **Transcription**: Uses `faster-whisper` (Whisper.cpp) for fast, accurate speech-to-text
- **Frame Extraction**: Extracts screenshots at intervals and on scene changes using ffmpeg
- **AI Summarization**: Uses local Ollama LLMs (llama3.2, phi3, mistral, etc.) for intelligent summaries
- **Report Generation**: Produces Markdown, HTML (interactive), and JSON reports with embedded screenshots

## Architecture

```
Video File
    │
    ├──► Audio Extraction (ffmpeg) ──► Transcription (faster-whisper)
    │                                         │
    ├──► Frame Extraction (ffmpeg) ──────────►│
    │                                         ▼
    │                                 LLM Summarization (Ollama)
    │                                         │
    └────────────────────────────────────────►│
                                              ▼
                                      Report Generation
                                      (Markdown, HTML, JSON)
```

## Components

### 1. Transcriber (`transcriber.py`)
- Models: `tiny`, `base`, `small`, `medium`, `large-v3`
- Output: JSON with segments `{start, end, text, confidence, speaker}`
- Chunked processing for long recordings
- Speaker diarization support (optional)

### 2. Frame Extractor (`frame_extractor.py`)
- Extract frames every N seconds OR on scene change
- Output: JPEG, max 720px width
- Generates contact sheet (thumbnail grid)
- Metadata: timestamp, segment index

### 3. LLM Summarizer (`llm_summarizer.py`)
- Uses Ollama local LLMs
- Structured output: executive summary, topics, action items, participants
- Screenshot references in summary: `At 00:15:23 [screenshot_001.jpg]...`
- Chunked processing for long transcripts

### 4. Report Generator (`report_generator.py`)
- **Markdown**: Human-readable with image references
- **HTML**: Interactive with collapsible sections, lightbox for images
- **JSON**: Machine-readable complete data
- Copies screenshots to report folder

### 5. Pipeline Orchestrator (`pipeline.py`)
- Complete end-to-end workflow
- Progress callbacks for UI integration
- Configurable via Python or YAML
- Temp file management

## Installation

```bash
# Install dependencies
pip install faster-whisper ollama pyyaml pillow

# Install Ollama (if not already)
# See: https://ollama.ai

# Pull a model
ollama pull llama3.2
```

## Usage

### Command Line

```bash
# Basic usage
python -m meet_recorder.summarizer.test_pipeline meeting.mp4 ./output

# With options
python -m meet_recorder.summarizer.test_pipeline meeting.mp4 ./output \
    --model base \
    --llm-model llama3.2 \
    --interval 30

# Skip frames (faster)
python -m meet_recorder.summarizer.test_pipeline meeting.mp4 ./output --no-frames

# Keep temp files for debugging
python -m meet_recorder.summarizer.test_pipeline meeting.mp4 ./output --keep-temp
```

### Python API

```python
from meet_recorder.summarizer import SummarizationPipeline, PipelineConfig
from pathlib import Path

# Simple one-shot
result = SummarizationPipeline.run_simple(
    video_path=Path("meeting.mp4"),
    output_dir=Path("./output"),
    whisper_model="base",
    ollama_model="llama3.2",
    frame_interval=30,
)

# Or with full config and progress callback
config = PipelineConfig(
    video_path=Path("meeting.mp4"),
    output_dir=Path("./output"),
    whisper_model="base",
    ollama_model="llama3.2",
    frame_interval=30,
)

def progress(stage, percent, message):
    print(f"[{stage.value}] {percent:.0f}% - {message}")

pipeline = SummarizationPipeline(config, progress_callback=progress)
result = pipeline.run()

if result.success:
    print(f"Reports: {result.report_paths}")
```

### Configuration File (YAML)

```yaml
# config.yaml
video_path: "./recordings/meeting.mp4"
output_dir: "./summaries/meeting"

# Transcription
whisper_model: "base"
whisper_device: "auto"
whisper_compute_type: "int8"
whisper_language: "auto"

# Frame extraction
frame_interval: 30
scene_threshold: 0.3
max_frame_width: 720
frame_quality: 85

# LLM
ollama_host: "http://localhost:11434"
ollama_model: "llama3.2"
ollama_temperature: 0.3
ollama_max_tokens: 4096

# Reports
include_screenshots: true
embed_images_in_html: false
copy_screenshots: true
report_template: "default"
```

```python
from meet_recorder.summarizer import create_pipeline_from_config
from pathlib import Path

pipeline = create_pipeline_from_config(Path("config.yaml"))
result = pipeline.run()
```

## Output Structure

```
output_dir/
├── meeting_summary.json          # Pipeline result
├── meeting_transcript.json       # Full transcription
├── meeting_frames.json           # Frame index
├── meeting_contact_sheet.jpg     # Thumbnail grid
├── meeting_summary.json          # AI summary
├── frames/                       # Extracted frames
│   ├── frame_000000.jpg
│   ├── frame_000030.jpg
│   └── ...
├── screenshots/                  # Copied for reports
│   ├── frame_000000.jpg
│   └── ...
├── summary.md                    # Markdown report
├── summary.html                  # Interactive HTML report
└── summary.json                  # JSON report
```

## Report Features

### HTML Report
- Collapsible topic sections
- Lightbox image viewer (click to enlarge)
- Keyboard navigation (Esc to close)
- Responsive design
- Embedded or linked images

### Markdown Report
- Table of contents
- Topic breakdown with timestamps
- Screenshot references
- Notable quotes with speaker attribution
- Action items with checkboxes
- Participant table

### JSON Report
- Complete structured data
- All timestamps in seconds
- Screenshot metadata
- Machine-readable for further processing

## Requirements

- Python 3.10+
- ffmpeg (in PATH)
- Ollama server running locally
- faster-whisper dependencies (see requirements.txt)

## Model Recommendations

| Use Case | Whisper Model | Ollama Model |
|----------|---------------|--------------|
| Fast/Realtime | tiny, base | phi3:mini |
| Balanced | base, small | llama3.2 |
| Best Quality | medium, large-v3 | llama3.1:70b |

## Integration with GUI

The pipeline integrates with the Meet Recorder GUI:

1. Record meeting in the **Record** tab
2. Go to **Recordings** tab
3. Select a recording
4. Click **📝 Summarize**
5. View progress in the detail panel
6. Click **📄 View Full Report** when complete

## Performance Notes

- **8-hour recording**: ~15-30 minutes depending on hardware
- **GPU acceleration**: Use `whisper_device: "cuda"` for NVIDIA GPUs
- **Memory**: ~2-4 GB RAM for base model
- **Disk**: ~1-2 GB for frames + temp files (8-hour meeting)

## Troubleshooting

### "Ollama connection refused"
```bash
# Start Ollama server
ollama serve

# Check it's running
curl http://localhost:11434/api/tags
```

### "No video files found"
- Ensure recording completed successfully
- Check the recording session ID matches
- Verify output directory path

### "Transcription failed"
- Check ffmpeg is installed: `ffmpeg -version`
- Verify video file is not corrupted
- Try with `whisper_model: "tiny"` for faster testing

### "Out of memory"
- Use smaller Whisper model (`tiny` or `base`)
- Reduce `max_transcript_chars`
- Process in smaller chunks

## License

Part of Meet Recorder project.