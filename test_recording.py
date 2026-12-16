#!/usr/bin/env python3
"""
Test script for Meet Recorder components.

Tests:
1. Audio capture (10 sec) - Tests WASAPI loopback audio
2. Screen capture (10 sec) - Tests gdigrab screen capture
3. Combined recording (30 sec) - Tests full recording pipeline
4. Transcription on sample - Tests faster-whisper transcription
5. Summarization on sample - Tests LLM summarization with Ollama
6. Full pipeline - Tests complete summarization pipeline

Usage:
    python test_recording.py --all                    # Run all tests
    python test_recording.py --component recorder     # Test full recording
    python test_recording.py --component audio        # Test audio only
    python test_recording.py --component screen       # Test screen only
    python test_recording.py --component transcriber  # Test transcription
    python test_recording.py --component summarizer   # Test summarization
    python test_recording.py --component pipeline     # Test full pipeline
    python test_recording.py --list                   # List available tests
"""

import sys
import argparse
import logging
import time
import shutil
from pathlib import Path
from typing import Optional, Dict, Any, List

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from meet_recorder.recorder import (
    MeetRecorder,
    RecordingConfig,
    RecordingStatus,
    test_recording as test_recorder_main,
)
from meet_recorder.recorder.window_finder import WindowFinder
from meet_recorder.recorder.ffmpeg_wrapper import FFmpegWrapper
from meet_recorder.summarizer import (
    SummarizationPipeline,
    PipelineConfig,
    Transcriber,
    FrameExtractor,
    LLMSummarizer,
    SummaryResult,
    SummaryTopic,
    ActionItem,
    Participant,
)
from meet_recorder.utils.config import ConfigManager
from meet_recorder.utils.logging import setup_logging


# Test configuration
TEST_OUTPUT_DIR = Path("./test_output")
TEST_RECORDINGS_DIR = TEST_OUTPUT_DIR / "recordings"
TEST_FRAMES_DIR = TEST_OUTPUT_DIR / "frames"
TEST_SUMMARY_DIR = TEST_OUTPUT_DIR / "summary"


def setup_test_dirs():
    """Create test output directories."""
    for dir_path in [TEST_RECORDINGS_DIR, TEST_FRAMES_DIR, TEST_SUMMARY_DIR]:
        dir_path.mkdir(parents=True, exist_ok=True)


def cleanup_test_dirs():
    """Clean up test output directories."""
    if TEST_OUTPUT_DIR.exists():
        shutil.rmtree(TEST_OUTPUT_DIR, ignore_errors=True)


def find_meet_window() -> Optional[object]:
    """Find a Google Meet window for testing."""
    ffmpeg = FFmpegWrapper()
    finder = WindowFinder(ffmpeg)
    return finder.get_best_meet_window()


def print_header(title: str):
    """Print a formatted test header."""
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


def print_result(name: str, success: bool, details: str = ""):
    """Print test result."""
    status = "✅ PASS" if success else "❌ FAIL"
    print(f"  {status} {name}")
    if details:
        print(f"       {details}")


