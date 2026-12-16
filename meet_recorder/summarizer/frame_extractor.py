"""Frame extraction module for video screenshots."""
import json
import logging
import subprocess
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict
from PIL import Image

logger = logging.getLogger(__name__)


@dataclass
class FrameInfo:
    """Information about an extracted frame."""
    filename: str
    timestamp: float  # Seconds from start
    index: int
    width: int
    height: int
    size_bytes: int
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FrameExtractor:
    """Extract frames from video at intervals and on scene changes."""

    def __init__(
        self,
        interval_seconds: int = 30,
        scene_threshold: float = 0.3,
        max_width: int = 720,
        quality: int = 85
    ):
        """
        Initialize frame extractor.

        Args:
            interval_seconds: Extract frame every N seconds
            scene_threshold: Scene change detection threshold (0-1)
            max_width: Maximum frame width (maintains aspect ratio)
            quality: JPEG quality (1-100)
        """
        self.interval_seconds = interval_seconds
        self.scene_threshold = scene_threshold
        self.max_width = max_width
        self.quality = quality

    def extract_frames(
        self,
        video_path: Path,
        output_dir: Path
    ) -> List[FrameInfo]:
        """
        Extract frames from video.

        Args:
            video_path: Path to video file
            output_dir: Directory to save frames

        Returns:
            List of FrameInfo objects
        """
        output_dir.mkdir(parents=True, exist_ok=True)

        # Build ffmpeg command for frame extraction
        output_pattern = str(output_dir / "frame_%06d.jpg")

        # Select filter: every N seconds OR scene change
        select_filter = (
            f"select='gte(t,{self.interval_seconds})*mod(t,{self.interval_seconds})"
            f"+gte(scene,{self.scene_threshold})'"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vf", f"{select_filter},scale='min({self.max_width},iw)':-1",
            "-vsync", "vfr",  # Variable frame rate for selected frames
            "-q:v", str(self.quality),
            "-frame_pts", "1",  # Use PTS for naming (timestamp in milliseconds)
            output_pattern
        ]

        logger.info(f"Extracting frames from {video_path}")
        logger.debug(f"Command: {' '.join(cmd)}")

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if result.returncode != 0:
                logger.error(f"Frame extraction failed: {result.stderr}")
                return []
        except subprocess.TimeoutExpired:
            logger.error("Frame extraction timed out")
            return []
        except Exception as e:
            logger.error(f"Frame extraction error: {e}")
            return []

        # Collect frame info
        frames = []
        frame_files = sorted(output_dir.glob("frame_*.jpg"))

        for idx, frame_file in enumerate(frame_files):
            try:
                stat = frame_file.stat()
                with Image.open(frame_file) as img:
                    width, height = img.size

                # Parse timestamp from filename (PTS in milliseconds)
                # Format: frame_000123.jpg where 123 = milliseconds
                stem = frame_file.stem
                if stem.startswith("frame_"):
                    pts_str = stem[6:]
                    try:
                        timestamp = int(pts_str) / 1000.0  # Convert to seconds
                    except ValueError:
                        timestamp = idx * self.interval_seconds
                else:
                    timestamp = idx * self.interval_seconds

                frames.append(FrameInfo(
                    filename=frame_file.name,
                    timestamp=timestamp,
                    index=idx,
                    width=width,
                    height=height,
                    size_bytes=stat.st_size
                ))
            except Exception as e:
                logger.error(f"Error processing frame {frame_file}: {e}")

        logger.info(f"Extracted {len(frames)} frames")
        return frames

    def create_contact_sheet(
        self,
        frames: List[FrameInfo],
        frames_dir: Path,
        output_path: Path,
        columns: int = 5,
        rows: int = 5,
        thumb_width: int = 160
    ) -> bool:
        """
        Create a contact sheet (grid) from extracted frames.

        Args:
            frames: List of FrameInfo objects
            frames_dir: Directory containing frame images
            output_path: Output path for contact sheet
            columns: Number of columns in grid
            rows: Number of rows in grid
            thumb_width: Thumbnail width in pixels

        Returns:
            True if successful
        """
        if not frames:
            return False

        frame_files = [str(frames_dir / f.filename) for f in frames]

        cmd = [
            "ffmpeg", "-y",
            *sum([["-i", f] for f in frame_files], []),
            "-filter_complex",
            f"tile={columns}x{rows}:padding=5:margin=10,scale={thumb_width}:-1",
            "-q:v", "2",
            str(output_path)
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, timeout=120)
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Contact sheet creation failed: {e}")
            return False

    @staticmethod
    def get_frame_at_timestamp(
        video_path: Path,
        timestamp: float,
        output_path: Path,
        max_width: int = 1280
    ) -> bool:
        """Extract a single frame at specific timestamp."""
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(timestamp),
            "-i", str(video_path),
            "-vframes", "1",
            "-vf", f"scale='min({max_width},iw)':-1",
            "-q:v", "2",
            str(output_path)
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, timeout=30)
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Single frame extraction failed: {e}")
            return False

    @staticmethod
    def save_frames_index(frames: List[FrameInfo], output_path: Path) -> None:
        """Save frames index to JSON."""
        data = [f.to_dict() for f in frames]
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)

    @staticmethod
    def load_frames_index(input_path: Path) -> List[FrameInfo]:
        """Load frames index from JSON."""
        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return [FrameInfo(**d) for d in data]


def find_frame_for_timestamp(frames: List[FrameInfo], timestamp: float) -> Optional[FrameInfo]:
    """Find the frame closest to a given timestamp."""
    if not frames:
        return None

    return min(frames, key=lambda f: abs(f.timestamp - timestamp))