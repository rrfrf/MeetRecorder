"""
Recordings tab - List and manage recordings.
"""
import os
import subprocess
import logging
import threading
from pathlib import Path
from typing import Optional, List
import customtkinter as ctk

from ..recorder import MeetRecorder, RecordingMetadata


class RecordingsTab:
    """Recordings management tab."""

    def __init__(self, parent, app):
        self.parent = parent
        self.app = app
        self.logger = logging.getLogger(__name__)

        self.recordings: List[RecordingMetadata] = []
        self.selected_recording: Optional[RecordingMetadata] = None
        self.summarization_progress = {}

        self._create_widgets()
        self._layout_widgets()

    def _create_widgets(self):
        """Create all widgets."""
        self.main_frame = ctk.CTkFrame(self.parent)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(1, weight=1)

        # Toolbar
        self.toolbar = ctk.CTkFrame(self.main_frame)
        self.toolbar.grid_columnconfigure(1, weight=1)

        self.refresh_btn = ctk.CTkButton(
            self.toolbar,
            text="🔄 Refresh",
            width=100,
            command=self.refresh
        )

        self.search_entry = ctk.CTkEntry(
            self.toolbar,
            placeholder_text="Search recordings...",
            width=200
        )
        self.search_entry.bind("<KeyRelease>", self._on_search)

        self.filter_combo = ctk.CTkComboBox(
            self.toolbar,
            values=["All", "Completed", "Summarized", "In Progress"],
            width=150,
            state="readonly",
            command=self._on_filter_change
        )
        self.filter_combo.set("All")

        # Recordings list
        self.list_frame = ctk.CTkFrame(self.main_frame)
        self.list_frame.grid_columnconfigure(0, weight=1)
        self.list_frame.grid_rowconfigure(0, weight=1)

        # Scrollable frame for recordings
        self.scrollable = ctk.CTkScrollableFrame(self.list_frame)
        self.scrollable.grid_columnconfigure(0, weight=1)

        # Empty state
        self.empty_label = ctk.CTkLabel(
            self.scrollable,
            text="No recordings found.\nStart a recording from the Record tab.",
            font=ctk.CTkFont(size=14),
            text_color="gray"
        )

        # Detail panel (right side)
        self.detail_frame = ctk.CTkFrame(self.main_frame, width=350)
        self.detail_frame.grid_propagate(False)
        self.detail_frame.grid_columnconfigure(0, weight=1)

        self.detail_title = ctk.CTkLabel(
            self.detail_frame,
            text="Recording Details",
            font=ctk.CTkFont(size=16, weight="bold")
        )

        self.detail_info = ctk.CTkTextbox(
            self.detail_frame,
            height=200,
            state="disabled"
        )

        self.detail_buttons = ctk.CTkFrame(self.detail_frame)
        self.detail_buttons.grid_columnconfigure((0, 1, 2), weight=1)

        self.play_btn = ctk.CTkButton(
            self.detail_buttons,
            text="▶ Play",
            command=self._play_recording,
            state="disabled"
        )

        self.summarize_btn = ctk.CTkButton(
            self.detail_buttons,
            text="📝 Summarize",
            command=self._summarize_recording,
            state="disabled"
        )

        self.open_folder_btn = ctk.CTkButton(
            self.detail_buttons,
            text="📁 Open Folder",
            command=self._open_recording_folder,
            state="disabled"
        )

        self.delete_btn = ctk.CTkButton(
            self.detail_buttons,
            text="🗑 Delete",
            fg_color="#e74c3c",
            hover_color="#c0392b",
            command=self._delete_recording,
            state="disabled"
        )

        # Summarization progress
        self.summary_progress_frame = ctk.CTkFrame(self.detail_frame)
        self.summary_progress_frame.grid_columnconfigure(0, weight=1)

        self.summary_progress_label = ctk.CTkLabel(
            self.summary_progress_frame,
            text="",
            font=ctk.CTkFont(size=11)
        )

        self.summary_progress_bar = ctk.CTkProgressBar(self.summary_progress_frame)
        self.summary_progress_bar.set(0)

        # Summary view (when available)
        self.summary_frame = ctk.CTkFrame(self.detail_frame)
        self.summary_frame.grid_columnconfigure(0, weight=1)

        self.summary_title = ctk.CTkLabel(
            self.summary_frame,
            text="Summary",
            font=ctk.CTkFont(size=14, weight="bold")
        )

        self.summary_text = ctk.CTkTextbox(
            self.summary_frame,
            height=200,
            state="disabled"
        )

        self.view_report_btn = ctk.CTkButton(
            self.summary_frame,
            text="📄 View Full Report",
            command=self._view_full_report,
            state="disabled"
        )

    def _layout_widgets(self):
        """Layout all widgets."""
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(0, weight=1)

        # Toolbar
        self.toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.refresh_btn.grid(row=0, column=0, padx=10, pady=10)
        self.search_entry.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.filter_combo.grid(row=0, column=2, padx=10, pady=10)

        # Main content area - list on left, details on right
        self.main_frame.grid_columnconfigure(0, weight=3)
        self.main_frame.grid_columnconfigure(1, weight=1)

        self.list_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 5))
        self.scrollable.grid(row=0, column=0, sticky="nsew")

        self.detail_frame.grid(row=1, column=1, sticky="nsew", padx=(5, 0))
        self.detail_frame.grid_rowconfigure(1, weight=1)

        # Detail panel layout
        self.detail_title.grid(row=0, column=0, padx=15, pady=10, sticky="w")
        self.detail_info.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="nsew")

        self.detail_buttons.grid(row=2, column=0, padx=15, pady=5, sticky="ew")
        self.play_btn.grid(row=0, column=0, padx=2, pady=5, sticky="ew")
        self.summarize_btn.grid(row=0, column=1, padx=2, pady=5, sticky="ew")
        self.open_folder_btn.grid(row=0, column=2, padx=2, pady=5, sticky="ew")
        self.delete_btn.grid(row=1, column=0, columnspan=3, padx=2, pady=5, sticky="ew")

        self.summary_progress_frame.grid(row=3, column=0, padx=15, pady=10, sticky="ew")
        self.summary_progress_label.grid(row=0, column=0, padx=10, pady=(5, 0), sticky="w")
        self.summary_progress_bar.grid(row=1, column=0, padx=10, pady=(0, 5), sticky="ew")

        self.summary_frame.grid(row=4, column=0, padx=15, pady=10, sticky="nsew")
        self.detail_frame.grid_rowconfigure(4, weight=1)
        self.summary_title.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="w")
        self.summary_text.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        self.summary_frame.grid_rowconfigure(1, weight=1)
        self.view_report_btn.grid(row=2, column=0, padx=10, pady=10, sticky="ew")

    def refresh(self):
        """Refresh recordings list."""
        def load():
            recordings = MeetRecorder.list_recordings(
                Path(self.app.config.get('output_dir', './recordings'))
            )
            self.after(0, lambda: self._update_recordings_list(recordings))

        threading.Thread(target=load, daemon=True).start()

    def _update_recordings_list(self, recordings: List[RecordingMetadata]):
        """Update the recordings list UI."""
        self.recordings = recordings

        # Clear existing widgets
        for widget in self.scrollable.winfo_children():
            widget.destroy()

        if not recordings:
            self.empty_label.grid(row=0, column=0, padx=20, pady=40)
            return

        self.empty_label.grid_remove()

        # Create recording items
        for i, rec in enumerate(recordings):
            self._create_recording_item(rec, i)

    def _create_recording_item(self, recording: RecordingMetadata, index: int):
        """Create a recording list item."""
        item_frame = ctk.CTkFrame(self.scrollable)
        item_frame.grid_columnconfigure(1, weight=1)
        item_frame.grid(row=index, column=0, sticky="ew", padx=5, pady=3)

        # Status indicator
        status_colors = {
            "completed": "green",
            "in_progress": "orange",
            "failed": "red",
            "paused": "gray"
        }
        status_color = status_colors.get(recording.status, "gray")

        status_dot = ctk.CTkLabel(
            item_frame,
            text="●",
            font=ctk.CTkFont(size=16),
            text_color=status_color,
            width=30
        )
        status_dot.grid(row=0, column=0, rowspan=2, padx=10, pady=5)

        # Recording info
        date_str = datetime.fromtimestamp(recording.start_time).strftime('%Y-%m-%d %H:%M')
        duration_str = format_duration(recording.total_duration)
        size_str = format_size(recording.total_size_bytes)
        segments_str = f"{len(recording.segments)} segments" if recording.segments else "1 file"

        # Check if summarized
        has_summary = self._has_summary(recording)
        summary_icon = " 📝" if has_summary else ""

        name_label = ctk.CTkLabel(
            item_frame,
            text=f"{recording.session_id}{summary_icon}",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w"
        )
        name_label.grid(row=0, column=1, padx=10, pady=(5, 0), sticky="w")

        info_label = ctk.CTkLabel(
            item_frame,
            text=f"{date_str}  •  {duration_str}  •  {size_str}  •  {segments_str}",
            font=ctk.CTkFont(size=10),
            text_color="gray",
            anchor="w"
        )
        info_label.grid(row=1, column=1, padx=10, pady=(0, 5), sticky="w")

        # Action buttons
        btn_frame = ctk.CTkFrame(item_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=2, rowspan=2, padx=10, pady=5, sticky="e")

        play_btn = ctk.CTkButton(
            btn_frame,
            text="▶",
            width=35,
            height=28,
            command=lambda r=recording: self._on_item_click(r)
        )
        play_btn.grid(row=0, column=0, padx=2)

        summarize_btn = ctk.CTkButton(
            btn_frame,
            text="📝",
            width=35,
            height=28,
            command=lambda r=recording: self._summarize_recording(r),
            state="normal" if not has_summary else "disabled"
        )
        summarize_btn.grid(row=0, column=1, padx=2)

        # Click handler for selection
        def on_click(event, r=recording):
            self._on_item_click(r)

        item_frame.bind("<Button-1>", on_click)
        name_label.bind("<Button-1>", on_click)
        info_label.bind("<Button-1>", on_click)
        status_dot.bind("<Button-1>", on_click)

    def _on_item_click(self, recording: RecordingMetadata):
        """Handle recording item click."""
        self.selected_recording = recording
        self._show_recording_details(recording)

    def _show_recording_details(self, recording: RecordingMetadata):
        """Show recording details in detail panel."""
        # Enable buttons
        self.play_btn.configure(state="normal")
        self.summarize_btn.configure(state="normal")
        self.open_folder_btn.configure(state="normal")
        self.delete_btn.configure(state="normal")

        # Update info text
        self.detail_info.configure(state="normal")
        self.detail_info.delete("1.0", "end")

        date_str = datetime.fromtimestamp(recording.start_time).strftime('%Y-%m-%d %H:%M:%S')
        end_str = datetime.fromtimestamp(recording.end_time).strftime('%Y-%m-%d %H:%M:%S') if recording.end_time else "In progress"

        info_text = f"""Session ID: {recording.session_id}
Date: {date_str}
End: {end_str}
Duration: {format_duration(recording.total_duration)}
Size: {format_size(recording.total_size_bytes)}
Segments: {len(recording.segments)}
Status: {recording.status}
Window: {recording.window_title[:80]}...
"""
        if recording.config:
            info_text += f"\nQuality: {recording.config.video_fps}fps, CRF {recording.config.video_crf}"
            info_text += f"\nSegment: {recording.config.segment_minutes} min"

        self.detail_info.insert("1.0", info_text)
        self.detail_info.configure(state="disabled")

        # Check for summary
        has_summary = self._has_summary(recording)
        if has_summary:
            self._load_summary(recording)
        else:
            self._clear_summary()

    def _has_summary(self, recording: RecordingMetadata) -> bool:
        """Check if recording has a summary."""
        output_dir = Path(self.app.config.get('output_dir', './recordings'))
        summary_dir = output_dir / f"{recording.session_id}_summary"
        # Check for any HTML report or summary JSON
        html_files = list(summary_dir.glob("*.html"))
        json_files = list(summary_dir.glob("*_summary.json"))
        return len(html_files) > 0 or len(json_files) > 0

    def _load_summary(self, recording: RecordingMetadata):
        """Load and display summary."""
        output_dir = Path(self.app.config.get('output_dir', './recordings'))
        summary_dir = output_dir / f"{recording.session_id}_summary"

        # Find summary JSON file (new pipeline format)
        json_files = list(summary_dir.glob("*_summary.json"))
        summary_file = json_files[0] if json_files else summary_dir / f"{recording.session_id}_summary.json"

        if summary_file.exists():
            try:
                import json
                with open(summary_file, 'r') as f:
                    summary_data = json.load(f)

                self.summary_text.configure(state="normal")
                self.summary_text.delete("1.0", "end")

                # Show executive summary
                exec_summary = summary_data.get('executive_summary', 'No summary available')
                self.summary_text.insert("1.0", exec_summary)
                self.summary_text.configure(state="disabled")

                self.summary_title.configure(text=f"Summary ({len(summary_data.get('topics', []))} topics)")
                self.view_report_btn.configure(state="normal")
            except Exception as e:
                self.logger.error(f"Failed to load summary: {e}")
                self._clear_summary()
        else:
            self._clear_summary()

    def _clear_summary(self):
        """Clear summary display."""
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", "No summary available. Click 'Summarize' to generate one.")
        self.summary_text.configure(state="disabled")
        self.summary_title.configure(text="Summary")
        self.view_report_btn.configure(state="disabled")

    def _play_recording(self, recording: Optional[RecordingMetadata] = None):
        """Play recording in default player."""
        rec = recording or self.selected_recording
        if not rec:
            return

        output_dir = Path(self.app.config.get('output_dir', './recordings'))

        # Try first segment or single file
        if rec.segments:
            video_file = output_dir / rec.segments[0].filename
        else:
            video_file = output_dir / f"{rec.session_id}.mp4"

        if video_file.exists():
            try:
                os.startfile(str(video_file))
            except Exception as e:
                self.app._show_error("Playback Error", f"Could not open video: {e}")
        else:
            self.app._show_error("File Not Found", f"Video file not found: {video_file}")

    def _summarize_recording(self, recording: Optional[RecordingMetadata] = None):
        """Start summarization for recording."""
        rec = recording or self.selected_recording
        if not rec:
            return

        if self._has_summary(rec):
            if not self.app._show_info("Already Summarized", "This recording already has a summary. Delete the summary folder to regenerate."):
                return

        self.summarize_btn.configure(state="disabled", text="📝 Summarizing...")
        self.summary_progress_label.configure(text="Starting...")
        self.summary_progress_bar.set(0)

        def progress(p, msg):
            self.after(0, lambda: self._update_summarization_progress(p, msg))

        self.app.run_summarization(rec, progress_callback=progress)

    def _update_summarization_progress(self, progress: float, message: str):
        """Update summarization progress UI."""
        self.summary_progress_label.configure(text=message)
        self.summary_progress_bar.set(progress / 100)

        if progress >= 100:
            self.summarize_btn.configure(state="normal", text="📝 Summarize")
            self.summary_progress_label.configure(text="Complete!")

    def on_summarization_complete(self, session_id: str, summary: 'MeetingSummary', report_paths: dict):
        """Handle summarization completion."""
        # Refresh the list to show summary icon
        self.refresh()

        # If this is the currently selected recording, update details
        if self.selected_recording and self.selected_recording.session_id == session_id:
            self._load_summary(self.selected_recording)

    def _open_recording_folder(self, recording: Optional[RecordingMetadata] = None):
        """Open recording folder in explorer."""
        rec = recording or self.selected_recording
        if not rec:
            return

        output_dir = Path(self.app.config.get('output_dir', './recordings'))
        try:
            os.startfile(str(output_dir))
        except Exception as e:
            self.app._show_error("Error", f"Could not open folder: {e}")

    def _delete_recording(self, recording: Optional[RecordingMetadata] = None):
        """Delete recording and associated files."""
        rec = recording or self.selected_recording
        if not rec:
            return

        # Confirm
        dialog = ctk.CTkMessageBox(
            title="Delete Recording",
            message=f"Delete '{rec.session_id}' and all associated files?\nThis cannot be undone.",
            icon="warning",
            option_1="Delete",
            option_2="Cancel"
        )
        if dialog.get() != "Delete":
            return

        output_dir = Path(self.app.config.get('output_dir', './recordings'))

        try:
            # Delete video segments
            for segment in rec.segments:
                video_file = output_dir / segment.filename
                if video_file.exists():
                    video_file.unlink()

            # Delete single file if no segments
            if not rec.segments:
                single_file = output_dir / f"{rec.session_id}.mp4"
                if single_file.exists():
                    single_file.unlink()

            # Delete metadata
            meta_file = output_dir / f"{rec.session_id}_metadata.json"
            if meta_file.exists():
                meta_file.unlink()

            # Delete summary folder
            import shutil
            summary_dir = output_dir / f"{rec.session_id}_summary"
            if summary_dir.exists():
                shutil.rmtree(summary_dir)

            frames_dir = output_dir / f"{rec.session_id}_frames"
            if frames_dir.exists():
                shutil.rmtree(frames_dir)

            self.app._show_info("Deleted", f"Recording '{rec.session_id}' deleted successfully.")
            self.refresh()
            self._clear_details()

        except Exception as e:
            self.app._show_error("Delete Error", f"Failed to delete: {e}")

    def _clear_details(self):
        """Clear detail panel."""
        self.selected_recording = None
        self.play_btn.configure(state="disabled")
        self.summarize_btn.configure(state="normal", text="📝 Summarize")
        self.open_folder_btn.configure(state="disabled")
        self.delete_btn.configure(state="disabled")
        self.detail_info.configure(state="normal")
        self.detail_info.delete("1.0", "end")
        self.detail_info.configure(state="disabled")
        self._clear_summary()
        self.summary_progress_label.configure(text="")
        self.summary_progress_bar.set(0)

    def _view_full_report(self):
        """Open full HTML report in browser."""
        if not self.selected_recording:
            return

        output_dir = Path(self.app.config.get('output_dir', './recordings'))
        summary_dir = output_dir / f"{self.selected_recording.session_id}_summary"

        # Find any HTML report
        html_files = list(summary_dir.glob("*.html"))
        if html_files:
            report_file = html_files[0]  # Use the first one found
            try:
                os.startfile(str(report_file))
            except Exception as e:
                self.app._show_error("Error", f"Could not open report: {e}")
        else:
            self.app._show_error("Not Found", "Report file not found.")

    def _on_search(self, event=None):
        """Filter recordings by search text."""
        search_text = self.search_entry.get().lower()
        # Simple filter - in a full implementation, we'd filter the list
        pass

    def _on_filter_change(self, value: str):
        """Filter recordings by status."""
        # Simple filter
        pass


def format_duration(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def format_size(bytes_val: int) -> str:
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_val < 1024:
            return f"{bytes_val:.1f} {unit}"
        bytes_val /= 1024
    return f"{bytes_val:.1f} TB"


from datetime import datetime