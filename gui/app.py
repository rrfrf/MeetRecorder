"""
Main GUI application using CustomTkinter.
"""
import os
import sys
import threading
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
import customtkinter as ctk
from datetime import datetime

from ..recorder import MeetRecorder, RecordingConfig, RecordingStatus, QUALITY_PRESETS
from ..summarizer import (
    Transcriber,
    FrameExtractor,
    LLMSummarizer,
    ReportGenerator,
    SummarizationPipeline,
    PipelineConfig,
    PipelineResult,
    PipelineStage,
)
from ..utils.config import ConfigManager
from ..utils.logging import setup_logging

from .record_tab import RecordTab
from .recordings_tab import RecordingsTab
from .settings_tab import SettingsTab


class MeetRecorderApp(ctk.CTk):
    """Main application window."""

    def __init__(self):
        super().__init__()

        # Setup
        self.config_manager = ConfigManager()
        self.config = self.config_manager.load()
        setup_logging(self.config.get('log_level', 'INFO'))
        self.logger = logging.getLogger(__name__)

        # Core components
        self.recorder = MeetRecorder(self._create_recording_config())
        self.transcriber = Transcriber(
            model=self.config.get('transcription_model', 'base'),
            device=self.config.get('transcription_device', 'auto'),
            compute_type=self.config.get('transcription_compute_type', 'int8')
        )
        self.frame_extractor = FrameExtractor(
            interval_seconds=self.config.get('frame_interval', 30),
            scene_threshold=self.config.get('scene_threshold', 0.3)
        )
        self.summarizer = LLMSummarizer(
            ollama_host=self.config.get('ollama_host', 'http://localhost:11434'),
            model=self.config.get('llm_model', 'llama3.2'),
            temperature=self.config.get('llm_temperature', 0.3),
            max_tokens=self.config.get('llm_max_tokens', 8192)
        )
        self.report_generator = ReportGenerator()

        # State
        self.current_recording_meta = None
        self.summarization_thread = None
        self.stop_summarization = False

        # Window setup
        self._setup_window()
        self._setup_theme()
        self._create_layout()
        self._bind_hotkeys()
        self._setup_system_tray()

        # Callbacks
        self.recorder.on('state_change', self._on_recorder_state_change)
        self.recorder.on('progress', self._on_recorder_progress)
        self.recorder.on('error', self._on_recorder_error)
        self.recorder.on('segment_complete', self._on_segment_complete)

        # Load recordings list
        self._refresh_recordings()

        self.logger.info("MeetRecorderApp initialized")

    def _setup_window(self):
        """Configure main window."""
        self.title("Meet Recorder")
        self.geometry("1000x700")
        self.minsize(900, 600)

        # Set icon
        icon_path = Path(__file__).parent.parent.parent / "assets" / "icon.ico"
        if icon_path.exists():
            self.iconbitmap(str(icon_path))

        # Handle close
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_theme(self):
        """Apply theme from config."""
        theme = self.config.get('theme', 'system')
        ctk.set_appearance_mode(theme)
        ctk.set_default_color_theme("blue")

    def _create_layout(self):
        """Create main layout with tabs."""
        # Configure grid
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header
        self.header_frame = ctk.CTkFrame(self, height=60, corner_radius=0)
        self.header_frame.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
        self.header_frame.grid_propagate(False)
        self.header_frame.grid_columnconfigure(1, weight=1)

        # App title
        self.title_label = ctk.CTkLabel(
            self.header_frame,
            text="🎥 Meet Recorder",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        self.title_label.grid(row=0, column=0, padx=20, pady=10, sticky="w")

        # Status indicator in header
        self.header_status = ctk.CTkLabel(
            self.header_frame,
            text="● Ready",
            font=ctk.CTkFont(size=12),
            text_color="green"
        )
        self.header_status.grid(row=0, column=2, padx=20, pady=10, sticky="e")

        # Tab view
        self.tabview = ctk.CTkTabview(self, corner_radius=8)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)

        # Create tabs
        self.tab_record = self.tabview.add("🔴 Record")
        self.tab_recordings = self.tabview.add("📁 Recordings")
        self.tab_settings = self.tabview.add("⚙ Settings")

        # Initialize tab contents
        self.record_tab = RecordTab(self.tab_record, self)
        self.recordings_tab = RecordingsTab(self.tab_recordings, self)
        self.settings_tab = SettingsTab(self.tab_settings, self)

        # Set default tab
        self.tabview.set("🔴 Record")

    def _bind_hotkeys(self):
        """Bind global hotkeys."""
        try:
            import keyboard
            record_hotkey = self.config.get('hotkey_record', 'ctrl+r')
            stop_hotkey = self.config.get('hotkey_stop', 'ctrl+s')

            keyboard.add_hotkey(record_hotkey, self._hotkey_record)
            keyboard.add_hotkey(stop_hotkey, self._hotkey_stop)
            self.logger.info(f"Hotkeys registered: Record={record_hotkey}, Stop={stop_hotkey}")
        except ImportError:
            self.logger.warning("keyboard module not available, hotkeys disabled")
        except Exception as e:
            self.logger.error(f"Failed to register hotkeys: {e}")

    def _hotkey_record(self):
        """Hotkey handler for starting recording."""
        if self.recorder.state == RecordingStatus.IDLE:
            self.after(0, self.record_tab.start_recording)

    def _hotkey_stop(self):
        """Hotkey handler for stopping recording."""
        if self.recorder.state in (RecordingStatus.RECORDING, RecordingStatus.PAUSED):
            self.after(0, self.record_tab.stop_recording)

    def _setup_system_tray(self):
        """Setup system tray icon."""
        try:
            import pystray
            from PIL import Image, ImageDraw

            # Create tray icon
            image = Image.new('RGB', (64, 64), color=(74, 144, 217))
            draw = ImageDraw.Draw(image)
            draw.ellipse([16, 16, 48, 48], fill=(255, 255, 255))
            draw.ellipse([24, 24, 40, 40], fill=(74, 144, 217))

            menu = pystray.Menu(
                pystray.MenuItem("Show", self._tray_show),
                pystray.MenuItem("Record", self._tray_record, enabled=lambda: self.recorder.state == RecordingStatus.IDLE),
                pystray.MenuItem("Stop", self._tray_stop, enabled=lambda: self.recorder.state == RecordingStatus.RECORDING),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Exit", self._tray_exit)
            )

            self.tray_icon = pystray.Icon("meet_recorder", image, "Meet Recorder", menu)
            self.tray_thread = threading.Thread(target=self.tray_icon.run, daemon=True)
            self.tray_thread.start()
            self.logger.info("System tray initialized")
        except ImportError:
            self.logger.warning("pystray not available, system tray disabled")
            self.tray_icon = None
        except Exception as e:
            self.logger.error(f"Failed to setup system tray: {e}")
            self.tray_icon = None

    def _tray_show(self):
        """Show window from tray."""
        self.after(0, self.deiconify)
        self.after(0, self.lift)

    def _tray_record(self):
        """Start recording from tray."""
        if self.recorder.state == RecordingStatus.IDLE:
            self.after(0, self.record_tab.start_recording)

    def _tray_stop(self):
        """Stop recording from tray."""
        if self.recorder.state == RecordingStatus.RECORDING:
            self.after(0, self.record_tab.stop_recording)

    def _tray_exit(self):
        """Exit from tray."""
        self.after(0, self._on_close)

    def _create_recording_config(self) -> RecordingConfig:
        """Create recording config from settings."""
        return RecordingConfig(
            output_dir=Path(self.config.get('output_dir', './recordings')),
            segment_minutes=self.config.get('segment_minutes', 30),
            fps=self.config.get('video_fps', 10),
            crf=self.config.get('video_crf', 28),
            preset=self.config.get('video_preset', 'ultrafast'),
            max_width=self.config.get('video_max_width', 1280),
            audio_codec=self.config.get('audio_codec', 'aac'),
            audio_bitrate=self.config.get('audio_bitrate', '128k'),
            audio_sample_rate=self.config.get('audio_sample_rate', 44100),
            audio_device=self.config.get('audio_device', 'default'),
            draw_mouse=self.config.get('show_mouse', True),
            disk_critical_gb=self.config.get('min_disk_space_gb', 2.0),
            disk_warning_gb=self.config.get('resume_disk_space_gb', 5.0)
        )

    def update_recorder_config(self):
        """Update recorder with new config."""
        self.recorder.config = self._create_recording_config()

    # Recorder callbacks
    def _on_recorder_state_change(self, old_state: RecordingStatus, new_state: RecordingStatus):
        """Handle recorder state changes."""
        self.after(0, lambda: self.record_tab.on_state_change(old_state, new_state))
        self.after(0, lambda: self._update_header_status(new_state))

    def _on_recorder_progress(self, progress: float, message: str):
        """Handle recorder progress updates."""
        self.after(0, lambda: self.record_tab.on_progress(progress, message))

    def _on_recorder_error(self, error: str):
        """Handle recorder errors."""
        self.after(0, lambda: self.record_tab.on_error(error))
        self.after(0, lambda: self._show_error("Recording Error", error))

    def _on_segment_complete(self, segment_info):
        """Handle segment completion."""
        self.after(0, lambda: self.recordings_tab.refresh())

    def _update_header_status(self, state: RecordingStatus):
        """Update header status indicator."""
        status_config = {
            RecordingStatus.IDLE: ("● Ready", "green"),
            RecordingStatus.STARTING: ("● Starting...", "orange"),
            RecordingStatus.RECORDING: ("● RECORDING", "red"),
            RecordingStatus.PAUSED: ("● Paused", "orange"),
            RecordingStatus.STOPPING: ("● Stopping...", "orange"),
            RecordingStatus.ERROR: ("● Error", "red"),
        }
        text, color = status_config.get(state, ("● Unknown", "gray"))
        self.header_status.configure(text=text, text_color=color)

    def _refresh_recordings(self):
        """Refresh recordings list."""
        self.recordings_tab.refresh()

    def _show_error(self, title: str, message: str):
        """Show error dialog."""
        ctk.CTkMessageBox(title=title, message=message, icon="cancel")

    def _show_info(self, title: str, message: str):
        """Show info dialog."""
        ctk.CTkMessageBox(title=title, message=message, icon="info")

    def _on_close(self):
        """Handle window close."""
        if self.recorder.state in (RecordingStatus.RECORDING, RecordingStatus.PAUSED, RecordingStatus.STARTING):
            # Ask to stop recording first
            dialog = ctk.CTkMessageBox(
                title="Recording in Progress",
                message="A recording is in progress. Stop recording before exiting?",
                icon="warning",
                option_1="Stop & Exit",
                option_2="Minimize to Tray",
                option_3="Cancel"
            )
            choice = dialog.get()
            if choice == "Stop & Exit":
                self.recorder.stop()
                self._cleanup_and_exit()
            elif choice == "Minimize to Tray":
                self.withdraw()
            # Cancel does nothing
        else:
            self._cleanup_and_exit()

    def _cleanup_and_exit(self):
        """Cleanup and exit application."""
        # Stop summarization if running
        self.stop_summarization = True
        if self.summarization_thread and self.summarization_thread.is_alive():
            self.summarization_thread.join(timeout=2)

        # Cleanup tray
        if self.tray_icon:
            self.tray_icon.stop()

        # Save config
        self.config_manager.save(self.config)

        self.logger.info("Application closing")
        self.quit()
        self.destroy()
        sys.exit(0)

    def run_summarization(self, recording_meta, progress_callback=None):
        """Run summarization in background thread using the new pipeline."""
        if self.summarization_thread and self.summarization_thread.is_alive():
            self.logger.warning("Summarization already in progress")
            return

        self.stop_summarization = False
        self.summarization_thread = threading.Thread(
            target=self._summarization_worker,
            args=(recording_meta, progress_callback),
            daemon=True
        )
        self.summarization_thread.start()

    def _summarization_worker(self, recording_meta, progress_callback):
        """Background worker for summarization using SummarizationPipeline."""
        try:
            self.logger.info(f"Starting summarization for {recording_meta.session_id}")

            # Find video files
            video_files = self._get_video_files(recording_meta)
            if not video_files:
                raise ValueError("No video files found for recording")

            # Use the first video file (or combined if multiple segments)
            # For multi-segment recordings, we'll process the first segment
            # The pipeline handles long recordings via chunking
            video_file = video_files[0]

            # Create output directory for this summarization
            output_dir = video_file.parent / f"{recording_meta.session_id}_summary"

            # Build pipeline config from app settings
            pipeline_config = PipelineConfig(
                video_path=video_file,
                output_dir=output_dir,
                whisper_model=self.config.get('transcription_model', 'base'),
                whisper_device=self.config.get('transcription_device', 'auto'),
                whisper_compute_type=self.config.get('transcription_compute_type', 'int8'),
                whisper_language=self.config.get('transcription_language', 'auto'),
                frame_interval=self.config.get('frame_interval', 30),
                scene_threshold=self.config.get('scene_threshold', 0.3),
                max_frame_width=self.config.get('max_frame_width', 720),
                frame_quality=self.config.get('frame_quality', 85),
                ollama_host=self.config.get('ollama_host', 'http://localhost:11434'),
                ollama_model=self.config.get('llm_model', 'llama3.2'),
                ollama_temperature=self.config.get('llm_temperature', 0.3),
                ollama_max_tokens=self.config.get('llm_max_tokens', 4096),
                include_screenshots=True,
                embed_images_in_html=self.config.get('embed_images_in_html', False),
                copy_screenshots=True,
                report_template=self.config.get('report_template', 'default'),
                keep_temp_files=self.config.get('keep_temp_files', False),
                max_transcript_chars=self.config.get('max_transcript_chars', 50000),
            )

            # Progress mapping from pipeline stages to 0-100
            stage_progress = {
                PipelineStage.EXTRACTING_AUDIO: (0, 10),
                PipelineStage.TRANSCRIBING: (10, 40),
                PipelineStage.EXTRACTING_FRAMES: (40, 60),
                PipelineStage.SUMMARIZING: (60, 90),
                PipelineStage.GENERATING_REPORTS: (90, 100),
            }

            def pipeline_progress(stage: PipelineStage, percent: float, message: str):
                if self.stop_summarization:
                    # Can't actually stop the pipeline mid-run easily, but we can note it
                    return

                if progress_callback:
                    start_pct, end_pct = stage_progress.get(stage, (0, 100))
                    overall_pct = start_pct + (percent / 100.0) * (end_pct - start_pct)
                    self.after(0, lambda: progress_callback(overall_pct, message))

            # Create and run pipeline
            pipeline = SummarizationPipeline(
                config=pipeline_config,
                progress_callback=pipeline_progress
            )

            result = pipeline.run()

            if self.stop_summarization:
                return

            if result.success:
                self.logger.info(f"Summarization complete for {recording_meta.session_id}")

                # Notify UI with summary and report paths
                self.after(0, lambda: self.recordings_tab.on_summarization_complete(
                    recording_meta.session_id,
                    result.summary,
                    result.report_paths
                ))
            else:
                raise RuntimeError(result.error or "Pipeline failed")

        except Exception as e:
            self.logger.error(f"Summarization failed: {e}", exc_info=True)
            self.after(0, lambda: self._show_error("Summarization Error", str(e)))
            if progress_callback:
                self.after(0, lambda: progress_callback(0, f"Error: {e}"))

    def _get_video_files(self, recording_meta) -> List[Path]:
        """Get video files for a recording."""
        output_dir = Path(self.config.get('output_dir', './recordings'))
        video_files = []

        for segment in recording_meta.segments:
            video_path = output_dir / segment.filename
            if video_path.exists():
                video_files.append(video_path)

        # If no segments, check for single file
        if not video_files:
            single_file = output_dir / f"{recording_meta.session_id}.mp4"
            if single_file.exists():
                video_files.append(single_file)

        return sorted(video_files)


def format_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_duration(seconds: float) -> str:
    """Format duration as human readable string."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


if __name__ == "__main__":
    # Test run
    app = MeetRecorderApp()
    app.mainloop()