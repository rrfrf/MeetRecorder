"""
Summarizer package - Transcription, frame extraction, and AI summarization.
"""
from .transcriber import (
    Transcriber,
    TranscriptionResult,
    TranscriptSegment,
    format_timestamp,
)
from .frame_extractor import (
    FrameExtractor,
    FrameInfo,
)
from .llm_summarizer import (
    LLMSummarizer,
    SummaryTopic,
    ActionItem,
    Participant,
    SummaryResult,
)
from .report_generator import (
    ReportGenerator,
    ReportConfig,
)
from .pipeline import (
    SummarizationPipeline,
    PipelineConfig,
    PipelineResult,
    PipelineStage,
    create_pipeline_from_config,
)

__all__ = [
    'Transcriber',
    'TranscriptionResult',
    'TranscriptSegment',
    'format_timestamp',
    'FrameExtractor',
    'FrameInfo',
    'LLMSummarizer',
    'SummaryTopic',
    'ActionItem',
    'Participant',
    'SummaryResult',
    'ReportGenerator',
    'ReportConfig',
    'SummarizationPipeline',
    'PipelineConfig',
    'PipelineResult',
    'PipelineStage',
    'create_pipeline_from_config',
]