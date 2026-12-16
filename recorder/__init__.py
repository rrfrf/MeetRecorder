"""
Meet Recorder package - Core recording engine.
"""
from .meet_recorder import (
    MeetRecorder,
    RecordingConfig,
    RecordingMetadata,
    SegmentInfo,
    RecordingStatus,
    QUALITY_PRESETS,
    test_recording,
)
from .ffmpeg_wrapper import FFmpegWrapper, FFmpegCommand
from .window_finder import WindowFinder, WindowInfo, find_meet_window_interactive

__all__ = [
    'MeetRecorder',
    'RecordingConfig',
    'RecordingMetadata',
    'SegmentInfo',
    'RecordingStatus',
    'QUALITY_PRESETS',
    'test_recording',
    'FFmpegWrapper',
    'FFmpegCommand',
    'WindowFinder',
    'WindowInfo',
    'find_meet_window_interactive',
]