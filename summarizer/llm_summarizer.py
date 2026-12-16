"""LLM-based summarization module using Ollama."""
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict

from .transcriber import TranscriptionResult, TranscriptSegment
from .frame_extractor import FrameInfo

logger = logging.getLogger(__name__)


@dataclass
class SummaryTopic:
    """A topic discussed in the meeting."""
    title: str
    start_time: float
    end_time: float
    key_points: List[str]
    screenshots: List[str]  # Frame filenames
    notable_quotes: List[Dict[str, str]]  # [{"speaker": "...", "text": "..."}]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ActionItem:
    """An action item or decision from the meeting."""
    text: str
    assignee: Optional[str] = None
    timestamp: Optional[float] = None
    completed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Participant:
    """Meeting participant info."""
    name: str
    speaking_time: float = 0.0
    role: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SummaryResult:
    """Complete summarization result."""
    meeting_date: str
    meeting_duration: float
    executive_summary: str
    topics: List[SummaryTopic]
    action_items: List[ActionItem]
    participants: List[Participant]
    screenshots: List[Dict[str, Any]]
    raw_transcript: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "meeting_date": self.meeting_date,
            "meeting_duration": self.meeting_duration,
            "executive_summary": self.executive_summary,
            "topics": [t.to_dict() for t in self.topics],
            "action_items": [a.to_dict() for a in self.action_items],
            "participants": [p.to_dict() for p in self.participants],
            "screenshots": self.screenshots,
            "raw_transcript": self.raw_transcript
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


