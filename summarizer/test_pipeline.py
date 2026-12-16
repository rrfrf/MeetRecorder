#!/usr/bin/env python
"""
Test script for the summarization pipeline.

Usage:
    python -m meet_recorder.summarizer.test_pipeline <video_file> <output_dir>
"""
import sys
import logging
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from meet_recorder.summarizer import SummarizationPipeline, PipelineConfig


def main():
    if len(sys.argv) < 3:
        print("Usage: python -m meet_recorder.summarizer.test_pipeline <video_file> <output_dir>")
        print("\nOptions:")
        print("  --model MODEL       Whisper model (tiny, base, small, medium, large-v3)")
        print("  --llm-model MODEL   Ollama model (default: llama3.2)")
        print("  --interval SEC      Frame interval in seconds (default: 30)")
        print("  --no-frames         Skip frame extraction")
        print("  --no-reports        Skip report generation")
        print("  --keep-temp         Keep temporary files")
        sys.exit(1)

    video_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])

    if not video_path.exists():
        print(f"Error: Video file not found: {video_path}")
        sys.exit(1)

    # Parse options
    options = {}
    args = sys.argv[3:]
    i = 0
    while i < len(args):
        if args[i] == "--model":
            options["whisper_model"] = args[i + 1]
            i += 2
        elif args[i] == "--llm-model":
            options["ollama_model"] = args[i + 1]
            i += 2
        elif args[i] == "--interval":
            options["frame_interval"] = int(args[i + 1])
            i += 2
        elif args[i] == "--no-frames":
            options["frame_interval"] = 999999  # Effectively disable
            i += 1
        elif args[i] == "--no-reports":
            options["include_screenshots"] = False
            i += 1
        elif args[i] == "--keep-temp":
            options["keep_temp_files"] = True
            i += 1
        else:
            i += 1

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    def progress(stage, percent, msg):
        bar_len = 40
        filled = int(bar_len * percent / 100)
        bar = '█' * filled + '░' * (bar_len - filled)
        print(f"\r[{stage.value:20s}] [{bar}] {percent:5.1f}% - {msg}", end="", flush=True)
        if percent >= 100:
            print()  # Newline at completion

    print(f"Starting summarization pipeline...")
    print(f"  Video: {video_path}")
    print(f"  Output: {output_dir}")
    print()

    result = SummarizationPipeline.run_simple(
        video_path=video_path,
        output_dir=output_dir,
        progress_callback=progress,
        **options
    )

    print()
    if result.success:
        print("✅ Summarization completed successfully!")
        print(f"  Session: {result.session_id}")
        print(f"  Duration: {result.total_duration:.1f}s")
        print(f"  Transcription: {len(result.transcription.segments) if result.transcription else 0} segments")
        print(f"  Frames: {len(result.frames)}")
        print(f"  Topics: {len(result.summary.topics) if result.summary else 0}")
        print(f"  Action Items: {len(result.summary.action_items) if result.summary else 0}")
        print()
        print("Reports generated:")
        for fmt, path in result.report_paths.items():
            print(f"  {fmt:10s}: {path}")
        sys.exit(0)
    else:
        print(f"❌ Summarization failed!")
        print(f"  Error: {result.error}")
        print(f"  Failed at stage: {result.stage.value}")
        sys.exit(1)


if __name__ == "__main__":
    main()