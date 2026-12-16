#!/usr/bin/env python3
"""
Meet Recorder - Main Entry Point
Records Google Meet sessions and generates AI-powered summaries.

CLI Usage:
    python main.py                          # Launch GUI
    python main.py record --duration 480 --output ./recordings
    python main.py summarize --input recording_metadata.json --model llama3.2
    python main.py test --component recorder --duration 10
"""

import sys
import argparse
import logging
from pathlib import Path
from typing import Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from meet_recorder.gui.app import MeetRecorderApp
from meet_recorder.recorder import (
    MeetRecorder,
    RecordingConfig,
    RecordingStatus,
    test_recording as test_recorder,
)
from meet_recorder.summarizer import (
    SummarizationPipeline,
    PipelineConfig,
    Transcriber,
    FrameExtractor,
    LLMSummarizer,
    ReportGenerator,
)
from meet_recorder.utils.config import ConfigManager
from meet_recorder.utils.logging import setup_logging


def run_gui(config_manager: ConfigManager) -> int:
    """Run the GUI application."""
    try:
        app = MeetRecorderApp()
        app.mainloop()
        return 0
    except Exception as e:
        logging.error(f"GUI error: {e}", exc_info=True)
        print(f"Error: Failed to start GUI - {e}")
        return 1


def run_cli_record(args, config_manager: ConfigManager) -> int:
    """Run recording from CLI."""
    config = config_manager.load()

    # Build recording config from CLI args and saved config
    recording_config = RecordingConfig(
        output_dir=Path(args.output),
        segment_minutes=args.segment if args.segment else config.get('segment_minutes', 30),
        fps=args.fps if args.fps else config.get('video_fps', 10),
        crf=args.crf if args.crf else config.get('video_crf', 28),
        preset=config.get('video_preset', 'ultrafast'),
        max_width=args.max_width if args.max_width else config.get('video_max_width', 1280),
        audio_device=args.audio_device if args.audio_device else config.get('audio_device', 'default'),
        audio_codec=config.get('audio_codec', 'aac'),
        audio_bitrate=config.get('audio_bitrate', '128k'),
        audio_sample_rate=config.get('audio_sample_rate', 44100),
        draw_mouse=config.get('show_mouse', True),
        disk_warning_gb=config.get('disk_warning_gb', 5.0),
        disk_critical_gb=config.get('disk_critical_gb', 2.0),
    )

    recorder = MeetRecorder(recording_config)

    # Set up callbacks for user-friendly output
    def on_state_change(old_state, new_state, extra=None):
        state_messages = {
            RecordingStatus.IDLE: "Ready",
            RecordingStatus.STARTING: "Starting recording...",
            RecordingStatus.RECORDING: "🔴 Recording in progress",
            RecordingStatus.PAUSED: "⏸️ Recording paused",
            RecordingStatus.STOPPING: "Stopping recording...",
            RecordingStatus.STOPPED: "Recording stopped",
            RecordingStatus.ERROR: "❌ Recording error",
            RecordingStatus.DISK_LOW: "⚠️ Low disk space - recording paused",
        }
        msg = state_messages.get(new_state, new_state.value)
        if new_state == RecordingStatus.RECORDING:
            elapsed = extra.get('elapsed_seconds', 0) if extra else 0
            print(f"\r{msg} ({elapsed:.0f}s elapsed)", end="", flush=True)
        else:
            print(f"\n{msg}")

    def on_progress(progress: float, message: str):
        print(f"\r{message} ({progress:.1f}%)", end="", flush=True)

    def on_error(error: str):
        print(f"\n❌ Error: {error}")

    def on_segment_complete(segment):
        print(f"\n✅ Segment {segment.index} saved: {segment.filename}")

    recorder.set_callbacks(
        status_callback=on_state_change,
        segment_callback=on_segment_complete,
        error_callback=on_error,
    )

    # Find window to record
    window_title = None
    if args.window:
        window_title = args.window
    else:
        # Auto-detect Google Meet window
        from meet_recorder.recorder.window_finder import WindowFinder
        finder = WindowFinder(recorder._ffmpeg)
        window = finder.get_best_meet_window()
        if not window:
            print("❌ No Google Meet window found.")
            print("   Please open a Google Meet tab in your browser.")
            print("   Or specify window manually with --window 'Window Title'")
            return 1
        window_title = finder.get_window_title_for_ffmpeg(window)
        print(f"🎯 Auto-detected: {window_title}")

    print(f"\n📁 Output directory: {recording_config.output_dir}")
    if args.duration:
        print(f"⏱️  Duration: {args.duration} seconds ({args.duration/60:.1f} minutes)")
    else:
        print(f"⏱️  Duration: Unlimited (Ctrl+C to stop)")
    print(f"🎥 Quality: {recording_config.fps} FPS, CRF {recording_config.crf}, max {recording_config.max_width}px")
    print(f"🔊 Audio: {recording_config.audio_device} ({recording_config.audio_codec}, {recording_config.audio_bitrate})")
    print("\nPress Ctrl+C to stop recording\n")

    success = recorder.start(window_title=window_title)
    if not success:
        print("\n❌ Failed to start recording")
        return 1

    try:
        if args.duration:
            import time
            time.sleep(args.duration)
        else:
            # Wait for interrupt
            while recorder.status in (RecordingStatus.RECORDING, RecordingStatus.PAUSED, RecordingStatus.STARTING):
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n⏹️  Stopping recording...")

    meta = recorder.stop()
    if meta:
        print(f"\n✅ Recording completed successfully!")
        print(f"   Session ID: {meta.session_id}")
        print(f"   Duration: {meta.total_duration_seconds:.1f} seconds")
        print(f"   Segments: {len(meta.segments)}")
        print(f"   Total size: {meta.total_size_bytes / (1024*1024):.1f} MB")
        print(f"   Metadata saved: {recording_config.output_dir}/{meta.session_id}_metadata.json")
        return 0
    else:
        print("\n❌ Recording failed - no metadata returned")
        return 1


