"""
Settings tab - Configuration UI.
"""
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
import customtkinter as ctk
from tkinter import filedialog

from ..utils.config import ConfigManager, DEFAULT_CONFIG


class SettingsTab:
    """Settings tab with all configuration options."""

    def __init__(self, parent, app):
        self.parent = parent
        self.app = app
        self.logger = logging.getLogger(__name__)

        self.config_vars: Dict[str, ctk.CTkBaseClass] = {}
        self.original_config = app.config.copy()

        self._create_widgets()
        self._layout_widgets()
        self._load_current_config()

    def _create_widgets(self):
        """Create all widgets."""
        self.main_frame = ctk.CTkScrollableFrame(self.parent)
        self.main_frame.grid_columnconfigure(0, weight=1)

        # Output Directory
        self.output_frame = self._create_section("📁 Output Directory")
        self.output_dir_entry = ctk.CTkEntry(self.output_frame, placeholder_text="Select output folder...")
        self.output_dir_btn = ctk.CTkButton(
            self.output_frame,
            text="Browse",
            width=80,
            command=self._browse_output_dir
        )

        # Recording Quality
        self.quality_frame = self._create_section("🎬 Recording Quality")

        self.quality_preset_var = ctk.StringVar()
        self.quality_preset_combo = ctk.CTkComboBox(
            self.quality_frame,
            values=["Low (5fps, CRF 32, 480p)", "Medium (10fps, CRF 28, 720p)", "High (15fps, CRF 23, 1080p)", "Custom"],
            variable=self.quality_preset_var,
            command=self._on_quality_preset_change
        )

        # Custom quality settings (hidden by default)
        self.custom_quality_frame = ctk.CTkFrame(self.quality_frame, fg_color="transparent")

        self.fps_var = ctk.StringVar()
        self.fps_entry = ctk.CTkEntry(self.custom_quality_frame, textvariable=self.fps_var, placeholder_text="FPS", width=80)
        self.fps_label = ctk.CTkLabel(self.custom_quality_frame, text="FPS:")

        self.crf_var = ctk.StringVar()
        self.crf_entry = ctk.CTkEntry(self.custom_quality_frame, textvariable=self.crf_var, placeholder_text="CRF", width=80)
        self.crf_label = ctk.CTkLabel(self.custom_quality_frame, text="CRF:")

        self.max_width_var = ctk.StringVar()
        self.max_width_entry = ctk.CTkEntry(self.custom_quality_frame, textvariable=self.max_width_var, placeholder_text="Max Width", width=100)
        self.max_width_label = ctk.CTkLabel(self.custom_quality_frame, text="Max Width:")

        self.segment_var = ctk.StringVar()
        self.segment_entry = ctk.CTkEntry(self.quality_frame, textvariable=self.segment_var, placeholder_text="Segment minutes", width=100)
        self.segment_label = ctk.CTkLabel(self.quality_frame, text="Segment Duration (min):")

        self.show_mouse_var = ctk.BooleanVar()
        self.show_mouse_check = ctk.CTkCheckBox(
            self.quality_frame,
            text="Show mouse cursor in recording",
            variable=self.show_mouse_var
        )

        # Audio Settings
        self.audio_frame = self._create_section("🔊 Audio Settings")

        self.audio_device_var = ctk.StringVar()
        self.audio_device_combo = ctk.CTkComboBox(
            self.audio_frame,
            values=["Default (System Audio)", "Microphone", "Stereo Mix"],
            variable=self.audio_device_var
        )
        self.audio_device_label = ctk.CTkLabel(self.audio_frame, text="Audio Input Device:")

        self.audio_bitrate_var = ctk.StringVar()
        self.audio_bitrate_entry = ctk.CTkEntry(self.audio_frame, textvariable=self.audio_bitrate_var, placeholder_text="128k", width=100)
        self.audio_bitrate_label = ctk.CTkLabel(self.audio_frame, text="Audio Bitrate:")

        # Transcription Settings
        self.transcription_frame = self._create_section("📝 Transcription (Whisper)")

        self.transcription_model_var = ctk.StringVar()
        self.transcription_model_combo = ctk.CTkComboBox(
            self.transcription_frame,
            values=["tiny (fastest)", "base (recommended)", "small", "medium", "large-v3 (most accurate)"],
            variable=self.transcription_model_var
        )
        self.transcription_model_label = ctk.CTkLabel(self.transcription_frame, text="Model:")

        self.transcription_device_var = ctk.StringVar()
        self.transcription_device_combo = ctk.CTkComboBox(
            self.transcription_frame,
            values=["auto", "cpu", "cuda"],
            variable=self.transcription_device_var
        )
        self.transcription_device_label = ctk.CTkLabel(self.transcription_frame, text="Device:")

        self.transcription_compute_var = ctk.StringVar()
        self.transcription_compute_combo = ctk.CTkComboBox(
            self.transcription_frame,
            values=["int8 (fast, low memory)", "float16 (balanced)", "float32 (accurate)"],
            variable=self.transcription_compute_var
        )
        self.transcription_compute_label = ctk.CTkLabel(self.transcription_frame, text="Compute Type:")

        # Summarization Settings
        self.summarization_frame = self._create_section("🤖 AI Summarization (Ollama)")

        self.ollama_host_var = ctk.StringVar()
        self.ollama_host_entry = ctk.CTkEntry(self.summarization_frame, textvariable=self.ollama_host_var, placeholder_text="http://localhost:11434")
        self.ollama_host_label = ctk.CTkLabel(self.summarization_frame, text="Ollama Host:")

        self.llm_model_var = ctk.StringVar()
        self.llm_model_combo = ctk.CTkComboBox(
            self.summarization_frame,
            values=["llama3.2", "llama3.1", "phi3", "mistral", "gemma2", "qwen2.5"],
            variable=self.llm_model_var
        )
        self.llm_model_label = ctk.CTkLabel(self.summarization_frame, text="LLM Model:")

        self.llm_temp_var = ctk.StringVar()
        self.llm_temp_entry = ctk.CTkEntry(self.summarization_frame, textvariable=self.llm_temp_var, placeholder_text="0.3", width=80)
        self.llm_temp_label = ctk.CTkLabel(self.summarization_frame, text="Temperature:")

        self.llm_tokens_var = ctk.StringVar()
        self.llm_tokens_entry = ctk.CTkEntry(self.summarization_frame, textvariable=self.llm_tokens_var, placeholder_text="8192", width=100)
        self.llm_tokens_label = ctk.CTkLabel(self.summarization_frame, text="Max Tokens:")

        self.frame_interval_var = ctk.StringVar()
        self.frame_interval_entry = ctk.CTkEntry(self.summarization_frame, textvariable=self.frame_interval_var, placeholder_text="30", width=80)
        self.frame_interval_label = ctk.CTkLabel(self.summarization_frame, text="Frame Interval (sec):")

        self.auto_summarize_var = ctk.BooleanVar()
        self.auto_summarize_check = ctk.CTkCheckBox(
            self.summarization_frame,
            text="Auto-summarize after recording",
            variable=self.auto_summarize_var
        )

        # UI Settings
        self.ui_frame = self._create_section("🎨 Interface")

        self.theme_var = ctk.StringVar()
        self.theme_combo = ctk.CTkComboBox(
            self.ui_frame,
            values=["system", "light", "dark"],
            variable=self.theme_var,
            command=self._on_theme_change
        )
        self.theme_label = ctk.CTkLabel(self.ui_frame, text="Theme:")

        self.minimize_tray_var = ctk.BooleanVar()
        self.minimize_tray_check = ctk.CTkCheckBox(
            self.ui_frame,
            text="Minimize to system tray on close",
            variable=self.minimize_tray_var
        )

        self.hotkey_record_var = ctk.StringVar()
        self.hotkey_record_entry = ctk.CTkEntry(self.ui_frame, textvariable=self.hotkey_record_var, placeholder_text="ctrl+r", width=100)
        self.hotkey_record_label = ctk.CTkLabel(self.ui_frame, text="Record Hotkey:")

        self.hotkey_stop_var = ctk.StringVar()
        self.hotkey_stop_entry = ctk.CTkEntry(self.ui_frame, textvariable=self.hotkey_stop_var, placeholder_text="ctrl+s", width=100)
        self.hotkey_stop_label = ctk.CTkLabel(self.ui_frame, text="Stop Hotkey:")

        self.log_level_var = ctk.StringVar()
        self.log_level_combo = ctk.CTkComboBox(
            self.ui_frame,
            values=["DEBUG", "INFO", "WARNING", "ERROR"],
            variable=self.log_level_var
        )
        self.log_level_label = ctk.CTkLabel(self.ui_frame, text="Log Level:")

        # Action buttons
        self.button_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.button_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.save_btn = ctk.CTkButton(
            self.button_frame,
            text="💾 Save Settings",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=40,
            command=self._save_settings
        )

        self.reset_btn = ctk.CTkButton(
            self.button_frame,
            text="↩ Reset to Defaults",
            height=40,
            fg_color="gray",
            command=self._reset_defaults
        )

        self.test_audio_btn = ctk.CTkButton(
            self.button_frame,
            text="🔊 Test Audio Capture",
            height=40,
            command=self._test_audio
        )

    def _create_section(self, title: str) -> ctk.CTkFrame:
        """Create a settings section frame."""
        frame = ctk.CTkFrame(self.main_frame)
        frame.grid_columnconfigure(1, weight=1)

        label = ctk.CTkLabel(
            frame,
            text=title,
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w"
        )
        label.grid(row=0, column=0, columnspan=3, padx=15, pady=(15, 5), sticky="w")

        # Store row counter on frame
        frame._row = 1
        return frame

    def _add_row(self, frame: ctk.CTkFrame, label_text: str, widget: ctk.CTkBaseClass,
                 label_widget: Optional[ctk.CTkLabel] = None, colspan: int = 1) -> int:
        """Add a row to a section frame."""
        row = frame._row

        if label_widget:
            label_widget.grid(row=row, column=0, padx=15, pady=5, sticky="w")
        else:
            lbl = ctk.CTkLabel(frame, text=label_text, anchor="w")
            lbl.grid(row=row, column=0, padx=15, pady=5, sticky="w")

        widget.grid(row=row, column=1, padx=15, pady=5, sticky="ew", columnspan=colspan)

        frame._row += 1
        return row

    def _layout_widgets(self):
        """Layout all widgets."""
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.parent.grid_columnconfigure(0, weight=1)
        self.parent.grid_rowconfigure(0, weight=1)

        row = 0
        # Output Directory
        self.output_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self._add_row(self.output_frame, "Folder:", self.output_dir_entry)
        self.output_dir_btn.grid(row=self.output_frame._row - 1, column=2, padx=15, pady=5)
        row += 1

        # Recording Quality
        self.quality_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self._add_row(self.quality_frame, "Preset:", self.quality_preset_combo)

        # Custom quality row
        self.custom_quality_frame.grid(row=self.quality_frame._row, column=0, columnspan=3, padx=15, pady=5, sticky="ew")
        self.custom_quality_frame.grid_columnconfigure((1, 3, 5), weight=1)
        self.fps_label.grid(row=0, column=0, padx=5, pady=5)
        self.fps_entry.grid(row=0, column=1, padx=5, pady=5)
        self.crf_label.grid(row=0, column=2, padx=5, pady=5)
        self.crf_entry.grid(row=0, column=3, padx=5, pady=5)
        self.max_width_label.grid(row=0, column=4, padx=5, pady=5)
        self.max_width_entry.grid(row=0, column=5, padx=5, pady=5)
        self.quality_frame._row += 1

        self._add_row(self.quality_frame, "Segment Duration (min):", self.segment_entry)
        self._add_row(self.quality_frame, "", self.show_mouse_check, colspan=2)
        row += 1

        # Audio Settings
        self.audio_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self._add_row(self.audio_frame, "Audio Input Device:", self.audio_device_combo)
        self._add_row(self.audio_frame, "Audio Bitrate:", self.audio_bitrate_entry)
        row += 1

        # Transcription
        self.transcription_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self._add_row(self.transcription_frame, "Model:", self.transcription_model_combo)
        self._add_row(self.transcription_frame, "Device:", self.transcription_device_combo)
        self._add_row(self.transcription_frame, "Compute Type:", self.transcription_compute_combo)
        row += 1

        # Summarization
        self.summarization_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self._add_row(self.summarization_frame, "Ollama Host:", self.ollama_host_entry)
        self._add_row(self.summarization_frame, "LLM Model:", self.llm_model_combo)
        self._add_row(self.summarization_frame, "Temperature:", self.llm_temp_entry)
        self._add_row(self.summarization_frame, "Max Tokens:", self.llm_tokens_entry)
        self._add_row(self.summarization_frame, "Frame Interval (sec):", self.frame_interval_entry)
        self._add_row(self.summarization_frame, "", self.auto_summarize_check, colspan=2)
        row += 1

        # UI Settings
        self.ui_frame.grid(row=row, column=0, sticky="ew", pady=(0, 10))
        self._add_row(self.ui_frame, "Theme:", self.theme_combo)
        self._add_row(self.ui_frame, "", self.minimize_tray_check, colspan=2)
        self._add_row(self.ui_frame, "Record Hotkey:", self.hotkey_record_entry)
        self._add_row(self.ui_frame, "Stop Hotkey:", self.hotkey_stop_entry)
        self._add_row(self.ui_frame, "Log Level:", self.log_level_combo)
        row += 1

        # Buttons
        self.button_frame.grid(row=row, column=0, sticky="ew", pady=20)
        self.save_btn.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.reset_btn.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.test_audio_btn.grid(row=0, column=2, padx=10, pady=10, sticky="ew")

    def _load_current_config(self):
        """Load current config into UI."""
        c = self.app.config

        # Output directory
        self.output_dir_entry.insert(0, c.get('output_dir', './recordings'))

        # Quality preset
        preset = c.get('quality_preset', 'medium')
        preset_map = {
            'low': "Low (5fps, CRF 32, 480p)",
            'medium': "Medium (10fps, CRF 28, 720p)",
            'high': "High (15fps, CRF 23, 1080p)",
            'custom': "Custom"
        }
        self.quality_preset_var.set(preset_map.get(preset, "Medium (10fps, CRF 28, 720p)"))

        # Custom quality
        self.fps_var.set(str(c.get('video_fps', 10)))
        self.crf_var.set(str(c.get('video_crf', 28)))
        self.max_width_var.set(str(c.get('video_max_width', 1280)))
        self.segment_var.set(str(c.get('segment_minutes', 30)))
        self.show_mouse_var.set(c.get('show_mouse', True))

        # Audio
        self.audio_device_var.set(c.get('audio_device', 'default'))
        self.audio_bitrate_var.set(c.get('audio_bitrate', '128k'))

        # Transcription
        model = c.get('transcription_model', 'base')
        model_map = {
            'tiny': "tiny (fastest)",
            'base': "base (recommended)",
            'small': "small",
            'medium': "medium",
            'large-v3': "large-v3 (most accurate)"
        }
        self.transcription_model_var.set(model_map.get(model, "base (recommended)"))
        self.transcription_device_var.set(c.get('transcription_device', 'auto'))
        self.transcription_compute_var.set(c.get('transcription_compute_type', 'int8'))

        # Summarization
        self.ollama_host_var.set(c.get('ollama_host', 'http://localhost:11434'))
        self.llm_model_var.set(c.get('llm_model', 'llama3.2'))
        self.llm_temp_var.set(str(c.get('llm_temperature', 0.3)))
        self.llm_tokens_var.set(str(c.get('llm_max_tokens', 8192)))
        self.frame_interval_var.set(str(c.get('frame_interval', 30)))
        self.auto_summarize_var.set(c.get('auto_summarize', False))

        # UI
        self.theme_var.set(c.get('theme', 'system'))
        self.minimize_tray_var.set(c.get('minimize_to_tray', True))
        self.hotkey_record_var.set(c.get('hotkey_record', 'ctrl+r'))
        self.hotkey_stop_var.set(c.get('hotkey_stop', 'ctrl+s'))
        self.log_level_var.set(c.get('log_level', 'INFO'))

        # Update custom quality visibility
        self._on_quality_preset_change(self.quality_preset_var.get())

    def _on_quality_preset_change(self, value: str):
        """Handle quality preset change."""
        is_custom = value == "Custom"
        if is_custom:
            self.custom_quality_frame.grid()
        else:
            self.custom_quality_frame.grid_remove()

            # Set values from preset
            preset_map = {
                "Low (5fps, CRF 32, 480p)": (5, 32, 854),
                "Medium (10fps, CRF 28, 720p)": (10, 28, 1280),
                "High (15fps, CRF 23, 1080p)": (15, 23, 1920)
            }
            if value in preset_map:
                fps, crf, width = preset_map[value]
                self.fps_var.set(str(fps))
                self.crf_var.set(str(crf))
                self.max_width_var.set(str(width))

    def _on_theme_change(self, value: str):
        """Handle theme change."""
        import customtkinter as ctk
        ctk.set_appearance_mode(value)

    def _browse_output_dir(self):
        """Browse for output directory."""
        dir_path = filedialog.askdirectory(
            initialdir=self.output_dir_entry.get() or "./recordings",
            title="Select Output Directory"
        )
        if dir_path:
            self.output_dir_entry.delete(0, "end")
            self.output_dir_entry.insert(0, dir_path)

    def _save_settings(self):
        """Save settings to config."""
        # Parse quality preset
        preset_map = {
            "Low (5fps, CRF 32, 480p)": 'low',
            "Medium (10fps, CRF 28, 720p)": 'medium',
            "High (15fps, CRF 23, 1080p)": 'high',
            "Custom": 'custom'
        }
        quality_preset = preset_map.get(self.quality_preset_var.get(), 'medium')

        # Parse transcription model
        model_map = {
            "tiny (fastest)": 'tiny',
            "base (recommended)": 'base',
            "small": 'small',
            "medium": 'medium',
            "large-v3 (most accurate)": 'large-v3'
        }
        transcription_model = model_map.get(self.transcription_model_var.get(), 'base')

        # Build config dict
        new_config = {
            'output_dir': self.output_dir_entry.get(),
            'quality_preset': quality_preset,
            'video_fps': int(self.fps_var.get() or 10),
            'video_crf': int(self.crf_var.get() or 28),
            'video_max_width': int(self.max_width_var.get() or 1280),
            'segment_minutes': int(self.segment_var.get() or 30),
            'show_mouse': self.show_mouse_var.get(),
            'audio_device': self.audio_device_var.get(),
            'audio_bitrate': self.audio_bitrate_var.get() or '128k',
            'transcription_model': transcription_model,
            'transcription_device': self.transcription_device_var.get() or 'auto',
            'transcription_compute_type': self.transcription_compute_var.get().split()[0] or 'int8',
            'ollama_host': self.ollama_host_var.get() or 'http://localhost:11434',
            'llm_model': self.llm_model_var.get() or 'llama3.2',
            'llm_temperature': float(self.llm_temp_var.get() or 0.3),
            'llm_max_tokens': int(self.llm_tokens_var.get() or 8192),
            'frame_interval': int(self.frame_interval_var.get() or 30),
            'auto_summarize': self.auto_summarize_var.get(),
            'theme': self.theme_var.get(),
            'minimize_to_tray': self.minimize_tray_var.get(),
            'hotkey_record': self.hotkey_record_var.get() or 'ctrl+r',
            'hotkey_stop': self.hotkey_stop_var.get() or 'ctrl+s',
            'log_level': self.log_level_var.get() or 'INFO',
        }

        # Save via config manager
        self.app.config_manager.save(new_config)
        self.app.config = new_config
        self.original_config = new_config.copy()

        # Update recorder config
        self.app.update_recorder_config()

        # Rebind hotkeys
        self.app._bind_hotkeys()

        self.app._show_info("Settings Saved", "Settings have been saved successfully.")

    def _reset_defaults(self):
        """Reset to default settings."""
        dialog = ctk.CTkMessageBox(
            title="Reset Settings",
            message="Reset all settings to defaults?",
            icon="warning",
            option_1="Reset",
            option_2="Cancel"
        )
        if dialog.get() != "Reset":
            return

        self.app.config_manager.save(DEFAULT_CONFIG.copy())
        self.app.config = DEFAULT_CONFIG.copy()
        self._load_current_config()
        self.app.update_recorder_config()
        self.app._bind_hotkeys()
        self.app._show_info("Reset Complete", "Settings reset to defaults.")

    def _test_audio(self):
        """Test audio capture."""
        self.app._show_info("Test Audio", "Audio test would start a 5-second recording to verify audio capture.\nThis feature requires implementation.")


from typing import Optional