class TestRecorder:
    """Test the recorder component."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.recorder = None
        self.test_config = RecordingConfig(
            output_dir=TEST_RECORDINGS_DIR,
            segment_minutes=30,
            fps=config.get('video_fps', 10),
            crf=config.get('video_crf', 28),
            max_width=config.get('video_max_width', 1280),
            audio_device=config.get('audio_device', 'default'),
            audio_codec=config.get('audio_codec', 'aac'),
            audio_bitrate=config.get('audio_bitrate', '128k'),
            audio_sample_rate=config.get('audio_sample_rate', 44100),
        )

    def test_audio_capture(self, duration: int = 10) -> bool:
        """Test audio capture using WASAPI loopback."""
        print(f"\n🔊 Testing audio capture ({duration}s)...")

        self.recorder = MeetRecorder(self.test_config)
        success = self.recorder.test_audio_capture(duration=duration)

        if success:
            print_result("Audio capture", True, f"Recorded {duration}s of system audio")
            return True
        else:
            print_result("Audio capture", False, "Failed to capture audio")
            print("       Check audio device in config or run with --audio-device")
            return False

    def test_screen_capture(self, duration: int = 10) -> bool:
        """Test screen capture using gdigrab."""
        print(f"\n🖥️  Testing screen capture ({duration}s)...")

        window = find_meet_window()
        if not window:
            print_result("Screen capture", False, "No Google Meet window found")
            print("       Open a Google Meet tab in your browser first")
            return False

        print(f"   Target window: {window.title}")

        self.recorder = MeetRecorder(self.test_config)
        success = self.recorder.test_screen_capture(
            window_title=window.title,
            duration=duration
        )

        if success:
            print_result("Screen capture", True, f"Recorded {duration}s of screen")
            return True
        else:
            print_result("Screen capture", False, "Failed to capture screen")
            return False

    def test_combined_recording(self, duration: int = 30) -> bool:
        """Test combined audio + screen recording."""
        print(f"\n🎬 Testing combined recording ({duration}s)...")

        window = find_meet_window()
        if not window:
            print_result("Combined recording", False, "No Google Meet window found")
            return False

        print(f"   Target window: {window.title}")

        # Check if window is capturable
        ffmpeg = FFmpegWrapper()
        finder = WindowFinder(ffmpeg)
        capturable, msg = finder.validate_window_capturable(window)
        print(f"   Capturable: {capturable} - {msg}")
        if not capturable:
            print_result("Combined recording", False, f"Window not capturable: {msg}")
            return False

        self.recorder = MeetRecorder(self.test_config)

        # State tracking
        states = []
        def on_state_change(old_state, new_state, extra=None):
            states.append((old_state.value, new_state.value, time.time()))
            if new_state == RecordingStatus.RECORDING:
                elapsed = extra.get('elapsed_seconds', 0) if extra else 0
                print(f"\r   🔴 Recording... {elapsed:.0f}s", end="", flush=True)
            else:
                print(f"\n   State: {old_state.value} -> {new_state.value}")

        self.recorder.set_callbacks(status_callback=on_state_change)

        if not self.recorder.start(window_title=window.title):
            print_result("Combined recording", False, "Failed to start recording")
            return False

        print(f"\n   Recording for {duration} seconds...")
        time.sleep(duration)

        meta = self.recorder.stop()
        if meta:
            size_mb = meta.total_size_bytes / (1024 * 1024)
            print_result("Combined recording", True,
                f"Duration: {meta.total_duration_seconds:.1f}s, "
                f"Size: {size_mb:.1f} MB, Segments: {len(meta.segments)}")
            return True
        else:
            print_result("Combined recording", False, "Recording failed - no metadata")
            return False


class TestTranscriber:
    """Test the transcription component."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def test_transcriber(self, model: str = "tiny", test_file: Optional[Path] = None) -> bool:
        """Test transcription on a sample file."""
        print(f"\n🎙️  Testing transcription (model: {model})...")

        if test_file is None:
            # Look for any test recording
            test_files = list(TEST_RECORDINGS_DIR.glob("*.mp4")) + \
                         list(TEST_RECORDINGS_DIR.glob("*.m4a")) + \
                         list(TEST_RECORDINGS_DIR.glob("*.wav"))
            if test_files:
                test_file = test_files[0]
                print(f"   Using existing test file: {test_file.name}")
            else:
                print_result("Transcription", False, "No test file found. Run recorder test first or provide --file")
                return False

        if not test_file.exists():
            print_result("Transcription", False, f"Test file not found: {test_file}")
            return False

        try:
            transcriber = Transcriber(
                model=model,
                device=self.config.get('transcription_device', 'auto'),
                compute_type=self.config.get('transcription_compute_type', 'int8'),
                language=self.config.get('transcription_language', 'auto'),
            )

            print(f"   Transcribing {test_file.name}...")
            start_time = time.time()
            result = transcriber.transcribe_from_video(test_file)
            elapsed = time.time() - start_time

            print_result("Transcription", True,
                f"Duration: {result.duration:.1f}s, "
                f"Segments: {len(result.segments)}, "
                f"Language: {result.language}, "
                f"Time: {elapsed:.1f}s")
            print(f"   Preview: {result.text[:150]}...")
            return True

        except Exception as e:
            print_result("Transcription", False, f"Error: {e}")
            return False