class LLMSummarizer:
    """Summarize meeting transcripts using Ollama LLM."""

    DEFAULT_PROMPT = """You are an expert meeting summarizer. Given a transcript with timestamps and screenshot references, create a detailed summary.

TRANSCRIPT:
{transcript}

SCREENSHOTS:
{screenshots}

Generate a structured summary in JSON format with:
1. **executive_summary**: 2-3 paragraphs overview
2. **topics**: Array of topics, each with:
   - title: string
   - start_time: float (seconds)
   - end_time: float (seconds)
   - key_points: array of strings
   - screenshots: array of screenshot filenames
   - notable_quotes: array of objects with speaker and text
3. **action_items**: Array of objects with text, assignee, timestamp
4. **participants**: Array of objects with name, speaking_time
5. **screenshots**: Array of objects with file, timestamp, description

Format screenshot references in executive_summary as: ![Description](filename.jpg)
Only output valid JSON, no markdown formatting."""

    def __init__(
        self,
        host: str = "http://localhost:11434",
        model: str = "llama3.2",
        temperature: float = 0.3,
        max_tokens: int = 4096
    ):
        """
        Initialize LLM summarizer.

        Args:
            host: Ollama server URL
            model: Model name to use
            temperature: Sampling temperature
            max_tokens: Maximum output tokens
        """
        self.host = host.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = None

    def _get_client(self):
        """Get or create Ollama client."""
        if self._client is None:
            try:
                import ollama
                self._client = ollama.Client(host=self.host)
            except ImportError:
                raise RuntimeError("ollama package not installed. Run: pip install ollama")
        return self._client

    def _format_screenshots(self, frames: List[FrameInfo]) -> str:
        """Format frames list for prompt."""
        if not frames:
            return "No screenshots available."

        lines = []
        for f in frames:
            ts = self._format_timestamp(f.timestamp)
            lines.append(f"- {f.filename}: {ts} ({f.width}x{f.height})")
        return "\n".join(lines)

    def _format_transcript(self, result: TranscriptionResult, max_chars: int = 30000) -> str:
        """Format transcript for prompt."""
        lines = []
        for segment in result.segments:
            ts = self._format_timestamp(segment.start)
            speaker = f" [{segment.speaker}]" if segment.speaker else ""
            lines.append(f"[{ts}]{speaker} {segment.text}")

        text = "\n".join(lines)
        if len(text) > max_chars:
            text = text[:max_chars] + "\n[TRUNCATED...]"
        return text

    def _format_timestamp(self, seconds: float) -> str:
        """Format seconds as HH:MM:SS."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def summarize(
        self,
        transcript: TranscriptionResult,
        frames: List[FrameInfo],
        custom_prompt: Optional[str] = None
    ) -> SummaryResult:
        """
        Generate summary from transcript and frames.

        Args:
            transcript: Transcription result
            frames: Extracted frames
            custom_prompt: Optional custom prompt template

        Returns:
            SummaryResult with structured summary
        """
        client = self._get_client()

        # Prepare prompt
        prompt = custom_prompt or self.DEFAULT_PROMPT
        transcript_text = self._format_transcript(transcript)
        screenshots_text = self._format_screenshots(frames)

        full_prompt = prompt.format(
            transcript=transcript_text,
            screenshots=screenshots_text
        )

        logger.info(f"Generating summary with {self.model}...")

        try:
            response = client.chat(
                model=self.model,
                messages=[
                    {"role": "user", "content": full_prompt}
                ],
                options={
                    "temperature": self.temperature,
                    "num_predict": self.max_tokens,
                }
            )

            content = response["message"]["content"]
            logger.debug(f"LLM response length: {len(content)} chars")

            # Parse JSON response
            summary_data = self._parse_json_response(content)

            # Build SummaryResult
            topics = [SummaryTopic(**t) for t in summary_data.get("topics", [])]
            action_items = [ActionItem(**a) for a in summary_data.get("action_items", [])]
            participants = [Participant(**p) for p in summary_data.get("participants", [])]

            # Format screenshots
            screenshots = []
            for f in frames:
                desc = ""
                for topic in topics:
                    if f.filename in topic.screenshots:
                        desc = f"Topic: {topic.title}"
                        break
                screenshots.append({
                    "file": f.filename,
                    "timestamp": f.timestamp,
                    "description": desc
                })

            result = SummaryResult(
                meeting_date="",  # Will be filled by caller
                meeting_duration=transcript.duration,
                executive_summary=summary_data.get("executive_summary", ""),
                topics=topics,
                action_items=action_items,
                participants=participants,
                screenshots=screenshots,
                raw_transcript=transcript_text
            )

            logger.info("Summary generated successfully")
            return result

        except Exception as e:
            logger.error(f"Summarization failed: {e}")
            raise

    def _parse_json_response(self, content: str) -> Dict[str, Any]:
        """Parse JSON from LLM response, handling potential formatting issues."""
        # Try to find JSON in response
        content = content.strip()

        # Remove markdown code fences if present
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]

        content = content.strip()

        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse failed, trying to extract: {e}")

            # Try to extract JSON from text
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass

            # Fallback: return minimal structure
            return {
                "executive_summary": "Failed to parse LLM response",
                "topics": [],
                "action_items": [],
                "participants": [],
                "screenshots": []
            }

    @staticmethod
    def save_summary(result: SummaryResult, output_path: Path) -> None:
        """Save summary to JSON file."""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(result.to_json())

    @staticmethod
    def load_summary(input_path: Path) -> SummaryResult:
        """Load summary from JSON file."""
        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        topics = [SummaryTopic(**t) for t in data.get("topics", [])]
        action_items = [ActionItem(**a) for a in data.get("action_items", [])]
        participants = [Participant(**p) for p in data.get("participants", [])]

        return SummaryResult(
            meeting_date=data.get("meeting_date", ""),
            meeting_duration=data.get("meeting_duration", 0),
            executive_summary=data.get("executive_summary", ""),
            topics=topics,
            action_items=action_items,
            participants=participants,
            screenshots=data.get("screenshots", []),
            raw_transcript=data.get("raw_transcript")
        )


def list_ollama_models(host: str = "http://localhost:11434") -> List[str]:
    """List available Ollama models."""
    try:
        import ollama
        client = ollama.Client(host=host)
        models = client.list()
        return [m["name"] for m in models.get("models", [])]
    except Exception as e:
        logger.error(f"Failed to list Ollama models: {e}")
        return []