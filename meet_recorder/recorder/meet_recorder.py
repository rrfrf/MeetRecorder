"""Core recording engine for Google Meet sessions."""
import os
import json
import time
import threading
import subprocess
import shutil
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, field, asdict
from enum import Enum
import logging

from .ffmpeg_wrapper import FFmpegWrapper, FFmpegCommand
from .window_finder import WindowFinder, WindowInfo, find_meet_window_interactive

logger = logging.getLogger(__name__)


class RecordingStatus(Enum):
    """Recording status enumeration."""
    IDLE = "idle"
    STARTING = "starting"
    RECORDING = "recording"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"
    DISK_LOW = "disk_low"


@dataclass
class RecordingConfig:
    """Configuration for recording session."""
    output_dir: str = "./recordings"
    segment_minutes: int = 30
    fps: int = 10
    crf: int = 28
    preset: str = "ultrafast"
    max_width: int = 1280
    audio_codec: str = "aac"
    audio_bitrate: str = "128k"
    audio_sample_rate: int = 44100
    audio_device: str = "default"
    draw_mouse: bool = True
    disk_warning_gb: float = 5.0
    disk_critical_gb: float = 2.0
    quality_preset: str = "medium"


# Quality presets
QUALITY_PRESETS = {
    "low": {"fps": 5, "crf": 32, "max_width": 854},
    "medium": {"fps": 10, "crf": 28, "max_width": 1280},
    "high": {"fps": 15, "crf": 23, "max_width": 1920},
}


@dataclass
class SegmentInfo:
    """Information about a recording segment."""
    index: int
    filename: str
    start_time: float  # Unix timestamp
    end_time: Optional[float] = None
    duration_seconds: float = 0
    size_bytes: int = 0
    status: str = "recording"  # recording, completed, error


@dataclass
class RecordingMetadata:
    """Complete metadata for a recording session."""
    session_id: str
    start_time: float
    end_time: Optional[float] = None
    total_duration_seconds: float = 0
    window_title: str = ""
    config: RecordingConfig = field(default_factory=RecordingConfig)
    segments: List[SegmentInfo] = field(default_factory=list)
    status: RecordingStatus = RecordingStatus.IDLE
    error_message: Optional[str] = None
    total_size_bytes: int = 0