class TestFrameExtractor:
    """Test the frame extraction component."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def test_frame_extractor(self, test_file: Optional[Path] = None, interval: int = 30) -> bool:
        """Test frame extraction on a sample video."""
        print(f"\n🖼️  Testing frame extraction (interval: {interval}s)...")

        if test_file is None:
            test_files = list(TEST_RECORDINGS_DIR.glob("*.mp4"))
            if test_files:
                test_file = test_files[0]
                print(f"   Using existing test file: {test_file.name}")
            else:
                print_result("Frame extraction", False, "No test video found. Run recorder test first or provide --file")
                return False

        if not test_file.exists():
            print_result("Frame extraction", False, f"Test file not found: {test_file}")
            return False

        try:
            extractor = FrameExtractor(
                interval_seconds=interval,
                scene_threshold=self.config.get('scene_threshold', 0.3),
                max_width=self.config.get('max_frame_width', 720),
                quality=self.config.get('frame_quality', 85),
            )

            print(f"   Extracting frames from {test_file.name}...")
            start_time = time.time()
            frames = extractor.extract_frames(test_file, TEST_FRAMES_DIR)
            elapsed = time.time() - start_time

            print_result("Frame extraction", True,
                f"Frames: {len(frames)}, Time: {elapsed:.1f}s, Output: {TEST_FRAMES_DIR}")

            # Test contact sheet creation
            contact_sheet = TEST_FRAMES_DIR / "contact_sheet.jpg"
            extractor.create_contact_sheet(
                frames=frames,
                frames_dir=TEST_FRAMES_DIR,
                output_path=contact_sheet,
                columns=5,
                rows=4,
                thumb_width=160
            )
            if contact_sheet.exists():
                print(f"   Contact sheet created: {contact_sheet.name}")

            return True

        except Exception as e:
            print_result("Frame extraction", False, f"Error: {e}")
            return False


class TestSummarizer:
    """Test the LLM summarization component."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def test_summarizer(self, model: str = "llama3.2") -> bool:
        """Test LLM summarizer with sample data."""
        print(f"\n🤖 Testing LLM summarizer (model: {model})...")

        try:
            summarizer = LLMSummarizer(
                host=self.config.get('ollama_host', 'http://localhost:11434'),
                model=model,
                temperature=self.config.get('llm_temperature', 0.3),
                max_tokens=self.config.get('llm_max_tokens', 4096),
            )

            # Test connection
            if not summarizer.check_connection():
                print_result("Summarizer", False, "Cannot connect to Ollama")
                print(f"       Host: {self.config.get('ollama_host', 'http://localhost:11434')}")
                print(f"       Make sure Ollama is running: ollama serve")
                return False

            print("   ✅ Connected to Ollama")

            # Sample transcript (simulating a classroom lecture)
            sample_transcript = """
[00:00] Teacher: Good morning everyone. Today we're going to learn about photosynthesis.
[00:30] Teacher: Photosynthesis is the process used by plants, algae, and certain bacteria to convert light energy into chemical energy.
[01:00] Teacher: The overall equation is: 6CO2 + 6H2O + light energy → C6H12O6 + 6O2
[01:45] Student: What are the main stages of photosynthesis?
[02:00] Teacher: There are two main stages. First, the light-dependent reactions, which occur in the thylakoid membranes.
[02:30] Teacher: In the light-dependent reactions, chlorophyll absorbs photons and uses that energy to split water molecules.
[03:00] Teacher: This produces ATP, NADPH, and oxygen as a byproduct.
[03:30] Student: And the second stage?
[03:45] Teacher: The second stage is the Calvin cycle, also called light-independent reactions or dark reactions.
[04:15] Teacher: The Calvin cycle takes place in the stroma of the chloroplast.
[04:45] Teacher: It uses ATP and NADPH from the light reactions to fix carbon dioxide into glucose.
[05:15] Teacher: Let me show you a diagram of the chloroplast structure on the screen.
[05:45] Teacher: Here you can see the outer membrane, inner membrane, stroma, and thylakoids.
[06:15] Teacher: The thylakoids are stacked into grana, which increases surface area for light absorption.
[06:45] Student: Why do plants need both stages?
[07:00] Teacher: The light reactions capture energy from sunlight and convert it to chemical energy carriers.
[07:30] Teacher: The Calvin cycle then uses that stored energy to build sugar molecules from CO2.
[08:00] Teacher: For homework, read chapter 8 and complete the worksheet on photosynthesis stages.
[08:30] Teacher: Any questions before we move on to cellular respiration?
"""

            # Sample frames data (simulated)
            sample_frames = [
                {'filename': 'frame_001.jpg', 'timestamp': 0, 'description': 'Teacher introducing photosynthesis'},
                {'filename': 'frame_002.jpg', 'timestamp': 60, 'description': 'Equation on whiteboard'},
                {'filename': 'frame_003.jpg', 'timestamp': 180, 'description': 'Light-dependent reactions diagram'},
                {'filename': 'frame_004.jpg', 'timestamp': 300, 'description': 'Calvin cycle diagram'},
                {'filename': 'frame_005.jpg', 'timestamp': 360, 'description': 'Chloroplast structure diagram'},
            ]

            print("   Generating summary...")
            start_time = time.time()
            summary = summarizer.summarize(
                transcript_text=sample_transcript,
                screenshots=sample_frames,
                meeting_duration=510,  # 8:30 minutes
                meeting_date="2024-01-15",
                meeting_id="test_biology_class"
            )
            elapsed = time.time() - start_time

            print_result("Summarizer", True,
                f"Topics: {len(summary.topics)}, "
                f"Action items: {len(summary.action_items)}, "
                f"Participants: {len(summary.participants)}, "
                f"Time: {elapsed:.1f}s")

            print("\n   Summary topics:")
            for i, topic in enumerate(summary.topics, 1):
                print(f"     {i}. {topic.title}")
                print(f"        {topic.summary[:100]}...")

            if summary.action_items:
                print("\n   Action items:")
                for item in summary.action_items:
                    print(f"     - {item.description} (assignee: {item.assignee or 'N/A'})")

            if summary.participants:
                print("\n   Participants:")
                for p in summary.participants:
                    print(f"     - {p.name} ({p.role}): {p.summary[:80]}...")

            return True

        except Exception as e:
            print_result("Summarizer", False, f"Error: {e}")
            import traceback
            traceback.print_exc()
            return False


