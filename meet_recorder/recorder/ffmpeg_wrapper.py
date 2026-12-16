"""
FFmpeg wrapper for building and executing recording commands.
"""
import subprocess
import shlex
import sys
import os
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import json


def get_bundled_path(filename: str) -> Optional[str]:
    """Get path to bundled file in PyInstaller or development environment."""
    if getattr(sys, 'frozen', False):
        # Running in PyInstaller bundle
        base_path = Path(sys._MEIPASS)
        candidate = base_path / filename
        if candidate.exists():
            return str(candidate)
        # Also check in a potential ffmpeg subdirectory
        candidate2 = base_path / 'ffmpeg' / filename
        if candidate2.exists():
            return str(candidate2)
    else:
        # Running in development - check project root
        base_path = Path(__file__).parent.parent.parent
        candidate = base_path / filename
        if candidate.exists():
            return str(candidate)
    return None


@dataclass
class FFmpegCommand:
    """Represents a built ffmpeg command."""
    cmd: List[str]
    description: str

    def __str__(self) -> str:
        return ' '.join(shlex.quote(arg) for arg in self.cmd)

    def run(self, **kwargs) -> subprocess.CompletedProcess:
        """Execute the command."""
        return subprocess.run(self.cmd, capture_output=True, text=True, **kwargs)