def run_cli_summarize(args, config_manager: ConfigManager) -> int:
    """Run summarization from CLI."""
    config = config_manager.load()

    metadata_path = Path(args.input)
    if not metadata_path.exists():
        print(f"❌ Metadata file not found: {metadata_path}")
        return 1

    # Load recording metadata
    meta = MeetRecorder.load_metadata(metadata_path)
    if not meta:
        print(f"❌ Could not load metadata from: {metadata_path}")
        return 1

    # Find video files
    video_files = []
    output_dir = Path(meta.config.output_dir) if meta.config else metadata_path.parent
    for segment in meta.segments:
        video_path = output_dir / segment.filename
        if video_path.exists():
            video_files.append(video_path)

    if not video_files:
        single = output_dir / f"{meta.session_id}.mp4"
        if single.exists():
            video_files.append(single)

    if not video_files:
        print("❌ No video files found for this recording")
        return 1

    print(f"\n📹 Summarizing: {meta.session_id}")
    print(f"   Video segments: {len(video_files)}")
    print(f"   Total duration: {meta.total_duration_seconds:.1f}s")
    print(f"   Model: {args.llm_model}")
    print()

    # Build pipeline config from args and saved config
    pipeline_config = PipelineConfig(
        video_path=video_files[0],  # Process first segment (or combined)
        output_dir=video_files[0].parent / f"{meta.session_id}_summary",
        whisper_model=args.transcribe_model,
        whisper_device=config.get('transcription_device', 'auto'),
        whisper_compute_type=config.get('transcription_compute_type', 'int8'),
        whisper_language=config.get('transcription_language', 'auto'),
        frame_interval=args.frame_interval,
        scene_threshold=config.get('scene_threshold', 0.3),
        max_frame_width=config.get('max_frame_width', 720),
        frame_quality=config.get('frame_quality', 85),
        ollama_host=config.get('ollama_host', 'http://localhost:11434'),
        ollama_model=args.llm_model,
        ollama_temperature=config.get('llm_temperature', 0.3),
        ollama_max_tokens=config.get('llm_max_tokens', 4096),
        include_screenshots=not args.no_frames,
        embed_images_in_html=config.get('embed_images_in_html', False),
        copy_screenshots=True,
        report_template=config.get('report_template', 'default'),
        keep_temp_files=args.keep_temp,
        max_transcript_chars=config.get('max_transcript_chars', 50000),
    )

    # Progress callback with nice output
    def progress_callback(stage, percent, message):
        bar_len = 30
        filled = int(bar_len * percent / 100)
        bar = '█' * filled + '░' * (bar_len - filled)
        print(f"\r[{stage.value:20s}] [{bar}] {percent:5.1f}% - {message}", end="", flush=True)
        if percent >= 100:
            print()

    print("🚀 Starting summarization pipeline...")
    pipeline = SummarizationPipeline(config=pipeline_config, progress_callback=progress_callback)
    result = pipeline.run()

    if result.success:
        print(f"\n✅ Summarization completed in {result.total_duration:.1f}s")
        print(f"   Session: {result.session_id}")
        print(f"   Transcription: {len(result.transcription.segments) if result.transcription else 0} segments")
        print(f"   Frames extracted: {len(result.frames)}")
        if result.summary:
            print(f"   Topics: {len(result.summary.topics)}")
            print(f"   Action items: {len(result.summary.action_items)}")
            print(f"   Participants: {len(result.summary.participants)}")
        print("\n📄 Reports generated:")
        for fmt, path in result.report_paths.items():
            print(f"   {fmt:10s}: {path}")
        print(f"\n📂 Output directory: {result.output_dir}")
        return 0
    else:
        print(f"\n❌ Summarization failed!")
        print(f"   Error: {result.error}")
        print(f"   Failed at stage: {result.stage.value}")
        return 1


