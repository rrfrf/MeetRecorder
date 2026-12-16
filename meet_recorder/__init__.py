"""
Meet Recorder - Google Meet Recording & Summarization
"""
__version__ = "1.0.0"
__author__ = "MeetRecorder Team"
__description__ = "Local-first Google Meet recorder with AI summarization"

from .recorder import MeetRecorder, RecordingConfig, RecordingMetadata
from .summarizer import Transcriber, FrameExtractor, LLMSummarizer, ReportGenerator
from .gui import MeetRecorderApp

__all__ = [
    'MeetRecorder',
    'RecordingConfig',
    'RecordingMetadata',
    'Transcriber',
    'FrameExtractor',
    'LLMSummarizer',
    'ReportGenerator',
    'MeetRecorderApp',
]