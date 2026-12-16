"""
Main summarization pipeline - orchestrates transcription, frame extraction,
LLM summarization, and report generation.
"""
import json
import logging
import shutil
import time
from pathlib import Path
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum

from .transcriber import Transcriber, TranscriptionResult, TranscriptSegment
from .frame_extractor import FrameExtractor, FrameInfo
from .llm_summarizer import (
    LLMSummarizer,
    SummaryResult,
    SummaryTopic,
    ActionItem,
    Participant,
)
from .report_generator import ReportGenerator, ReportConfig

logger = logging.getLogger(__name__)


class PipelineStage(Enum):
    """Pipeline execution stages."""
    IDLE = "idle"
    EXTRACTING_AUDIO = "extracting_audio"
    TRANSCRIBING = "transcribing"
    EXTRACTING_FRAMES = "extracting_frames"
    SUMMARIZING = "summarizing"
    GENERATING_REPORTS = "generating_reports"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class PipelineConfig:
    """Configuration for the summarization pipeline."""
    # Input/output
    video_path: Path
    output_dir: Path

    # Transcription settings
    whisper_model: str = "base"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"
    whisper_language: str = "auto"
    chunk_duration: int = 300

    # Frame extraction settings
    frame_interval: int = 30
    scene_threshold: float = 0.3
    max_frame_width: int = 720
    frame_quality: int = 85

    # LLM settings
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_temperature: float = 0.3
    ollama_max_tokens: int = 4096

    # Report settings
    include_screenshots: bool = True
    embed_images_in_html: bool = False
    copy_screenshots: bool = True
    report_template: str = "default"

    # Processing options
    keep_temp_files: bool = False
    max_transcript_chars: int = 50000

    def __post_init__(self):
        self.video_path = Path(self.video_path)
        self.output_dir = Path(self.output_dir)


@dataclass
class PipelineResult:
    """Complete pipeline execution result."""
    success: bool
    session_id: str
    video_path: Path
    output_dir: Path

    # Timing
    start_time: float
    end_time: Optional[float] = None
    total_duration: float = 0

    # Stage timings
    stage_durations: Dict[str, float] = None

    # Results
    transcription: Optional[TranscriptionResult] = None
    frames: List[FrameInfo] = None
    summary: Optional[SummaryResult] = None
    report_paths: Dict[str, Path] = None

    # Errors
    error: Optional[str] = None
    stage: PipelineStage = PipelineStage.IDLE

    def __post_init__(self):
        if self.stage_durations is None:
            self.stage_durations = {}
        if self.frames is None:
            self.frames = []
        if self.report_paths is None:
            self.report_paths = {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "session_id": self.session_id,
            "video_path": str(self.video_path),
            "output_dir": str(self.output_dir),
            "start_time": self.start_time,
            "end_time": self.end_time,
            "total_duration": self.total_duration,
            "stage_durations": self.stage_durations,
            "has_transcription": self.transcription is not None,
            "num_frames": len(self.frames),
            "has_summary": self.summary is not None,
            "report_paths": {k: str(v) for k, v in self.report_paths.items()},
            "error": self.error,
            "stage": self.stage.value,
        }