def run_test(args, config_manager: ConfigManager) -> int:
    """Run component tests."""
    config = config_manager.load()

    print(f"\n🧪 Running test: {args.component}")
    print(f"   Duration: {args.duration}s")
    print()

    if args.component == 'recorder':
        return _test_recorder(args.duration, config)
    elif args.component == 'audio':
        return _test_audio_capture(args.duration, config)
    elif args.component == 'screen':
        return _test_screen_capture(args.duration, config)
    elif args.component == 'transcriber':
        return _test_transcriber(args.model, args.file, config)
    elif args.component == 'frame_extractor':
        return _test_frame_extractor(args.file, args.interval, config)
    elif args.component == 'summarizer':
        return _test_summarizer(args.model, config)
    elif args.component == 'pipeline':
        return _test_pipeline(args.file, config)
    else:
        print(f"❌ Unknown test component: {args.component}")
        return 1


def _test_recorder(duration: int, config: dict) -> int:
    """Test full recording (audio + screen)."""
    print("Testing combined audio + screen recording...")

    test_config = RecordingConfig(
        output_dir=Path("./test_recordings"),
        segment_minutes=30,
        fps=config.get('video_fps', 10),
        crf=config.get('video_crf', 28),
        max_width=config.get('video_max_width', 1280),
        audio_device=config.get('audio_device', 'default'),
    )

    recorder = MeetRecorder(test_config)

    # Find window
    from meet_recorder.recorder.window_finder import WindowFinder
    finder = WindowFinder(recorder._ffmpeg)
    window = finder.get_best_meet_window()
    if not window:
        print("❌ No Google Meet window found. Open a Meet tab first.")
        return 1

    print(f"🎯 Found: {window.title}")
    capturable, msg = finder.validate_window_capturable(window)
    print(f"   Capturable: {capturable} - {msg}")
    if not capturable:
        return 1

    # Progress callback
    def on_state_change(old, new, extra=None):
        if new == RecordingStatus.RECORDING:
            elapsed = extra.get('elapsed_seconds', 0) if extra else 0
            print(f"\r🔴 Recording... {elapsed:.0f}s", end="", flush=True)
        else:
            print(f"\nState: {old.value} -> {new.value}")

    recorder.set_callbacks(status_callback=on_state_change)

    if not recorder.start(window_title=window.title):
        print("❌ Failed to start recording")
        return 1

    import time
    print(f"\nRecording for {duration} seconds...")
    time.sleep(duration)

    meta = recorder.stop()
    if meta:
        print(f"\n✅ Test recording completed!")
        print(f"   Duration: {meta.total_duration_seconds:.1f}s")
        print(f"   Size: {meta.total_size_bytes / (1024*1024):.1f} MB")
        # Cleanup
        import shutil
        shutil.rmtree(test_config.output_dir, ignore_errors=True)
        return 0
    else:
        print("\n❌ Test recording failed")
        return 1