class TestPipeline:
    """Test the full summarization pipeline."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def test_pipeline(self, test_file: Optional[Path] = None) -> bool:
        """Test complete summarization pipeline."""
        print(f"\n🔄 Testing full summarization pipeline...")

        if test_file is None:
            test_files = list(TEST_RECORDINGS_DIR.glob("*.mp4"))
            if test_files:
                test_file = test_files[0]
                print(f"   Using existing test file: {test_file.name}")
            else:
                print_result("Pipeline", False, "No test video found. Run recorder test first or provide --file")
                return False

        if not test_file.exists():
            print_result("Pipeline", False, f"Test file not found: {test_file}")
            return False

        try:
            output_dir = TEST_SUMMARY_DIR / f"pipeline_test_{int(time.time())}"
            pipeline_config = PipelineConfig(
                video_path=test_file,
                output_dir=output_dir,
                whisper_model=self.config.get('transcription_model', 'tiny'),
                whisper_device=self.config.get('transcription_device', 'auto'),
                whisper_compute_type=self.config.get('transcription_compute_type', 'int8'),
                ollama_model=self.config.get('llm_model', 'llama3.2'),
                frame_interval=self.config.get('frame_interval', 30),
                include_screenshots=True,
                keep_temp_files=False,
            )

            def progress(stage, percent, msg):
                bar_len = 30
                filled = int(bar_len * percent / 100)
                bar = '█' * filled + '░' * (bar_len - filled)
                print(f"\r   [{stage.value:20s}] [{bar}] {percent:5.1f}% - {msg}", end="", flush=True)
                if percent >= 100:
                    print()

            print("   Running pipeline...")
            start_time = time.time()
            result = SummarizationPipeline.run_simple(
                video_path=test_file,
                output_dir=output_dir,
                progress_callback=progress,
                whisper_model=pipeline_config.whisper_model,
                ollama_model=pipeline_config.ollama_model,
                frame_interval=pipeline_config.frame_interval,
            )
            elapsed = time.time() - start_time

            if result.success:
                print_result("Pipeline", True,
                    f"Total time: {result.total_duration:.1f}s, "
                    f"Reports: {len(result.report_paths)}")
                print(f"   Output: {result.output_dir}")
                for fmt, path in result.report_paths.items():
                    print(f"     {fmt}: {path.name}")
                return True
            else:
                print_result("Pipeline", False, f"Failed at {result.stage.value}: {result.error}")
                return False

        except Exception as e:
            print_result("Pipeline", False, f"Error: {e}")
            import traceback
            traceback.print_exc()
            return False


def run_all_tests(config: Dict[str, Any], args) -> Dict[str, bool]:
    """Run all tests and return results."""
    results = {}

    # Initialize test classes
    test_recorder = TestRecorder(config)
    test_transcriber = TestTranscriber(config)
    test_frame_extractor = TestFrameExtractor(config)
    test_summarizer = TestSummarizer(config)
    test_pipeline = TestPipeline(config)

    test_file = Path(args.file) if args.file else None

    print_header("MEET RECORDER - COMPONENT TESTS")
    print(f"Test output directory: {TEST_OUTPUT_DIR.absolute()}")
    print(f"Config profile: {config.get('active_profile', 'default')}")

    # Test 1: Audio capture
    if not args.skip_audio:
        results['audio'] = test_recorder.test_audio_capture(args.duration)
    else:
        results['audio'] = True
        print("\n⏭️  Skipping audio test")

    # Test 2: Screen capture
    if not args.skip_screen:
        results['screen'] = test_recorder.test_screen_capture(args.duration)
    else:
        results['screen'] = True
        print("\n⏭️  Skipping screen test")

    # Test 3: Combined recording
    if not args.skip_recorder:
        results['recorder'] = test_recorder.test_combined_recording(args.duration * 3)
    else:
        results['recorder'] = True
        print("\n⏭️  Skipping combined recording test")

    # Test 4: Transcription
    if not args.skip_transcriber:
        results['transcriber'] = test_transcriber.test_transcriber(args.model, test_file)
    else:
        results['transcriber'] = True
        print("\n⏭️  Skipping transcription test")

    # Test 5: Frame extraction
    if not args.skip_frames:
        results['frame_extractor'] = test_frame_extractor.test_frame_extractor(test_file, args.interval)
    else:
        results['frame_extractor'] = True
        print("\n⏭️  Skipping frame extraction test")

    # Test 6: Summarizer
    if not args.skip_summarizer:
        results['summarizer'] = test_summarizer.test_summarizer(args.llm_model)
    else:
        results['summarizer'] = True
        print("\n⏭️  Skipping summarizer test")

    # Test 7: Full pipeline
    if not args.skip_pipeline:
        results['pipeline'] = test_pipeline.test_pipeline(test_file)
    else:
        results['pipeline'] = True
        print("\n⏭️  Skipping pipeline test")

    return results


def print_summary(results: Dict[str, bool]):
    """Print test summary."""
    print_header("TEST SUMMARY")
    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for name, success in results.items():
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"  {status} {name}")

    print(f"\n  Total: {passed}/{total} tests passed")

    if passed == total:
        print("\n  🎉 All tests passed!")
    else:
        print(f"\n  ⚠️  {total - passed} test(s) failed")


def main():
    parser = argparse.ArgumentParser(
        description="Test Meet Recorder components",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python test_recording.py --all                    # Run all tests
  python test_recording.py --component recorder     # Test recording only
  python test_recording.py --component audio        # Test audio only
  python test_recording.py --component screen       # Test screen only
  python test_recording.py --component transcriber --model base --file sample.mp4
  python test_recording.py --component frame_extractor --file sample.mp4 --interval 10
  python test_recording.py --component summarizer --llm-model llama3.2
  python test_recording.py --component pipeline --file sample.mp4
  python test_recording.py --all --skip-audio --skip-screen  # Skip hardware tests
        """
    )

    parser.add_argument('--all', action='store_true', help='Run all tests')
    parser.add_argument('--component', choices=[
        'recorder', 'audio', 'screen', 'transcriber',
        'frame_extractor', 'summarizer', 'pipeline'
    ], help='Run specific component test')

    # Test parameters
    parser.add_argument('--duration', type=int, default=10, help='Test duration in seconds')
    parser.add_argument('--model', default='tiny', help='Whisper model (tiny, base, small, medium, large-v3)')
    parser.add_argument('--llm-model', default='llama3.2', help='Ollama model for summarization')
    parser.add_argument('--interval', type=int, default=30, help='Frame interval in seconds')
    parser.add_argument('--file', help='Test file path (for transcriber/frame_extractor/pipeline)')

    # Skip options
    parser.add_argument('--skip-audio', action='store_true', help='Skip audio test')
    parser.add_argument('--skip-screen', action='store_true', help='Skip screen test')
    parser.add_argument('--skip-recorder', action='store_true', help='Skip combined recording test')
    parser.add_argument('--skip-transcriber', action='store_true', help='Skip transcription test')
    parser.add_argument('--skip-frames', action='store_true', help='Skip frame extraction test')
    parser.add_argument('--skip-summarizer', action='store_true', help='Skip summarizer test')
    parser.add_argument('--skip-pipeline', action='store_true', help='Skip pipeline test')

    parser.add_argument('--cleanup', action='store_true', help='Clean up test files after')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose logging')
    parser.add_argument('--list', action='store_true', help='List available tests')

    args = parser.parse_args()

    # Setup logging
    log_level = 'DEBUG' if args.verbose else 'INFO'
    setup_logging(log_level)

    # Load config
    config_manager = ConfigManager()
    config = config_manager.load()

    # List tests
    if args.list:
        print("Available tests:")
        print("  recorder      - Combined audio + screen recording (30s)")
        print("  audio         - Audio capture only (10s)")
        print("  screen        - Screen capture only (10s)")
        print("  transcriber   - Transcription with faster-whisper")
        print("  frame_extractor - Frame extraction with scene detection")
        print("  summarizer    - LLM summarization with Ollama")
        print("  pipeline      - Full summarization pipeline")
        return 0

    # Validate args
    if not args.all and not args.component:
        parser.print_help()
        return 1

    # Setup test directories
    setup_test_dirs()

    try:
        if args.all:
            results = run_all_tests(config, args)
        else:
            # Run single component test
            results = {}

            test_recorder = TestRecorder(config)
            test_transcriber = TestTranscriber(config)
            test_frame_extractor = TestFrameExtractor(config)
            test_summarizer = TestSummarizer(config)
            test_pipeline = TestPipeline(config)

            test_file = Path(args.file) if args.file else None

            if args.component == 'audio':
                results['audio'] = test_recorder.test_audio_capture(args.duration)
            elif args.component == 'screen':
                results['screen'] = test_recorder.test_screen_capture(args.duration)
            elif args.component == 'recorder':
                results['recorder'] = test_recorder.test_combined_recording(args.duration * 3)
            elif args.component == 'transcriber':
                results['transcriber'] = test_transcriber.test_transcriber(args.model, test_file)
            elif args.component == 'frame_extractor':
                results['frame_extractor'] = test_frame_extractor.test_frame_extractor(test_file, args.interval)
            elif args.component == 'summarizer':
                results['summarizer'] = test_summarizer.test_summarizer(args.llm_model)
            elif args.component == 'pipeline':
                results['pipeline'] = test_pipeline.test_pipeline(test_file)

        print_summary(results)

        # Cleanup
        if args.cleanup:
            cleanup_test_dirs()
            print("\n🧹 Cleaned up test files")

        # Exit code
        all_passed = all(results.values()) if results else False
        return 0 if all_passed else 1

    except KeyboardInterrupt:
        print("\n\n⏹️  Tests interrupted by user")
        return 130
    except Exception as e:
        logging.error(f"Test error: {e}", exc_info=True)
        print(f"\n❌ Test error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())