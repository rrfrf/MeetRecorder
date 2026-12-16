"""
Configuration management with profile support.
"""
import yaml
from pathlib import Path
from typing import Dict, Any, Optional, List


# Flat defaults for backward compatibility with existing code
DEFAULT_CONFIG = {
    # Recording
    'output_dir': './recordings',
    'quality_preset': 'medium',  # low, medium, high, custom
    'video_fps': 10,
    'video_crf': 28,
    'video_preset': 'ultrafast',
    'video_max_width': 1280,
    'segment_minutes': 30,
    'show_mouse': True,
    'audio_device': 'default',
    'audio_codec': 'aac',
    'audio_bitrate': '128k',
    'audio_sample_rate': 44100,
    'disk_warning_gb': 5.0,
    'disk_critical_gb': 2.0,

    # Transcription
    'transcription_model': 'base',  # tiny, base, small, medium, large-v3
    'transcription_device': 'auto',  # auto, cpu, cuda
    'transcription_compute_type': 'int8',  # int8, float16, float32
    'transcription_language': 'auto',

    # Summarization
    'ollama_host': 'http://localhost:11434',
    'llm_model': 'llama3.2',
    'llm_temperature': 0.3,
    'llm_max_tokens': 8192,
    'frame_interval': 30,
    'scene_threshold': 0.3,
    'auto_summarize': False,
    'max_frame_width': 720,
    'frame_quality': 85,
    'embed_images_in_html': False,
    'copy_screenshots': True,
    'report_template': 'default',
    'keep_temp_files': False,
    'max_transcript_chars': 50000,

    # UI
    'theme': 'system',  # system, light, dark
    'minimize_to_tray': True,
    'hotkey_record': 'ctrl+r',
    'hotkey_stop': 'ctrl+s',
    'log_level': 'INFO',

    # Hotkeys
    'hotkeys_enabled': True,
    'hotkey_pause': 'ctrl+p',
    'hotkey_summarize': 'ctrl+shift+s',

    # Audio
    'audio_fallback_devices': [],
    'audio_force_device': '',

    # FFmpeg
    'ffmpeg_path': '',
    'ffmpeg_threads': 0,
}


class ConfigManager:
    """Manage application configuration with profile support."""

    def __init__(self, config_path: Optional[Path] = None):
        if config_path is None:
            # First check package directory for config.yaml
            package_dir = Path(__file__).parent.parent
            package_config = package_dir / 'config.yaml'

            if package_config.exists():
                config_path = package_config
            else:
                # Use app data directory
                import os
                if os.name == 'nt':
                    base = Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming'))
                else:
                    base = Path.home() / '.config'
                config_path = base / 'MeetRecorder' / 'config.yaml'

        self.config_path = Path(config_path)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self._raw_config: Dict[str, Any] = {}

    def load(self) -> Dict[str, Any]:
        """Load configuration from file, applying active profile."""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    self._raw_config = yaml.safe_load(f) or {}
            except Exception as e:
                print(f"Failed to load config: {e}")
                self._raw_config = {}

        # Start with flat defaults
        merged = DEFAULT_CONFIG.copy()

        # Apply nested config from YAML (top-level keys)
        for key in ['recording', 'transcription', 'summarization', 'gui', 'logging', 'hotkeys', 'audio', 'ffmpeg']:
            if key in self._raw_config and isinstance(self._raw_config[key], dict):
                self._flatten_nested(merged, key, self._raw_config[key])

        # Apply active profile if specified
        active_profile = self._raw_config.get('active_profile')
        if active_profile and 'profiles' in self._raw_config:
            profile_config = self._raw_config['profiles'].get(active_profile)
            if profile_config and isinstance(profile_config, dict):
                # Flatten and apply profile config
                for key in ['recording', 'transcription', 'summarization', 'gui', 'logging', 'hotkeys', 'audio', 'ffmpeg']:
                    if key in profile_config and isinstance(profile_config[key], dict):
                        self._flatten_nested(merged, key, profile_config[key])

        # Apply any flat overrides at root level (backward compat)
        for key, value in self._raw_config.items():
            if key not in ['profiles', 'active_profile'] and not isinstance(value, dict):
                merged[key] = value

        return merged

    def _flatten_nested(self, target: Dict[str, Any], prefix: str, source: Dict[str, Any]) -> None:
        """Flatten nested config dict with prefix (recursive)."""
        for key, value in source.items():
            new_prefix = f"{prefix}_{key}" if prefix else key
            if isinstance(value, dict):
                # Recursively flatten deeper levels
                self._flatten_nested(target, new_prefix, value)
            else:
                target[new_prefix] = value
                # Also set flat key for backward compatibility
                # Use last two components for common patterns (e.g., recording_video_fps -> video_fps)
                parts = new_prefix.split('_')
                if len(parts) >= 2:
                    flat_key = '_'.join(parts[-2:])  # e.g., video_fps
                    target[flat_key] = value
                target[key] = value  # Also set just the key name

    def load_raw(self) -> Dict[str, Any]:
        """Load raw YAML config without flattening."""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    return yaml.safe_load(f) or {}
            except Exception as e:
                print(f"Failed to load config: {e}")
        return {}

    def save(self, config: Dict[str, Any]) -> bool:
        """Save configuration to file (flat format)."""
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(config, f, default_flow_style=False, sort_keys=True)
            return True
        except Exception as e:
            print(f"Failed to save config: {e}")
            return False

    def save_raw(self, raw_config: Dict[str, Any]) -> bool:
        """Save raw nested config to file."""
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(raw_config, f, default_flow_style=False, sort_keys=False)
            return True
        except Exception as e:
            print(f"Failed to save config: {e}")
            return False

    def get_path(self) -> Path:
        """Get config file path."""
        return self.config_path

    def get_profiles(self) -> List[str]:
        """Get list of available profile names."""
        raw = self.load_raw()
        return list(raw.get('profiles', {}).keys())

    def get_active_profile(self) -> str:
        """Get active profile name."""
        raw = self.load_raw()
        return raw.get('active_profile', 'default')

    def set_active_profile(self, profile_name: str) -> bool:
        """Set active profile."""
        raw = self.load_raw()
        if 'profiles' in raw and profile_name in raw['profiles']:
            raw['active_profile'] = profile_name
            return self.save_raw(raw)
        return False

    def get_profile_config(self, profile_name: str) -> Optional[Dict[str, Any]]:
        """Get a specific profile's configuration."""
        raw = self.load_raw()
        return raw.get('profiles', {}).get(profile_name)

    def update_profile(self, profile_name: str, config: Dict[str, Any]) -> bool:
        """Update a profile's configuration."""
        raw = self.load_raw()
        if 'profiles' not in raw:
            raw['profiles'] = {}
        raw['profiles'][profile_name] = config
        return self.save_raw(raw)


def get_config_path() -> Path:
    """Get default config path."""
    import os
    if os.name == 'nt':
        base = Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming'))
    else:
        base = Path.home() / '.config'
    return base / 'MeetRecorder' / 'config.yaml'