class SummarizationPipeline:
    """
    Complete meeting summarization pipeline.

    Orchestrates:
    1. Audio extraction from video
    2. Transcription with faster-whisper
    3. Frame extraction with scene detection
    4. LLM summarization with Ollama
    5. Report generation (Markdown, HTML, JSON)
    """

    def __init__(
        self,
        config: PipelineConfig,
        progress_callback: Optional[Callable[[PipelineStage, float, str], None]] = None
    ):
        """
        Initialize pipeline.

        Args:
            config: Pipeline configuration
            progress_callback: Optional callback(stage, progress_percent, message)
        """
        self.config = config
        self.progress_callback = progress_callback

        # Ensure output directory exists
        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        # Temp directory for intermediate files
        self.temp_dir = self.config.output_dir / "temp"
        self.temp_dir.mkdir(parents=True, exist_ok=True)

        # Session ID
        self.session_id = f"summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Components (lazy loaded)
        self._transcriber: Optional[Transcriber] = None
        self._frame_extractor: Optional[FrameExtractor] = None
        self._llm_summarizer: Optional[LLMSummarizer] = None
        self._report_generator: Optional[ReportGenerator] = None

        # Results
        self._result = PipelineResult(
            success=False,
            session_id=self.session_id,
            video_path=self.config.video_path,
            output_dir=self.config.output_dir,
            start_time=time.time(),
        )

    def _emit_progress(self, stage: PipelineStage, progress: float, message: str) -> None:
        """Emit progress update."""
        self._result.stage = stage
        if self.progress_callback:
            try:
                self.progress_callback(stage, progress, message)
            except Exception as e:
                logger.error(f"Progress callback error: {e}")

    def _get_transcriber(self) -> Transcriber:
        """Get or create transcriber."""
        if self._transcriber is None:
            self._transcriber = Transcriber(
                model=self.config.whisper_model,
                device=self.config.whisper_device,
                compute_type=self.config.whisper_compute_type,
                language=self.config.whisper_language,
            )
        return self._transcriber

    def _get_frame_extractor(self) -> FrameExtractor:
        """Get or create frame extractor."""
        if self._frame_extractor is None:
            self._frame_extractor = FrameExtractor(
                interval_seconds=self.config.frame_interval,
                scene_threshold=self.config.scene_threshold,
                max_width=self.config.max_frame_width,
                quality=self.config.frame_quality,
            )
        return self._frame_extractor

    def _get_llm_summarizer(self) -> LLMSummarizer:
        """Get or create LLM summarizer."""
        if self._llm_summarizer is None:
            self._llm_summarizer = LLMSummarizer(
                host=self.config.ollama_host,
                model=self.config.ollama_model,
                temperature=self.config.ollama_temperature,
                max_tokens=self.config.ollama_max_tokens,
            )
        return self._llm_summarizer

    def _get_report_generator(self) -> ReportGenerator:
        """Get or create report generator."""
        if self._report_generator is None:
            report_config = ReportConfig(
                output_dir=self.config.output_dir,
                include_screenshots=self.config.include_screenshots,
                embed_images=self.config.embed_images_in_html,
                copy_screenshots=self.config.copy_screenshots,
                template=self.config.report_template,
            )
            self._report_generator = ReportGenerator(report_config)
        return self._report_generator

    def _extract_audio(self) -> Path:
        """Extract audio from video for transcription."""
        audio_path = self.temp_dir / f"{self.session_id}_audio.wav"

        self._emit_progress(
            PipelineStage.EXTRACTING_AUDIO,
            0,
            "Extracting audio from video..."
        )

        success = Transcriber.extract_audio_for_transcription(
            video_path=self.config.video_path,
            output_path=audio_path,
            sample_rate=16000,
            channels=1
        )

        if not success or not audio_path.exists():
            raise RuntimeError("Failed to extract audio from video")

        self._emit_progress(
            PipelineStage.EXTRACTING_AUDIO,
            100,
            f"Audio extracted: {audio_path.name}"
        )
        return audio_path

    def _transcribe(self, audio_path: Path) -> TranscriptionResult:
        """Transcribe audio to text."""
        transcriber = self._get_transcriber()

        self._emit_progress(
            PipelineStage.TRANSCRIBING,
            0,
            f"Transcribing with {self.config.whisper_model} model..."
        )

        result = transcriber.transcribe_file(
            audio_path=audio_path,
            chunk_duration=self.config.chunk_duration,
            overlap=5.0
        )

        # Save transcript JSON
        transcript_path = self.config.output_dir / f"{self.session_id}_transcript.json"
        Transcriber.save_transcript(result, transcript_path)

        self._emit_progress(
            PipelineStage.TRANSCRIBING,
            100,
            f"Transcription complete: {len(result.segments)} segments"
        )
        return result

    def _extract_frames(self) -> List[FrameInfo]:
        """Extract frames from video."""
        frame_extractor = self._get_frame_extractor()
        frames_dir = self.config.output_dir / "frames"

        self._emit_progress(
            PipelineStage.EXTRACTING_FRAMES,
            0,
            "Extracting frames from video..."
        )

        frames = frame_extractor.extract_frames(
            video_path=self.config.video_path,
            output_dir=frames_dir
        )

        # Create contact sheet
        contact_sheet_path = self.config.output_dir / f"{self.session_id}_contact_sheet.jpg"
        frame_extractor.create_contact_sheet(
            frames=frames,
            frames_dir=frames_dir,
            output_path=contact_sheet_path,
            columns=5,
            rows=5,
            thumb_width=160
        )

        # Save frames index
        frames_index_path = self.config.output_dir / f"{self.session_id}_frames.json"
        FrameExtractor.save_frames_index(frames, frames_index_path)

        self._emit_progress(
            PipelineStage.EXTRACTING_FRAMES,
            100,
            f"Extracted {len(frames)} frames"
        )
        return frames

    def _summarize(
        self,
        transcript: TranscriptionResult,
        frames: List[FrameInfo]
    ) -> SummaryResult:
        """Generate AI summary from transcript and frames."""
        summarizer = self._get_llm_summarizer()

        self._emit_progress(
            PipelineStage.SUMMARIZING,
            0,
            f"Generating summary with {self.config.ollama_model}..."
        )

        summary = summarizer.summarize(
            transcript=transcript,
            frames=frames
        )

        # Set meeting date from video file modification time or current time
        try:
            stat = self.config.video_path.stat()
            summary.meeting_date = datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d')
        except Exception:
            summary.meeting_date = datetime.now().strftime('%Y-%m-%d')

        # Save summary JSON
        summary_path = self.config.output_dir / f"{self.session_id}_summary.json"
        LLMSummarizer.save_summary(summary, summary_path)

        self._emit_progress(
            PipelineStage.SUMMARIZING,
            100,
            f"Summary generated: {len(summary.topics)} topics, {len(summary.action_items)} action items"
        )
        return summary

    def _generate_reports(
        self,
        summary: SummaryResult,
        frames: List[FrameInfo]
    ) -> Dict[str, Path]:
        """Generate all report formats."""
        report_generator = self._get_report_generator()
        frames_dir = self.config.output_dir / "frames" if self.config.include_screenshots else None

        self._emit_progress(
            PipelineStage.GENERATING_REPORTS,
            0,
            "Generating reports..."
        )

        def report_progress(percent: int, message: str):
            self._emit_progress(PipelineStage.GENERATING_REPORTS, percent, message)

        paths = report_generator.generate_all(
            summary=summary,
            frames_dir=frames_dir,
            progress_callback=report_progress
        )

        self._emit_progress(
            PipelineStage.GENERATING_REPORTS,
            100,
            f"Reports generated: {', '.join(paths.keys())}"
        )
        return paths

    def run(self) -> PipelineResult:
        """
        Execute the complete summarization pipeline.

        Returns:
            PipelineResult with all outputs
        """
        logger.info(f"Starting summarization pipeline: {self.session_id}")
        stage_start = time.time()

        try:
            # Stage 1: Extract audio
            stage_start = time.time()
            audio_path = self._extract_audio()
            self._result.stage_durations["extract_audio"] = time.time() - stage_start

            # Stage 2: Transcribe
            stage_start = time.time()
            transcription = self._transcribe(audio_path)
            self._result.transcription = transcription
            self._result.stage_durations["transcribe"] = time.time() - stage_start

            # Stage 3: Extract frames
            stage_start = time.time()
            frames = self._extract_frames()
            self._result.frames = frames
            self._result.stage_durations["extract_frames"] = time.time() - stage_start

            # Stage 4: Summarize
            stage_start = time.time()
            summary = self._summarize(transcription, frames)
            self._result.summary = summary
            self._result.stage_durations["summarize"] = time.time() - stage_start

            # Stage 5: Generate reports
            stage_start = time.time()
            report_paths = self._generate_reports(summary, frames)
            self._result.report_paths = report_paths
            self._result.stage_durations["generate_reports"] = time.time() - stage_start

            # Cleanup temp files
            if not self.config.keep_temp_files and audio_path.exists():
                audio_path.unlink()

            # Finalize
            self._result.end_time = time.time()
            self._result.total_duration = self._result.end_time - self._result.start_time
            self._result.success = True
            self._result.stage = PipelineStage.COMPLETED

            self._emit_progress(
                PipelineStage.COMPLETED,
                100,
                f"Pipeline completed in {self._result.total_duration:.1f}s"
            )

            # Save pipeline result
            result_path = self.config.output_dir / f"{self.session_id}_pipeline.json"
            with open(result_path, 'w', encoding='utf-8') as f:
                json.dump(self._result.to_dict(), f, indent=2)

            logger.info(f"Pipeline completed successfully in {self._result.total_duration:.1f}s")
            return self._result

        except Exception as e:
            logger.error(f"Pipeline failed: {e}", exc_info=True)
            self._result.end_time = time.time()
            self._result.total_duration = self._result.end_time - self._result.start_time
            self._result.success = False
            self._result.error = str(e)
            self._result.stage = PipelineStage.ERROR

            self._emit_progress(
                PipelineStage.ERROR,
                0,
                f"Pipeline failed: {e}"
            )

            # Save error result
            result_path = self.config.output_dir / f"{self.session_id}_pipeline.json"
            with open(result_path, 'w', encoding='utf-8') as f:
                json.dump(self._result.to_dict(), f, indent=2)

            return self._result

    @classmethod
    def run_simple(
        cls,
        video_path: Path,
        output_dir: Path,
        **kwargs
    ) -> PipelineResult:
        """
        Simple one-shot pipeline execution.

        Args:
            video_path: Path to video file
            output_dir: Output directory
            **kwargs: Additional PipelineConfig options

        Returns:
            PipelineResult
        """
        config = PipelineConfig(
            video_path=video_path,
            output_dir=output_dir,
            **kwargs
        )
        pipeline = cls(config)
        return pipeline.run()

    @staticmethod
    def load_result(result_path: Path) -> PipelineResult:
        """Load pipeline result from JSON file."""
        with open(result_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        result = PipelineResult(
            success=data["success"],
            session_id=data["session_id"],
            video_path=Path(data["video_path"]),
            output_dir=Path(data["output_dir"]),
            start_time=data["start_time"],
            end_time=data.get("end_time"),
            total_duration=data.get("total_duration", 0),
            stage_durations=data.get("stage_durations", {}),
            error=data.get("error"),
            stage=PipelineStage(data.get("stage", "idle")),
        )
        return result


def create_pipeline_from_config(config_path: Path) -> SummarizationPipeline:
    """
    Create pipeline from YAML configuration file.

    Args:
        config_path: Path to YAML config file

    Returns:
        Configured SummarizationPipeline
    """
    import yaml

    with open(config_path, 'r', encoding='utf-8') as f:
        config_data = yaml.safe_load(f)

    # Convert paths
    if "video_path" in config_data:
        config_data["video_path"] = Path(config_data["video_path"])
    if "output_dir" in config_data:
        config_data["output_dir"] = Path(config_data["output_dir"])

    config = PipelineConfig(**config_data)
    return SummarizationPipeline(config)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage: python -m meet_recorder.summarizer.pipeline <video_path> <output_dir> [options]")
        print("Options:")
        print("  --model MODEL       Whisper model (tiny, base, small, medium, large-v3)")
        print("  --llm-model MODEL   Ollama model (default: llama3.2)")
        print("  --interval SEC      Frame interval in seconds (default: 30)")
        print("  --no-frames         Skip frame extraction")
        print("  --no-reports        Skip report generation")
        sys.exit(1)

    video_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])

    # Parse options
    options = {}
    args = sys.argv[3:]
    i = 0
    while i < len(args):
        if args[i] == "--model":
            options["whisper_model"] = args[i + 1]
            i += 2
        elif args[i] == "--llm-model":
            options["ollama_model"] = args[i + 1]
            i += 2
        elif args[i] == "--interval":
            options["frame_interval"] = int(args[i + 1])
            i += 2
        elif args[i] == "--no-frames":
            options["frame_interval"] = 999999  # Effectively disable
            i += 1
        elif args[i] == "--no-reports":
            options["include_screenshots"] = False
            i += 1
        else:
            i += 1

    def progress(stage, percent, msg):
        print(f"[{stage.value}] {percent:.0f}% - {msg}")

    result = SummarizationPipeline.run_simple(
        video_path=video_path,
        output_dir=output_dir,
        progress_callback=progress,
        **options
    )

    if result.success:
        print(f"\n✅ Success! Reports in: {result.output_dir}")
        for fmt, path in result.report_paths.items():
            print(f"  {fmt}: {path}")
        sys.exit(0)
    else:
        print(f"\n❌ Failed: {result.error}")
        sys.exit(1)