class FFmpegWrapper:
    """Wrapper for ffmpeg operations."""

    def __init__(self, ffmpeg_path: Optional[str] = None, ffprobe_path: Optional[str] = None):
        # Auto-detect bundled ffmpeg if not provided
        if ffmpeg_path is None:
            ffmpeg_path = get_bundled_path("ffmpeg.exe") or "ffmpeg"
        if ffprobe_path is None:
            ffprobe_path = get_bundled_path("ffprobe.exe") or "ffprobe"

        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self._verify_installation()

    def _verify_installation(self) -> None:
        """Verify ffmpeg and ffprobe are available."""
        for tool, path in [("ffmpeg", self.ffmpeg_path), ("ffprobe", self.ffprobe_path)]:
            try:
                # Use longer timeout and don't capture output to avoid potential hangs
                result = subprocess.run([path, "-version"], capture_output=False, timeout=15)
                if result.returncode != 0:
                    raise RuntimeError(f"{tool} not found at {path}")
            except FileNotFoundError:
                raise RuntimeError(f"{tool} not found at {path}. Please install ffmpeg.")
            except subprocess.TimeoutExpired:
                # If verification times out, assume it's available but slow to start
                # This can happen with bundled ffmpeg in PyInstaller
                pass

    def list_audio_devices(self) -> List[Dict[str, str]]:
        """List available audio input devices (WASAPI/dshow)."""
        cmd = [self.ffmpeg_path, "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        devices = []
        current_type = None
        for line in result.stderr.split('\n'):
            if "DirectShow audio devices" in line:
                current_type = "audio"
            elif "DirectShow video devices" in line:
                current_type = "video"
            elif current_type and '"' in line:
                # Parse: "Device Name" (identifier)
                parts = line.split('"')
                if len(parts) >= 3:
                    name = parts[1]
                    identifier = parts[2].strip().strip('()')
                    devices.append({"name": name, "identifier": identifier, "type": current_type})
        return devices

    def list_windows(self) -> List[Dict[str, str]]:
        """List capturable windows using gdigrab."""
        cmd = [self.ffmpeg_path, "-f", "gdigrab", "-list_draws", "true", "-i", "desktop"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        windows = []
        for line in result.stderr.split('\n'):
            if 'title=' in line and 'window' in line.lower():
                # Parse window title
                try:
                    title_start = line.index('title=') + 6
                    title_end = line.index('"', title_start)
                    title = line[title_start:title_end]
                    if title and len(title) > 3:
                        windows.append({"title": title, "identifier": title})
                except ValueError:
                    pass
        return windows

    def find_meet_windows(self) -> List[Dict[str, str]]:
        """Find Google Meet related windows."""
        all_windows = self.list_windows()
        meet_keywords = ["meet", "google meet", "hangouts"]
        meet_windows = []
        for w in all_windows:
            title_lower = w["title"].lower()
            if any(kw in title_lower for kw in meet_keywords):
                meet_windows.append(w)
        return meet_windows

    def build_audio_capture_cmd(
        self,
        output_path: Path,
        device: str = "default",
        codec: str = "aac",
        bitrate: str = "128k",
        sample_rate: int = 44100,
        duration: Optional[int] = None
    ) -> FFmpegCommand:
        """Build command for WASAPI loopback audio capture."""
        cmd = [
            self.ffmpeg_path,
            "-y",  # Overwrite
            "-f", "wasapi",
            "-i", device,
            "-c:a", codec,
            "-b:a", bitrate,
            "-ar", str(sample_rate),
            "-ac", "2",  # Stereo
        ]
        if duration:
            cmd.extend(["-t", str(duration)])
        cmd.append(str(output_path))
        return FFmpegCommand(cmd, f"Audio capture to {output_path}")

    def build_screen_capture_cmd(
        self,
        output_path: Path,
        window_title: str,
        fps: int = 10,
        crf: int = 28,
        preset: str = "ultrafast",
        max_width: int = 1280,
        show_mouse: bool = True,
        duration: Optional[int] = None
    ) -> FFmpegCommand:
        """Build command for gdigrab screen capture."""
        # Build filter chain for scaling
        vf_filters = [f"scale='min({max_width},iw)':-1"]
        vf = ",".join(vf_filters)

        cmd = [
            self.ffmpeg_path,
            "-y",
            "-f", "gdigrab",
            "-framerate", str(fps),
            "-draw_mouse", "1" if show_mouse else "0",
            "-i", f"title={window_title}",
            "-vf", vf,
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-colorspace", "bt709",
            "-color_primaries", "bt709",
            "-color_trc", "bt709",
        ]
        if duration:
            cmd.extend(["-t", str(duration)])
        cmd.append(str(output_path))
        return FFmpegCommand(cmd, f"Screen capture of '{window_title}' to {output_path}")

    def build_combined_capture_cmd(
        self,
        output_path: Path,
        window_title: str,
        audio_device: str = "default",
        fps: int = 10,
        crf: int = 28,
        preset: str = "ultrafast",
        max_width: int = 1280,
        audio_codec: str = "aac",
        audio_bitrate: str = "128k",
        audio_sample_rate: int = 44100,
        segment_time: Optional[int] = None,
        show_mouse: bool = True
    ) -> FFmpegCommand:
        """Build command for combined audio + screen capture with optional segmentation."""
        vf_filters = [f"scale='min({max_width},iw)':-1"]
        vf = ",".join(vf_filters)

        cmd = [
            self.ffmpeg_path,
            "-y",
            # Audio input (WASAPI loopback)
            "-f", "wasapi",
            "-i", audio_device,
            # Video input (gdigrab)
            "-f", "gdigrab",
            "-framerate", str(fps),
            "-draw_mouse", "1" if show_mouse else "0",
            "-i", f"title={window_title}",
            # Video encoding
            "-map", "1:v",
            "-vf", vf,
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-colorspace", "bt709",
            "-color_primaries", "bt709",
            "-color_trc", "bt709",
            # Audio encoding
            "-map", "0:a",
            "-c:a", audio_codec,
            "-b:a", audio_bitrate,
            "-ar", str(audio_sample_rate),
            "-ac", "2",
        ]

        if segment_time:
            # Segmented output
            output_pattern = str(output_path).replace(".mp4", "_%03d.mp4")
            cmd.extend([
                "-f", "segment",
                "-segment_time", str(segment_time),
                "-reset_timestamps", "1",
                "-segment_format", "mp4",
                output_pattern
            ])
        else:
            cmd.append(str(output_path))

        return FFmpegCommand(cmd, f"Combined capture of '{window_title}' to {output_path}")

    def extract_audio(self, input_path: Path, output_path: Path, sample_rate: int = 16000) -> FFmpegCommand:
        """Extract audio from video for transcription."""
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-i", str(input_path),
            "-vn",  # No video
            "-ac", "1",  # Mono
            "-ar", str(sample_rate),
            "-c:a", "pcm_s16le",  # Uncompressed WAV
            str(output_path)
        ]
        return FFmpegCommand(cmd, f"Extract audio from {input_path}")

    def extract_frames(
        self,
        input_path: Path,
        output_dir: Path,
        interval: int = 30,
        scene_threshold: float = 0.3,
        max_width: int = 720,
        quality: int = 85
    ) -> FFmpegCommand:
        """Extract frames at interval and on scene changes."""
        output_pattern = str(output_dir / "frame_%06d.jpg")
        # Complex filter: select frames every N seconds OR on scene change
        select_filter = f"select='gte(t,{interval})*mod(t,{interval})+gte(scene,{scene_threshold})'"

        cmd = [
            self.ffmpeg_path,
            "-y",
            "-i", str(input_path),
            "-vf", f"{select_filter},scale='min({max_width},iw)':-1",
            "-vsync", "vfr",  # Variable frame rate for selected frames
            "-q:v", str(quality),
            "-frame_pts", "1",  # Use PTS for naming
            output_pattern
        ]
        return FFmpegCommand(cmd, f"Extract frames from {input_path} every {interval}s")

    def create_contact_sheet(
        self,
        input_dir: Path,
        output_path: Path,
        columns: int = 5,
        rows: int = 5,
        thumb_width: int = 160
    ) -> FFmpegCommand:
        """Create a contact sheet (grid) from extracted frames."""
        # Use ffmpeg's tile filter
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-pattern_type", "glob",
            "-i", str(input_dir / "frame_*.jpg"),
            "-vf", f"scale={thumb_width}:-1,tile={columns}x{rows}",
            "-q:v", "2",
            str(output_path)
        ]
        return FFmpegCommand(cmd, f"Create contact sheet from {input_dir}")

    def get_video_info(self, input_path: Path) -> Dict[str, Any]:
        """Get video metadata using ffprobe."""
        cmd = [
            self.ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(input_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"ffprobe failed: {result.stderr}")
        return json.loads(result.stdout)

    def get_duration(self, input_path: Path) -> float:
        """Get video duration in seconds."""
        info = self.get_video_info(input_path)
        if 'format' in info and 'duration' in info['format']:
            return float(info['format']['duration'])
        for stream in info.get('streams', []):
            if 'duration' in stream:
                return float(stream['duration'])
        return 0.0

    def concatenate_segments(self, segment_paths: List[Path], output_path: Path) -> FFmpegCommand:
        """Concatenate segmented recordings into single file."""
        # Create concat file
        concat_file = output_path.with_suffix('.txt')
        with open(concat_file, 'w') as f:
            for seg in segment_paths:
                f.write(f"file '{seg.absolute()}'\n")

        cmd = [
            self.ffmpeg_path,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy",
            str(output_path)
        ]
        return FFmpegCommand(cmd, f"Concatenate {len(segment_paths)} segments")


def test_ffmpeg_setup() -> bool:
    """Test if ffmpeg is properly configured for recording."""
    try:
        wrapper = FFmpegWrapper()
        # Test audio devices
        audio_devices = wrapper.list_audio_devices()
        print(f"Found {len(audio_devices)} audio devices")
        for d in audio_devices[:5]:
            print(f"  - {d['name']} ({d['identifier']})")

        # Test window listing
        windows = wrapper.list_windows()
        print(f"Found {len(windows)} capturable windows")
        for w in windows[:5]:
            print(f"  - {w['title']}")

        # Test Meet windows
        meet_windows = wrapper.find_meet_windows()
        print(f"Found {len(meet_windows)} Google Meet windows")
        for w in meet_windows:
            print(f"  - {w['title']}")

        return True
    except Exception as e:
        print(f"FFmpeg setup test failed: {e}")
        return False


if __name__ == "__main__":
    test_ffmpeg_setup()