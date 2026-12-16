"""
Window finding utilities for locating Google Meet windows.
"""
import re
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import subprocess
import platform

from .ffmpeg_wrapper import FFmpegWrapper


@dataclass
class WindowInfo:
    """Information about a capturable window."""
    title: str
    process_name: str = ""
    hwnd: int = 0
    rect: Tuple[int, int, int, int] = (0, 0, 0, 0)  # left, top, right, bottom
    is_meet: bool = False
    confidence: float = 0.0


class WindowFinder:
    """Find and identify Google Meet windows for recording."""

    # Patterns to identify Google Meet windows
    MEET_PATTERNS = [
        (r"google meet", 1.0),
        (r"meet\.google\.com", 0.95),
        (r"hangouts", 0.8),
        (r"meet - ", 0.9),
        (r" - meet$", 0.85),
    ]

    BROWSER_PATTERNS = [
        (r"chrome", "Chrome"),
        (r"edge", "Edge"),
        (r"firefox", "Firefox"),
        (r"brave", "Brave"),
        (r"opera", "Opera"),
    ]

    def __init__(self, ffmpeg_wrapper: Optional[FFmpegWrapper] = None):
        self.ffmpeg = ffmpeg_wrapper or FFmpegWrapper()
        self._cache: List[WindowInfo] = []
        self._cache_time = 0

    def find_all_windows(self, force_refresh: bool = False) -> List[WindowInfo]:
        """Find all capturable windows using ffmpeg gdigrab."""
        import time
        if not force_refresh and self._cache and (time.time() - self._cache_time) < 5:
            return self._cache

        windows = []
        raw_windows = self.ffmpeg.list_windows()

        for w in raw_windows:
            title = w.get("title", "")
            if not title or len(title) < 3:
                continue

            info = WindowInfo(
                title=title,
                is_meet=self._is_meet_window(title),
                confidence=self._calculate_confidence(title)
            )
            info.process_name = self._detect_browser(title)
            windows.append(info)

        # Sort by confidence (Meet windows first)
        windows.sort(key=lambda w: (-w.confidence, w.title))
        self._cache = windows
        self._cache_time = time.time()
        return windows

    def find_meet_windows(self, force_refresh: bool = False) -> List[WindowInfo]:
        """Find only Google Meet related windows."""
        all_windows = self.find_all_windows(force_refresh)
        return [w for w in all_windows if w.is_meet]

    def get_best_meet_window(self, force_refresh: bool = False) -> Optional[WindowInfo]:
        """Get the most likely Google Meet window."""
        meet_windows = self.find_meet_windows(force_refresh)
        return meet_windows[0] if meet_windows else None

    def _is_meet_window(self, title: str) -> bool:
        """Check if window title indicates Google Meet."""
        title_lower = title.lower()
        return any(re.search(pattern, title_lower) for pattern, _ in self.MEET_PATTERNS)

    def _calculate_confidence(self, title: str) -> float:
        """Calculate confidence score for Meet window."""
        title_lower = title.lower()
        max_confidence = 0.0
        for pattern, confidence in self.MEET_PATTERNS:
            if re.search(pattern, title_lower):
                max_confidence = max(max_confidence, confidence)
        return max_confidence

    def _detect_browser(self, title: str) -> str:
        """Detect browser from window title."""
        title_lower = title.lower()
        for pattern, browser in self.BROWSER_PATTERNS:
            if re.search(pattern, title_lower):
                return browser
        return "Unknown"

    def get_window_title_for_ffmpeg(self, window: WindowInfo) -> str:
        """Get properly escaped window title for ffmpeg gdigrab."""
        # ffmpeg gdigrab expects the exact window title
        # Escape special characters
        title = window.title
        # Handle quotes
        title = title.replace('"', '\\"')
        return title

    def validate_window_capturable(self, window: WindowInfo) -> Tuple[bool, str]:
        """Test if a window can be captured by ffmpeg."""
        try:
            title = self.get_window_title_for_ffmpeg(window)
            cmd = [
                self.ffmpeg.ffmpeg_path,
                "-f", "gdigrab",
                "-framerate", "1",
                "-t", "1",
                "-i", f"title={title}",
                "-f", "null", "-"
            ]
            result = subprocess.run(cmd, capture_output=True, timeout=10)
            if result.returncode == 0:
                return True, "Window is capturable"
            else:
                return False, f"ffmpeg error: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, "Capture test timed out"
        except Exception as e:
            return False, f"Error: {e}"


def find_meet_window_interactive() -> Optional[WindowInfo]:
    """Interactive window selection for Meet windows."""
    finder = WindowFinder()
    windows = finder.find_meet_windows()

    if not windows:
        print("No Google Meet windows found.")
        print("Make sure you have a Google Meet tab open in your browser.")
        return None

    print("\nFound Google Meet windows:")
    for i, w in enumerate(windows):
        print(f"  [{i}] {w.title}")
        print(f"      Browser: {w.process_name}, Confidence: {w.confidence:.0%}")

    if len(windows) == 1:
        print("\nAuto-selecting the only Meet window found.")
        return windows[0]

    try:
        choice = input("\nSelect window number (or Enter for first): ").strip()
        if not choice:
            return windows[0]
        idx = int(choice)
        if 0 <= idx < len(windows):
            return windows[idx]
    except (ValueError, KeyboardInterrupt):
        pass

    return windows[0]


if __name__ == "__main__":
    finder = WindowFinder()
    print("Scanning for windows...")
    windows = finder.find_all_windows()
    print(f"\nTotal windows: {len(windows)}")

    meet_windows = finder.find_meet_windows()
    print(f"Meet windows: {len(meet_windows)}")

    for w in meet_windows:
        print(f"  - {w.title} (confidence: {w.confidence:.0%}, browser: {w.process_name})")
        capturable, msg = finder.validate_window_capturable(w)
        print(f"    Capturable: {capturable} - {msg}")