class MeetRecorder:
    """Core recording engine for Google Meet sessions.

    Captures system audio (WASAPI loopback) and screen (gdigrab)
    simultaneously, with automatic segmentation and disk monitoring.
    """

    def __init__(self, config: Optional[RecordingConfig] = None):
        self.config = config or RecordingConfig()
        self._ffmpeg = FFmpegWrapper()
        self._window_finder = WindowFinder(self._ffmpeg)

        # Recording state
        self._status = RecordingStatus.IDLE
        self._metadata: Optional[RecordingMetadata] = None
        self._process: Optional[subprocess.Popen] = None
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._lock = threading.RLock()

        # Callbacks
        self._status_callback: Optional[Callable[[RecordingStatus, Dict], None]] = None
        self._segment_callback: Optional[Callable[[SegmentInfo], None]] = None
        self._error_callback: Optional[Callable[[str], None]] = None

        # Ensure output directory exists
        Path(self.config.output_dir).mkdir(parents=True, exist_ok=True)

    @property
    def status(self) -> RecordingStatus:
        """Get current recording status."""
        with self._lock:
            return self._status

    @property
    def metadata(self) -> Optional[RecordingMetadata]:
        """Get current recording metadata."""
        with self._lock:
            return self._metadata

    def set_callbacks(
        self,
        status_callback: Optional[Callable[[RecordingStatus, Dict], None]] = None,
        segment_callback: Optional[Callable[[SegmentInfo], None]] = None,
        error_callback: Optional[Callable[[str], None]] = None
    ) -> None:
        """Set callback functions for status updates."""
        self._status_callback = status_callback
        self._segment_callback = segment_callback
        self._error_callback = error_callback

    def _update_status(self, status: RecordingStatus, extra: Optional[Dict] = None) -> None:
        """Update status and trigger callback."""
        with self._lock:
            self._status = status
            if self._metadata:
                self._metadata.status = status
        if self._status_callback:
            try:
                self._status_callback(status, extra or {})
            except Exception as e:
                logger.error(f"Status callback error: {e}")

    def _emit_segment(self, segment: SegmentInfo) -> None:
        """Emit segment completion event."""
        if self._segment_callback:
            try:
                self._segment_callback(segment)
            except Exception as e:
                logger.error(f"Segment callback error: {e}")

    def _emit_error(self, message: str) -> None:
        """Emit error event."""
        logger.error(message)
        if self._error_callback:
            try:
                self._error_callback(message)
            except Exception as e:
                logger.error(f"Error callback error: {e}")

    def get_status(self) -> Dict[str, Any]:
        """Get detailed status information."""
        with self._lock:
            status_info = {
                "status": self._status.value,
                "session_id": self._metadata.session_id if self._metadata else None,
                "window_title": self._metadata.window_title if self._metadata else "",
                "elapsed_seconds": 0,
                "segments_completed": 0,
                "current_segment": None,
                "total_size_mb": 0,
                "disk_free_gb": self._get_disk_free_gb(),
            }

            if self._metadata:
                status_info["session_id"] = self._metadata.session_id
                status_info["window_title"] = self._metadata.window_title
                status_info["segments_completed"] = len([
                    s for s in self._metadata.segments if s.status == "completed"
                ])

                if self._metadata.start_time:
                    status_info["elapsed_seconds"] = time.time() - self._metadata.start_time

                current_segment = None
                for seg in self._metadata.segments:
                    if seg.status == "recording":
                        current_segment = {
                            "index": seg.index,
                            "filename": seg.filename,
                            "elapsed_seconds": time.time() - seg.start_time
                        }
                        break
                status_info["current_segment"] = current_segment

                status_info["total_size_mb"] = self._metadata.total_size_bytes / (1024 * 1024)

            return status_info

    def _get_disk_free_gb(self) -> float:
        """Get free disk space in GB for output directory."""
        try:
            usage = shutil.disk_usage(self.config.output_dir)
            return usage.free / (1024 ** 3)
        except Exception:
            return 0.0

    def _check_disk_space(self) -> bool:
        """Check if disk space is sufficient. Returns True if OK."""
        free_gb = self._get_disk_free_gb()

        if free_gb < self.config.disk_critical_gb:
            self._update_status(RecordingStatus.DISK_LOW)
            self._emit_error(f"Critical: Disk space low ({free_gb:.1f} GB free). Pausing recording.")
            return False
        elif free_gb < self.config.disk_warning_gb:
            self._emit_error(f"Warning: Disk space low ({free_gb:.1f} GB free).")

        return True

    def _generate_session_id(self) -> str:
        """Generate unique session ID."""
        return f"meeting_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    def _write_metadata(self) -> None:
        """Write metadata to JSON sidecar file."""
        if not self._metadata:
            return

        metadata_path = Path(self.config.output_dir) / f"{self._metadata.session_id}_metadata.json"

        # Convert to serializable dict
        data = {
            "session_id": self._metadata.session_id,
            "start_time": self._metadata.start_time,
            "end_time": self._metadata.end_time,
            "total_duration_seconds": self._metadata.total_duration_seconds,
            "window_title": self._metadata.window_title,
            "config": asdict(self._metadata.config),
            "segments": [asdict(s) for s in self._metadata.segments],
            "status": self._metadata.status.value,
            "error_message": self._metadata.error_message,
            "total_size_bytes": self._metadata.total_size_bytes,
        }

        try:
            with open(metadata_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to write metadata: {e}")

    def _monitor_recording(self) -> None:
        """Background thread to monitor recording health."""
        last_segment_check = 0
        segment_check_interval = 5  # seconds

        while not self._stop_event.is_set():
            time.sleep(1)

            with self._lock:
                if self._status not in (RecordingStatus.RECORDING, RecordingStatus.PAUSED):
                    break

                if not self._metadata:
                    break

                current_time = time.time()

                # Check disk space periodically
                if current_time - last_segment_check >= segment_check_interval:
                    last_segment_check = current_time

                    if not self._check_disk_space():
                        # Disk critical - pause recording
                        if self._status == RecordingStatus.RECORDING:
                            self._pause_recording_internal()
                        continue

                    # Resume if disk space recovered
                    if (self._status == RecordingStatus.PAUSED and
                        self._get_disk_free_gb() > self.config.disk_warning_gb):
                        self._resume_recording_internal()

                # Update segment sizes
                for segment in self._metadata.segments:
                    if segment.status in ("recording", "completed"):
                        segment_path = Path(self.config.output_dir) / segment.filename
                        if segment_path.exists():
                            new_size = segment_path.stat().st_size
                            if new_size != segment.size_bytes:
                                segment.size_bytes = new_size
                                self._metadata.total_size_bytes = sum(
                                    s.size_bytes for s in self._metadata.segments
                                )

                # Write metadata periodically
                self._write_metadata()

        # Final metadata write
        self._write_metadata()

    def _pause_recording_internal(self) -> None:
        """Pause recording by sending pause signal to ffmpeg."""
        if self._process and self._process.poll() is None:
            try:
                self._pause_event.set()
                self._update_status(RecordingStatus.PAUSED)
            except Exception as e:
                logger.error(f"Failed to pause recording: {e}")

    def _resume_recording_internal(self) -> None:
        """Resume recording after pause."""
        self._pause_event.clear()
        self._update_status(RecordingStatus.RECORDING)

    def start(
        self,
        window_title: str,
        config: Optional[RecordingConfig] = None
    ) -> bool:
        """Start recording a Google Meet session.

        Args:
            window_title: Title of the window to capture (e.g., "Google Meet - Chrome")
            config: Optional configuration override

        Returns:
            True if recording started successfully, False otherwise
        """
        with self._lock:
            if self._status != RecordingStatus.IDLE:
                self._emit_error(f"Cannot start: recorder is {self._status.value}")
                return False

            if config:
                self.config = config

            # Verify window exists
            windows = self._window_finder.find_meet_windows()
            matching = [w for w in windows if window_title.lower() in w.title.lower()]
            if not matching:
                # Try broader search
                all_windows = self._window_finder.find_all_windows()
                matching = [w for w in all_windows if window_title.lower() in w.title.lower()]
                if not matching:
                    self._emit_error(f"Window not found: {window_title}")
                    return False

            # Use exact window title from matched window
            actual_title = matching[0].title

            # Validate window is capturable
            capturable, msg = self._window_finder.validate_window_capturable(matching[0])
            if not capturable:
                self._emit_error(f"Window not capturable: {msg}")
                return False

            # Initialize metadata
            session_id = self._generate_session_id()
            self._metadata = RecordingMetadata(
                session_id=session_id,
                start_time=time.time(),
                window_title=actual_title,
                config=self.config,
                status=RecordingStatus.STARTING
            )

            # Check disk space
            if not self._check_disk_space():
                self._update_status(RecordingStatus.ERROR)
                self._emit_error("Insufficient disk space")
                return False

            self._update_status(RecordingStatus.STARTING)
            self._stop_event.clear()
            self._pause_event.clear()

            # Build ffmpeg command
            output_path = Path(self.config.output_dir) / f"{session_id}.mp4"
            segment_time = self.config.segment_minutes * 60

            cmd: FFmpegCommand = self._ffmpeg.build_combined_capture_cmd(
                output_path=output_path,
                window_title=actual_title,
                audio_device=self.config.audio_device,
                fps=self.config.fps,
                crf=self.config.crf,
                preset=self.config.preset,
                max_width=self.config.max_width,
                audio_codec=self.config.audio_codec,
                audio_bitrate=self.config.audio_bitrate,
                audio_sample_rate=self.config.audio_sample_rate,
                segment_time=segment_time,
                show_mouse=self.config.draw_mouse
            )

            logger.info(f"Starting recording: {cmd.description}")
            logger.debug(f"Command: {cmd}")

            try:
                # Start ffmpeg process
                self._process = subprocess.Popen(
                    cmd.cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )

                # Give ffmpeg a moment to start
                time.sleep(2)

                if self._process.poll() is not None:
                    # Process already exited
                    stdout, stderr = self._process.communicate()
                    self._emit_error(f"FFmpeg failed to start: {stderr}")
                    self._update_status(RecordingStatus.ERROR)
                    return False

                self._update_status(RecordingStatus.RECORDING)
                if self._metadata:
                    self._metadata.status = RecordingStatus.RECORDING

                # Start monitoring thread
                self._monitor_thread = threading.Thread(target=self._monitor_recording, daemon=True)
                self._monitor_thread.start()

                logger.info(f"Recording started: {session_id}")
                return True

            except Exception as e:
                self._emit_error(f"Failed to start recording: {e}")
                self._update_status(RecordingStatus.ERROR)
                return False

    def stop(self) -> Optional[RecordingMetadata]:
        """Stop recording and return metadata.

        Returns:
            RecordingMetadata if recording was stopped, None if not recording
        """
        with self._lock:
            if self._status not in (RecordingStatus.RECORDING, RecordingStatus.PAUSED, RecordingStatus.STARTING):
                return self._metadata

            self._update_status(RecordingStatus.STOPPING)
            self._stop_event.set()

        # Wait for process to finish
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            except Exception as e:
                logger.error(f"Error stopping ffmpeg: {e}")

        # Wait for monitor thread
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=5)

        with self._lock:
            if self._metadata:
                self._metadata.end_time = time.time()
                self._metadata.total_duration_seconds = self._metadata.end_time - self._metadata.start_time
                self._metadata.status = RecordingStatus.STOPPED

                # Scan for segment files
                self._scan_segments()
                self._write_metadata()

            self._update_status(RecordingStatus.STOPPED)
            self._process = None
            self._monitor_thread = None

            return self._metadata

    def _scan_segments(self) -> None:
        """Scan output directory for segment files."""
        if not self._metadata:
            return

        self._metadata.segments = []
        self._metadata.total_size_bytes = 0

        output_dir = Path(self.config.output_dir)
        session_id = self._metadata.session_id

        # Find all segment files for this session
        segment_pattern = f"{session_id}_*.mp4"
        segment_files = sorted(output_dir.glob(segment_pattern))

        for idx, seg_file in enumerate(segment_files):
            try:
                stat = seg_file.stat()
                duration = self._ffmpeg.get_duration(seg_file)

                segment = SegmentInfo(
                    index=idx,
                    filename=seg_file.name,
                    start_time=self._metadata.start_time + (idx * self.config.segment_minutes * 60),
                    end_time=self._metadata.start_time + ((idx + 1) * self.config.segment_minutes * 60),
                    duration_seconds=duration,
                    size_bytes=stat.st_size,
                    status="completed"
                )
                self._metadata.segments.append(segment)
                self._metadata.total_size_bytes += stat.st_size
            except Exception as e:
                logger.error(f"Error scanning segment {seg_file}: {e}")

        # If no segments found, check for single file
        if not self._metadata.segments:
            single_file = output_dir / f"{session_id}.mp4"
            if single_file.exists():
                try:
                    stat = single_file.stat()
                    duration = self._ffmpeg.get_duration(single_file)
                    segment = SegmentInfo(
                        index=0,
                        filename=single_file.name,
                        start_time=self._metadata.start_time,
                        end_time=self._metadata.end_time or time.time(),
                        duration_seconds=duration,
                        size_bytes=stat.st_size,
                        status="completed"
                    )
                    self._metadata.segments.append(segment)
                    self._metadata.total_size_bytes = stat.st_size
                except Exception as e:
                    logger.error(f"Error scanning single file: {e}")

    def pause(self) -> bool:
        """Pause recording (if supported)."""
        with self._lock:
            if self._status != RecordingStatus.RECORDING:
                return False

            self._pause_recording_internal()
            return True

    def resume(self) -> bool:
        """Resume recording after pause."""
        with self._lock:
            if self._status != RecordingStatus.PAUSED:
                return False

            self._resume_recording_internal()
            return True

    def list_meet_windows(self) -> List[WindowInfo]:
        """List available Google Meet windows."""
        return self._window_finder.find_meet_windows()

    def list_all_windows(self) -> List[WindowInfo]:
        """List all capturable windows."""
        return self._window_finder.find_all_windows()

    def test_audio_capture(self, duration: int = 5) -> bool:
        """Test audio capture with a short recording."""
        test_file = Path(self.config.output_dir) / "test_audio.m4a"
        cmd: FFmpegCommand = self._ffmpeg.build_audio_capture_cmd(
            output_path=test_file,
            device=self.config.audio_device,
            codec=self.config.audio_codec,
            bitrate=self.config.audio_bitrate,
            sample_rate=self.config.audio_sample_rate,
            duration=duration
        )

        result = cmd.run(timeout=duration + 10)
        if result.returncode == 0 and test_file.exists():
            test_file.unlink()
            return True
        return False

    def test_screen_capture(self, window_title: str, duration: int = 5) -> bool:
        """Test screen capture with a short recording."""
        test_file = Path(self.config.output_dir) / "test_screen.mp4"
        cmd: FFmpegCommand = self._ffmpeg.build_screen_capture_cmd(
            output_path=test_file,
            window_title=window_title,
            fps=self.config.fps,
            crf=self.config.crf,
            preset=self.config.preset,
            max_width=self.config.max_width,
            show_mouse=self.config.draw_mouse,
            duration=duration
        )

        result = cmd.run(timeout=duration + 10)
        if result.returncode == 0 and test_file.exists():
            test_file.unlink()
            return True
        return False

    @staticmethod
    def load_metadata(metadata_path: str) -> Optional[RecordingMetadata]:
        """Load metadata from JSON sidecar file."""
        try:
            with open(metadata_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            config = RecordingConfig(**data.get("config", {}))
            segments = [SegmentInfo(**s) for s in data.get("segments", [])]

            metadata = RecordingMetadata(
                session_id=data["session_id"],
                start_time=data["start_time"],
                end_time=data.get("end_time"),
                total_duration_seconds=data.get("total_duration_seconds", 0),
                window_title=data.get("window_title", ""),
                config=config,
                segments=segments,
                status=RecordingStatus(data.get("status", "stopped")),
                error_message=data.get("error_message"),
                total_size_bytes=data.get("total_size_bytes", 0)
            )
            return metadata
        except Exception as e:
            logger.error(f"Failed to load metadata: {e}")
            return None

    @staticmethod
    def list_recordings(output_dir: str) -> List[RecordingMetadata]:
        """List all recording sessions in output directory."""
        recordings = []
        path = Path(output_dir)
        for metadata_file in path.glob("*_metadata.json"):
            metadata = MeetRecorder.load_metadata(str(metadata_file))
            if metadata:
                recordings.append(metadata)
        return sorted(recordings, key=lambda r: r.start_time, reverse=True)


def test_recording(duration: int = 10) -> bool:
    """Test recording with default settings."""
    print(f"Testing recording for {duration} seconds...")

    config = RecordingConfig(
        output_dir=Path("./test_recordings"),
        segment_minutes=30,
        fps=10,
        crf=28,
        max_width=1280
    )

    recorder = MeetRecorder(config)

    # Find Meet window
    window = recorder._window_finder.get_best_meet_window()
    if not window:
        print("No Google Meet window found. Please open a Meet tab.")
        return False

    print(f"Found window: {window.title}")

    # Test capturable
    capturable, msg = recorder._window_finder.validate_window_capturable(window)
    print(f"Capturable: {capturable} - {msg}")
    if not capturable:
        return False

    # Progress callback
    def on_progress(progress, msg):
        print(f"\r{msg} ({progress:.1f}%)", end="", flush=True)

    recorder.on('progress', on_progress)
    recorder.on('error', lambda e: print(f"\nError: {e}"))
    recorder.on('state_change', lambda old, new: print(f"\nState: {old.value} -> {new.value}"))

    # Start recording
    if not recorder.start(window_info=window):
        print("Failed to start recording")
        return False

    # Wait for duration
    print(f"\nRecording for {duration} seconds...")
    import time
    time.sleep(duration)

    # Stop
    meta = recorder.stop()
    if meta:
        print(f"\nRecording completed!")
        print(f"  Duration: {meta.total_duration:.1f}s")
        print(f"  Segments: {len(meta.segments)}")
        print(f"  Size: {meta.total_size_bytes / (1024*1024):.1f} MB")
        return True
    else:
        print("\nRecording failed")
        return False


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1 and sys.argv[1] == "test":
        duration = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        success = test_recording(duration)
        sys.exit(0 if success else 1)
    else:
        print("Usage: python -m meet_recorder.recorder.meet_recorder test [duration_seconds]")