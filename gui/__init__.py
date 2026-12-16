"""
GUI package - CustomTkinter interface.
"""
from .app import MeetRecorderApp
from .record_tab import RecordTab
from .recordings_tab import RecordingsTab
from .settings_tab import SettingsTab

__all__ = [
    'MeetRecorderApp',
    'RecordTab',
    'RecordingsTab',
    'SettingsTab',
]