def _test_audio_capture(duration: int, config: dict) -> int:
    """Test audio capture only."""
    print("Testing audio capture (WASAPI loopback)...")

    test_config = RecordingConfig(
        output_dir=Path("./test_recordings"),
        audio_device=config.get('audio_device', 'default'),
        audio_codec=config.get('audio_codec', 'aac'),
        audio_bitrate=config.get('audio_bitrate', '128k'),
        audio_sample_rate=config.get('audio_sample_rate', 44100),
    )

    recorder = MeetRecorder(test_config)
    success = recorder.test_audio_capture(duration=duration)

    if success:
        print("✅ Audio capture test passed!")
        return 0
    else:
        print("❌ Audio capture test failed!")
        print("   Check that your audio device is correct in config.")
        print("   Try: python main.py test audio --device 'your_device_name'")
        return 1


def _test_screen_capture(duration: int, config: dict) -> int:
    """Test screen capture only."""
    print("Testing screen capture (gdigrab)...")

    from meet_recorder.recorder.window_finder import WindowFinder
    from meet_recorder.recorder.ffmpeg_wrapper import FFmpegWrapper

    ffmpeg = FFmpegWrapper()
    finder = WindowFinder(ffmpeg)
    window = finder.get_best_meet_window()

    if not window:
        print("❌ No Google Meet window found.")
        return 1

    print(f"🎯 Found: {window.title}")

    test_config = RecordingConfig(
        output_dir=Path("./test_recordings"),
        fps=config.get('video_fps', 10),
        crf=config.get('video_crf', 28),
        max_width=config.get('video_max_width', 1280),
    )

    recorder = MeetRecorder(test_config)
    success = recorder.test_screen_capture(window_title=window.title, duration=duration)

    if success:
        print("✅ Screen capture test passed!")
        return 0
    else:
        print("❌ Screen capture test failed!")
        return 1


def _test_transcriber(model: str, file_path: Optional[str], config: dict) -> int:
    """Test transcription on sample audio/video."""
    print(f"Testing transcription with model: {model}")

    if file_path:
        test_file = Path(file_path)
        if not test_file.exists():
            print(f"❌ Test file not found: {test_file}")
            return 1
    else:
        # Create a simple test - need a sample file
        print("❌ No test file provided. Use --file to specify audio/video file.")
        return 1

    try:
        transcriber = Transcriber(
            model=model,
            device=config.get('transcription_device', 'auto'),
            compute_type=config.get('transcription_compute_type', 'int8'),
        )

        print(f"🎙️  Transcribing {test_file}...")
        result = transcriber.transcribe_from_video(test_file)

        print(f"✅ Transcription completed!")
        print(f"   Segments: {len(result.segments)}")
        print(f"   Duration: {result.duration:.1f}s")
        print(f"   Language: {result.language}")
        print(f"   Text preview: {result.text[:200]}...")

        return 0
    except Exception as e:
        print(f"❌ Transcription failed: {e}")
        return 1


def _test_frame_extractor(file_path: Optional[str], interval: int, config: dict) -> int:
    """Test frame extraction on sample video."""
    print(f"Testing frame extraction (interval: {interval}s)...")

    if file_path:
        test_file = Path(file_path)
        if not test_file.exists():
            print(f"❌ Test file not found: {test_file}")
            return 1
    else:
        print("❌ No test file provided. Use --file to specify video file.")
        return 1

    try:
        extractor = FrameExtractor(
            interval_seconds=interval,
            scene_threshold=config.get('scene_threshold', 0.3),
            max_width=config.get('max_frame_width', 720),
            quality=config.get('frame_quality', 85),
        )

        output_dir = Path("./test_frames")
        print(f"🖼️  Extracting frames from {test_file}...")
        frames = extractor.extract_frames(test_file, output_dir)

        print(f"✅ Frame extraction completed!")
        print(f"   Frames extracted: {len(frames)}")
        print(f"   Output: {output_dir}")

        # Cleanup
        import shutil
        shutil.rmtree(output_dir, ignore_errors=True)
        return 0
    except Exception as e:
        print(f"❌ Frame extraction failed: {e}")
        return 1


