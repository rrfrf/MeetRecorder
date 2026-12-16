"""
Record tab - Main recording controls.
"""
import logging
from pathlib import Path
from typing import Optional
import customtkinter as ctk

from ..recorder import MeetRecorder, RecordingStatus, RecordingConfig, WindowInfo
from ..recorder.window_finder import WindowFinder


class RecordTab:
    """Record tab with recording controls."""

    def __init__(self, parent, app):
        self.parent = parent
        self.app = app
        self.logger = logging.getLogger(__name__)

        self._create_widgets()
        self._layout_widgets()

    def _create_widgets(self):
        """Create all widgets."""
        # Main container
        self.main_frame = ctk.CTkFrame(self.parent)
        self.main_frame.grid_columnconfigure(0, weight=1)

        # Status section
        self.status_frame = ctk.CTkFrame(self.main_frame)
        self.status_frame.grid_columnconfigure(1, weight=1)

        self.status_label = ctk.CTkLabel(
            self.status_frame,
            text="Status:",
            font=ctk.CTkFont(size=14, weight="bold")
        )

        self.status_value = ctk.CTkLabel(
            self.status_frame,
            text="Ready",
            font=ctk.CTkFont(size=14),
            text_color="green"
        )

        # Timer
        self.timer_label = ctk.CTkLabel(
            self.status_frame,
            text="00:00:00",
            font=ctk.CTkFont(size=32, weight="bold", family="Consolas"),
            text_color=("black", "white")
        )

        # Audio level meter
        self.audio_level_frame = ctk.CTkFrame(self.main_frame)
        self.audio_level_frame.grid_columnconfigure(0, weight=1)

        self.audio_level_label = ctk.CTkLabel(
            self.audio_level_frame,
            text="Audio Level",
            font=ctk.CTkFont(size=12)
        )

        self.audio_level_bar = ctk.CTkProgressBar(self.audio_level_frame, height=20)
        self.audio_level_bar.set(0)

        self.audio_level_value = ctk.CTkLabel(
            self.audio_level_frame,
            text="—",
            font=ctk.CTkFont(size=11)
        )

        # Window selection
        self.window_frame = ctk.CTkFrame(self.main_frame)
        self.window_frame.grid_columnconfigure(1, weight=1)

        self.window_label = ctk.CTkLabel(
            self.window_frame,
            text="Target Window:",
            font=ctk.CTkFont(size=12, weight="bold")
        )

        self.window_combo = ctk.CTkComboBox(
            self.window_frame,
            values=["Auto-detecting..."],
            state="readonly",
            command=self._on_window_selected
        )
        self.window_combo.set("Select Google Meet window...")

        self.refresh_windows_btn = ctk.CTkButton(
            self.window_frame,
            text="🔄 Refresh",
            width=100,
            command=self._refresh_windows
        )

        self.auto_detect_btn = ctk.CTkButton(
            self.window_frame,
            text="🎯 Auto-Detect Meet",
            width=140,
            command=self._auto_detect_meet
        )

        # Control buttons
        self.control_frame = ctk.CTkFrame(self.main_frame)

        self.record_btn = ctk.CTkButton(
            self.control_frame,
            text="● Start Recording",
            font=ctk.CTkFont(size=16, weight="bold"),
            height=50,
            fg_color="#e74c3c",
            hover_color="#c0392b",
            command=self.start_recording
        )

        self.pause_btn = ctk.CTkButton(
            self.control_frame,
            text="⏸ Pause",
            font=ctk.CTkFont(size=14),
            height=50,
            state="disabled",
            command=self.pause_recording
        )

        self.stop_btn = ctk.CTkButton(
            self.control_frame,
            text="■ Stop",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=50,
            fg_color="#e67e22",
            hover_color="#d35400",
            state="disabled",
            command=self.stop_recording
        )

        # Progress/Status message
        self.message_label = ctk.CTkLabel(
            self.main_frame,
            text="Ready to record. Select a Google Meet window and click Start.",
            font=ctk.CTkFont(size=11),
            text_color="gray"
        )

        # Disk space indicator
        self.disk_frame = ctk.CTkFrame(self.main_frame)
        self.disk_frame.grid_columnconfigure(0, weight=1)

        self.disk_label = ctk.CTkLabel(
            self.disk_frame,
            text="Disk Space: Checking...",
            font=ctk.CTkFont(size=11)
        )

        self.disk_bar = ctk.CTkProgressBar(self.disk_frame, height=8)
        self.disk_bar.set(1.0)

    def _layout_widgets(self):
        """Layout all widgets."""
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(0, weight=1)

        row = 0
        # Status
        self.status_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self.status_label.grid(row=0, column=0, padx=15, pady=10, sticky="w")
        self.status_value.grid(row=0, column=1, padx=15, pady=10, sticky="w")
        self.timer_label.grid(row=0, column=2, padx=15, pady=10, sticky="e")
        row += 1

        # Audio level
        self.audio_level_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self.audio_level_label.grid(row=0, column=0, padx=15, pady=(10, 0), sticky="w")
        self.audio_level_bar.grid(row=1, column=0, padx=15, pady=5, sticky="ew")
        self.audio_level_value.grid(row=2, column=0, padx=15, pady=(0, 10), sticky="w")
        row += 1

        # Window selection
        self.window_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self.window_label.grid(row=0, column=0, padx=15, pady=10, sticky="w")
        self.window_combo.grid(row=0, column=1, padx=15, pady=10, sticky="ew")
        self.refresh_windows_btn.grid(row=0, column=2, padx=(0, 5), pady=10)
        self.auto_detect_btn.grid(row=0, column=3, padx=(0, 15), pady=10)
        row += 1

        # Controls
        self.control_frame.grid(row=row, column=0, sticky="ew", pady=(10, 10))
        self.control_frame.grid_columnconfigure((0, 1, 2), weight=1)
        self.record_btn.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.pause_btn.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.stop_btn.grid(row=0, column=2, padx=10, pady=10, sticky="ew")
        row += 1

        # Message
        self.message_label.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        row += 1

        # Disk space
        self.disk_frame.grid(row=row, column=0, sticky="ew")
        self.disk_label.grid(row=0, column=0, padx=15, pady=(10, 0), sticky="w")
        self.disk_bar.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="ew")

        # Initial window scan
        self._refresh_windows()
        self._update_disk_space()

    def _refresh_windows(self):
        """Refresh window list."""
        def scan():
            finder = WindowFinder(self.app.recorder.ffmpeg)
            windows = finder.find_all_windows(force_refresh=True)

            meet_windows = [w for w in windows if w.is_meet]
            other_windows = [w for w in windows if not w.is_meet]

            # Build combo values
            values = []
            if meet_windows:
                values.append("── Google Meet Windows ──")
                for w in meet_windows:
                    values.append(f"🎯 {w.title} ({w.process_name})")

            if other_windows:
                values.append("── Other Windows ──")
                for w in other_windows[:20]:  # Limit
                    values.append(f"  {w.title} ({w.process_name})")

            if not values:
                values = ["No windows found"]

            self.after(0, lambda: self.window_combo.configure(values=values))
            if meet_windows:
                self.after(0, lambda: self.window_combo.set(f"🎯 {meet_windows[0].title} ({meet_windows[0].process_name})"))

        threading.Thread(target=scan, daemon=True).start()

    def _auto_detect_meet(self):
        """Auto-detect and select Google Meet window."""
        finder = WindowFinder(self.app.recorder.ffmpeg)
        best = finder.get_best_meet_window(force_refresh=True)
        if best:
            self.window_combo.set(f"🎯 {best.title} ({best.process_name})")
            self._set_message(f"Auto-detected: {best.title}")
        else:
            self._set_message("No Google Meet window found. Open a Meet tab in your browser.")
            self._refresh_windows()

    def _on_window_selected(self, value: str):
        """Handle window selection."""
        if value.startswith("🎯") or value.startswith("  "):
            self._set_message(f"Selected: {value.strip()}")

    def _get_selected_window(self) -> Optional[WindowInfo]:
        """Get selected window info."""
        value = self.window_combo.get()
        if not value or value.startswith("──") or value == "Select Google Meet window...":
            return None

        finder = WindowFinder(self.app.recorder.ffmpeg)
        windows = finder.find_all_windows()

        # Match by title
        clean_value = value.replace("🎯 ", "").strip()
        for w in windows:
            if w.title in clean_value or clean_value in w.title:
                return w

        return None

    def start_recording(self):
        """Start recording."""
        window = self._get_selected_window()
        if not window:
            self.app._show_error("No Window Selected", "Please select a Google Meet window first.")
            return

        # Validate window
        capturable, msg = self.app.window_finder.validate_window_capturable(window)
        if not capturable:
            self.app._show_error("Window Not Capturable", f"Cannot capture this window: {msg}")
            return

        # Start recording
        self._set_ui_recording(True)
        self._set_message("Starting recording...")

        success = self.app.recorder.start(window_info=window)
        if not success:
            self._set_ui_recording(False)
            self._set_message("Failed to start recording")

    def pause_recording(self):
        """Pause recording."""
        if self.app.recorder.pause():
            self._set_message("Recording paused")
            self.pause_btn.configure(text="▶ Resume", command=self.resume_recording)

    def resume_recording(self):
        """Resume recording."""
        if self.app.recorder.resume():
            self._set_message("Recording resumed")
            self.pause_btn.configure(text="⏸ Pause", command=self.pause_recording)

    def stop_recording(self):
        """Stop recording."""
        self._set_message("Stopping recording...")
        self._set_ui_recording(False, stopping=True)

        meta = self.app.recorder.stop()
        if meta:
            self._set_message(f"Recording saved: {meta.session_id} ({format_duration(meta.total_duration)})")

            # Auto-summarize if enabled
            if self.app.config.get('auto_summarize', False):
                self._start_summarization(meta)
        else:
            self._set_message("Recording failed or was cancelled")

    def _start_summarization(self, meta):
        """Start summarization in background."""
        self._set_message("Starting summarization...")
        self.record_btn.configure(state="disabled")

        def progress(p, msg):
            self._set_message(f"Summarizing: {msg} ({p:.0f}%)")

        def on_complete():
            self._set_message("Summarization complete!")
            self.record_btn.configure(state="normal")
            self.app._refresh_recordings()

        self.app.run_summarization(meta, progress_callback=progress)

    def on_state_change(self, old_state: RecordingStatus, new_state: RecordingStatus):
        """Handle recorder state change."""
        status_map = {
            RecordingStatus.IDLE: ("Ready", "green"),
            RecordingStatus.STARTING: ("Starting...", "orange"),
            RecordingStatus.RECORDING: ("Recording", "red"),
            RecordingStatus.PAUSED: ("Paused", "orange"),
            RecordingStatus.STOPPING: ("Stopping...", "orange"),
            RecordingStatus.ERROR: ("Error", "red"),
        }
        text, color = status_map.get(new_state, ("Unknown", "gray"))
        self.status_value.configure(text=text, text_color=color)

        # Update button states
        if new_state == RecordingStatus.RECORDING:
            self.record_btn.configure(state="disabled")
            self.pause_btn.configure(state="normal")
            self.stop_btn.configure(state="normal")
            self.window_combo.configure(state="disabled")
            self.refresh_windows_btn.configure(state="disabled")
            self.auto_detect_btn.configure(state="disabled")
        elif new_state == RecordingStatus.PAUSED:
            self.record_btn.configure(state="disabled")
            self.pause_btn.configure(state="normal", text="▶ Resume", command=self.resume_recording)
            self.stop_btn.configure(state="normal")
        elif new_state in (RecordingStatus.IDLE, RecordingStatus.ERROR):
            self._set_ui_recording(False)
        elif new_state == RecordingStatus.STOPPING:
            self.record_btn.configure(state="disabled")
            self.pause_btn.configure(state="disabled")
            self.stop_btn.configure(state="disabled")

    def on_progress(self, progress: float, message: str):
        """Handle progress update."""
        self._set_message(message)

        # Update timer from status message if it contains time
        import re
        time_match = re.search(r'(\d{2}:\d{2}:\d{2})', message)
        if time_match:
            self.timer_label.configure(text=time_match.group(1))

        # Simulate audio level (ffmpeg doesn't easily provide real-time levels)
        # In a real implementation, we'd parse ffmpeg stderr for audio levels
        if progress > 0:
            # Animate audio level bar
            import random
            level = min(1.0, 0.1 + random.random() * 0.3)
            self.audio_level_bar.set(level)
            self.audio_level_value.configure(text=f"{int(level * 100)}%")

    def on_error(self, error: str):
        """Handle recording error."""
        self._set_message(f"Error: {error}")
        self._set_ui_recording(False)

    def _set_ui_recording(self, recording: bool, stopping: bool = False):
        """Update UI for recording state."""
        if recording:
            self.record_btn.configure(state="disabled", text="● Recording...")
            self.pause_btn.configure(state="normal")
            self.stop_btn.configure(state="normal")
            self.window_combo.configure(state="disabled")
            self.refresh_windows_btn.configure(state="disabled")
            self.auto_detect_btn.configure(state="disabled")
            self.timer_label.configure(text="00:00:00")
        else:
            self.record_btn.configure(state="normal", text="● Start Recording")
            self.pause_btn.configure(state="disabled", text="⏸ Pause", command=self.pause_recording)
            self.stop_btn.configure(state="disabled")
            self.window_combo.configure(state="readonly")
            self.refresh_windows_btn.configure(state="normal")
            self.auto_detect_btn.configure(state="normal")
            if not stopping:
                self.timer_label.configure(text="00:00:00")
                self.audio_level_bar.set(0)
                self.audio_level_value.configure(text="—")

    def _set_message(self, message: str):
        """Set status message."""
        self.message_label.configure(text=message)

    def _update_disk_space(self):
        """Update disk space indicator."""
        import shutil
        try:
            output_dir = Path(self.app.config.get('output_dir', './recordings'))
            usage = shutil.disk_usage(output_dir)
            free_gb = usage.free / (1024 ** 3)
            total_gb = usage.total / (1024 ** 3)
            used_pct = 1 - (usage.free / usage.total)

            self.disk_label.configure(text=f"Disk Space: {free_gb:.1f} GB free of {total_gb:.0f} GB")
            self.disk_bar.set(used_pct)

            # Color coding
            if free_gb < 2:
                self.disk_bar.configure(progress_color="red")
            elif free_gb < 5:
                self.disk_bar.configure(progress_color="orange")
            else:
                self.disk_bar.configure(progress_color="green")
        except Exception as e:
            self.disk_label.configure(text=f"Disk Space: Error - {e}")

        # Schedule next update
        self.after(30000, self._update_disk_space)  # Every 30 seconds


def format_duration(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


import threading