"""Transcription module using faster-whisper."""
import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict
from enum import Enum

logger = logging.getLogger(__name__)


class WhisperModel(Enum):
    """Available Whisper model sizes."""
    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE_V3 = "large-v3"


@dataclass
class TranscriptSegment:
    """A single transcript segment with timing."""
    start: float
    end: float
    text: str
    confidence: float = 0.0
    speaker: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TranscriptionResult:
    """Complete transcription result."""
    language: str
    language_probability: float
    duration: float
    segments: List[TranscriptSegment]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "language": self.language,
            "language_probability": self.language_probability,
            "duration": self.duration,
            "segments": [s.to_dict() for s in self.segments]
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def get_full_text(self) -> str:
        """Get full transcript text."""
        return " ".join(s.text for s in self.segments)


class Transcriber:
    """Transcribe audio using faster-whisper."""

    def __init__(
        self,
        model: str = "base",
        device: str = "auto",
        compute_type: str = "int8",
        language: str = "auto"
    ):
        """
        Initialize transcriber.

        Args:
            model: Whisper model size (tiny, base, small, medium, large-v3)
            device: Device to use (auto, cpu, cuda)
            compute_type: Compute type (int8, float16, float32)
            language: Language code (auto for auto-detect)
        """
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self.language = None if language == "auto" else language
        self._model = None
        self._load_model()

    def _load_model(self) -> None:
        """Load the faster-whisper model."""
        try:
            from faster_whisper import WhisperModel

            # Determine device - avoid importing torch to keep bundle small
            # faster-whisper with ctranslate2 doesn't need torch at runtime
            if self.device == "auto":
                # Default to CPU for bundled version to avoid torch dependency
                device = "cpu"
            else:
                device = self.device

            logger.info(f"Loading Whisper model: {self.model_name} on {device} ({self.compute_type})")
            self._model = WhisperModel(
                self.model_name,
                device=device,
                compute_type=self.compute_type
            )
            logger.info("Model loaded successfully")
        except ImportError:
            raise RuntimeError("faster-whisper not installed. Run: pip install faster-whisper")
        except Exception as e:
            raise RuntimeError(f"Failed to load model: {e}")

    def transcribe_file(
        self,
        audio_path: Path,
        chunk_duration: int = 300,
        overlap: float = 5.0
    ) -> TranscriptionResult:
        """
        Transcribe an audio file.

        Args:
            audio_path: Path to audio file (WAV, MP3, M4A, etc.)
            chunk_duration: Process in chunks of this many seconds
            overlap: Overlap between chunks in seconds

        Returns:
            TranscriptionResult with segments
        """
        if not self._model:
            raise RuntimeError("Model not loaded")

        logger.info(f"Transcribing: {audio_path}")

        # Transcribe with faster-whisper
        segments, info = self._model.transcribe(
            str(audio_path),
            language=self.language,
            beam_size=5,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
        )

        # Convert to our format
        transcript_segments = []
        for segment in segments:
            transcript_segments.append(TranscriptSegment(
                start=segment.start,
                end=segment.end,
                text=segment.text.strip(),
                confidence=segment.avg_logprob if hasattr(segment, 'avg_logprob') else 0.0
            ))

        result = TranscriptionResult(
            language=info.language,
            language_probability=info.language_probability,
            duration=info.duration,
            segments=transcript_segments
        )

        logger.info(f"Transcription complete: {len(transcript_segments)} segments, "
                   f"language={result.language} ({result.language_probability:.2f})")

        return result

    def transcribe_segments(
        self,
        audio_path: Path,
        segment_duration: int = 300,
        overlap: float = 5.0
    ) -> TranscriptionResult:
        """
        Transcribe long audio by splitting into segments.

        Args:
            audio_path: Path to audio file
            segment_duration: Duration of each segment in seconds
            overlap: Overlap between segments in seconds

        Returns:
            Combined TranscriptionResult
        """
        # For now, use direct transcription which handles long audio
        # Future: split into chunks for very long audio
        return self.transcribe_file(audio_path, segment_duration, overlap)

    @staticmethod
    def extract_audio_for_transcription(
        video_path: Path,
        output_path: Path,
        sample_rate: int = 16000,
        channels: int = 1
    ) -> bool:
        """
        Extract audio from video file optimized for transcription.

        Uses ffmpeg to extract mono 16kHz WAV.
        """
        try:
            import subprocess
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-vn",  # No video
                "-ac", str(channels),  # Mono
                "-ar", str(sample_rate),  # 16kHz
                "-c:a", "pcm_s16le",  # Uncompressed WAV
                str(output_path)
            ]
            result = subprocess.run(cmd, capture_output=True, timeout=300)
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Audio extraction failed: {e}")
            return False

    @staticmethod
    def save_transcript(result: TranscriptionResult, output_path: Path) -> None:
        """Save transcript to JSON file."""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(result.to_json())

    @staticmethod
    def load_transcript(input_path: Path) -> TranscriptionResult:
        """Load transcript from JSON file."""
        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        segments = [TranscriptSegment(**s) for s in data.get("segments", [])]
        return TranscriptionResult(
            language=data["language"],
            language_probability=data["language_probability"],
            duration=data["duration"],
            segments=segments
        )


def format_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS.mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"


def format_transcript_for_llm(result: TranscriptionResult, max_chars: int = 50000) -> str:
    """Format transcript for LLM consumption with timestamps."""
    lines = []
    for segment in result.segments:
        timestamp = format_timestamp(segment.start)
        lines.append(f"[{timestamp}] {segment.text}")

    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n[TRUNCATED...]"
    return text