def _test_summarizer(model: str, config: dict) -> int:
    """Test LLM summarizer with sample data."""
    print(f"Testing LLM summarizer with model: {model}")

    try:
        from meet_recorder.summarizer import SummaryTopic, ActionItem, Participant, SummaryResult
        from datetime import datetime

        summarizer = LLMSummarizer(
            host=config.get('ollama_host', 'http://localhost:11434'),
            model=model,
            temperature=config.get('llm_temperature', 0.3),
            max_tokens=config.get('llm_max_tokens', 4096),
        )

        # Test connection
        if not summarizer.check_connection():
            print("❌ Cannot connect to Ollama. Is it running?")
            print(f"   Host: {config.get('ollama_host', 'http://localhost:11434')}")
            return 1

        print("✅ Connected to Ollama")

        # Create sample transcript
        sample_transcript = """
        [00:00] Teacher: Good morning class, today we'll discuss photosynthesis.
        [00:30] Teacher: Photosynthesis is the process by which plants convert light energy into chemical energy.
        [01:00] Student: What are the main stages?
        [01:15] Teacher: There are two main stages: light-dependent reactions and Calvin cycle.
        [02:00] Teacher: In light-dependent reactions, chlorophyll absorbs light and produces ATP and NADPH.
        [02:45] Student: And the Calvin cycle?
        [03:00] Teacher: The Calvin cycle uses ATP and NADPH to fix carbon dioxide into glucose.
        [04:00] Teacher: Let me show you a diagram of the chloroplast structure.
        [05:00] Teacher: As you can see, the thylakoids are where light reactions occur.
        """

        # Sample frames (empty for test)
        sample_frames = []

        print("🤖 Generating summary...")
        summary = summarizer.summarize(
            transcript_text=sample_transcript,
            screenshots=sample_frames,
            meeting_duration=300,
            meeting_date=datetime.now().strftime('%Y-%m-%d'),
            meeting_id="test_meeting"
        )

        print(f"✅ Summary generated!")
        print(f"   Topics: {len(summary.topics)}")
        for topic in summary.topics:
            print(f"     - {topic.title}: {topic.summary[:80]}...")
        print(f"   Action items: {len(summary.action_items)}")
        print(f"   Participants: {len(summary.participants)}")

        return 0
    except Exception as e:
        print(f"❌ Summarizer test failed: {e}")
        return 1


def _test_pipeline(file_path: Optional[str], config: dict) -> int:
    """Test full summarization pipeline."""
    print("Testing full summarization pipeline...")

    if file_path:
        test_file = Path(file_path)
        if not test_file.exists():
            print(f"❌ Test file not found: {test_file}")
            return 1
    else:
        print("❌ No test file provided. Use --file to specify video file.")
        return 1

    try:
        output_dir = Path("./test_summary")
        pipeline_config = PipelineConfig(
            video_path=test_file,
            output_dir=output_dir,
            whisper_model=config.get('transcription_model', 'tiny'),
            ollama_model=config.get('llm_model', 'llama3.2'),
            frame_interval=config.get('frame_interval', 30),
        )

        def progress(stage, percent, msg):
            bar_len = 30
            filled = int(bar_len * percent / 100)
            bar = '█' * filled + '░' * (bar_len - filled)
            print(f"\r[{stage.value:20s}] [{bar}] {percent:5.1f}% - {msg}", end="", flush=True)
            if percent >= 100:
                print()

        result = SummarizationPipeline.run_simple(
            video_path=test_file,
            output_dir=output_dir,
            progress_callback=progress,
            whisper_model=pipeline_config.whisper_model,
            ollama_model=pipeline_config.ollama_model,
            frame_interval=pipeline_config.frame_interval,
        )

        if result.success:
            print(f"\n✅ Pipeline test completed!")
            print(f"   Duration: {result.total_duration:.1f}s")
            print(f"   Reports: {result.output_dir}")
            return 0
        else:
            print(f"\n❌ Pipeline test failed: {result.error}")
            return 1
    except Exception as e:
        print(f"❌ Pipeline test failed: {e}")
        return 1


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Meet Recorder - Record Google Meet sessions and generate AI summaries",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                           # Launch GUI
  python main.py record --duration 3600    # Record for 1 hour
  python main.py record -d 480 -o ./meetings  # Record 8 min to custom folder
  python main.py summarize -i recording_metadata.json  # Summarize recording
  python main.py summarize -i meta.json --model llama3.2 --no-frames
  python main.py test recorder             # Test recording (10s)
  python main.py test audio --duration 5   # Test audio capture
  python main.py test screen --duration 5  # Test screen capture
  python main.py test transcriber --model tiny --file sample.mp4
  python main.py test frame_extractor --file sample.mp4 --interval 10
  python main.py test summarizer --model llama3.2
  python main.py test pipeline --file sample.mp4
        """
    )

    # Global options
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose logging')
    parser.add_argument('--config', help='Path to config file')

    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # GUI (default when no command)
    gui_parser = subparsers.add_parser('gui', help='Launch GUI application')
    gui_parser.add_argument('--theme', choices=['system', 'light', 'dark'], help='GUI theme')

    # Record command
    record_parser = subparsers.add_parser('record', help='Start recording Google Meet')
    record_parser.add_argument('--output', '-o', default='./recordings', help='Output directory')
    record_parser.add_argument('--duration', '-d', type=int, help='Recording duration in seconds')
    record_parser.add_argument('--window', '-w', help='Window title to capture (auto-detect if omitted)')
    record_parser.add_argument('--segment', type=int, help='Segment duration in minutes')
    record_parser.add_argument('--fps', type=int, help='Video FPS')
    record_parser.add_argument('--crf', type=int, help='Video CRF quality (lower = better)')
    record_parser.add_argument('--max-width', type=int, help='Max video width in pixels')
    record_parser.add_argument('--audio-device', help='Audio input device name')

    # Summarize command
    summarize_parser = subparsers.add_parser('summarize', help='Summarize a recording')
    summarize_parser.add_argument('--input', '-i', required=True, help='Metadata JSON file')
    summarize_parser.add_argument('--date', default='', help='Meeting date (YYYY-MM-DD)')
    summarize_parser.add_argument('--transcribe-model', default='base', help='Whisper model (tiny, base, small, medium, large-v3)')
    summarize_parser.add_argument('--llm-model', default='llama3.2', help='Ollama model for summarization')
    summarize_parser.add_argument('--frame-interval', type=int, default=30, help='Frame extraction interval in seconds')
    summarize_parser.add_argument('--no-frames', action='store_true', help='Skip frame extraction')
    summarize_parser.add_argument('--keep-temp', action='store_true', help='Keep temporary files')

    # Test command
    test_parser = subparsers.add_parser('test', help='Run component tests')
    test_parser.add_argument('component', choices=[
        'recorder', 'audio', 'screen', 'transcriber',
        'frame_extractor', 'summarizer', 'pipeline'
    ], help='Component to test')
    test_parser.add_argument('--duration', type=int, default=10, help='Test duration in seconds (recorder/audio/screen)')
    test_parser.add_argument('--model', default='tiny', help='Model name (transcriber/summarizer)')
    test_parser.add_argument('--file', help='Test file path (transcriber/frame_extractor/pipeline)')
    test_parser.add_argument('--interval', type=int, default=30, help='Frame interval in seconds (frame_extractor)')

    args = parser.parse_args()

    # Setup logging
    log_level = 'DEBUG' if args.verbose else 'INFO'
    setup_logging(log_level)

    # Load config
    config_path = Path(args.config) if args.config else None
    config_manager = ConfigManager(config_path)

    # Default to GUI if no command
    if not args.command:
        args.command = 'gui'

    try:
        if args.command == 'gui':
            return run_gui(config_manager)
        elif args.command == 'record':
            return run_cli_record(args, config_manager)
        elif args.command == 'summarize':
            return run_cli_summarize(args, config_manager)
        elif args.command == 'test':
            return run_test(args, config_manager)
        else:
            parser.print_help()
            return 1
    except KeyboardInterrupt:
        print("\n\n⏹️  Interrupted by user")
        return 130
    except Exception as e:
        logging.error(f"Unexpected error: {e}", exc_info=True)
        print(f"\n❌ Error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())