"""
Report generation for meeting summaries - Markdown, HTML, and JSON output.
"""
import json
import logging
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import base64

from .llm_summarizer import SummaryResult, SummaryTopic, ActionItem, Participant

logger = logging.getLogger(__name__)


@dataclass
class ReportConfig:
    """Configuration for report generation."""
    output_dir: Path
    include_screenshots: bool = True
    embed_images: bool = False  # Base64 embed in HTML
    copy_screenshots: bool = True
    template: str = "default"  # default, minimal, detailed

    def __post_init__(self):
        self.output_dir = Path(self.output_dir)


class ReportGenerator:
    """Generate reports from meeting summaries."""

    def __init__(self, config: Optional[ReportConfig] = None):
        self.config = config or ReportConfig(output_dir=Path("./reports"))

    def generate_all(
        self,
        summary: SummaryResult,
        frames_dir: Optional[Path] = None,
        progress_callback: Optional[callable] = None
    ) -> Dict[str, Path]:
        """
        Generate all report formats.

        Returns:
            Dict with paths to generated files
        """
        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        base_name = f"summary_{summary.meeting_date.replace('-', '')}"
        paths = {}

        if progress_callback:
            progress_callback(20, "Generating JSON report...")
        paths['json'] = self.generate_json(summary, base_name)

        if progress_callback:
            progress_callback(50, "Generating Markdown report...")
        paths['markdown'] = self.generate_markdown(summary, frames_dir, base_name)

        if progress_callback:
            progress_callback(80, "Generating HTML report...")
        paths['html'] = self.generate_html(summary, frames_dir, base_name)

        if progress_callback:
            progress_callback(100, "Reports generated")

        return paths

    def generate_json(self, summary: SummaryResult, base_name: str) -> Path:
        """Generate JSON report."""
        output_path = self.config.output_dir / f"{base_name}.json"
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(summary.to_json())
        logger.info(f"JSON report saved to {output_path}")
        return output_path

    def generate_markdown(
        self,
        summary: SummaryResult,
        frames_dir: Optional[Path] = None,
        base_name: str = "summary"
    ) -> Path:
        """Generate Markdown report with screenshot references."""
        output_path = self.config.output_dir / f"{base_name}.md"

        # Copy screenshots if needed
        screenshot_map = {}
        if self.config.include_screenshots and frames_dir:
            screenshot_map = self._copy_screenshots(summary, frames_dir)

        lines = []
        lines.append(f"# Meeting Summary: {summary.meeting_date}")
        lines.append("")
        lines.append(f"**Date:** {summary.meeting_date}")
        lines.append(f"**Duration:** {format_duration(summary.meeting_duration)}")
        lines.append("")

        # Table of Contents
        lines.append("## Table of Contents")
        lines.append("1. [Executive Summary](#executive-summary)")
        if summary.topics:
            lines.append("2. [Topics](#topics)")
        if summary.action_items:
            lines.append("3. [Action Items](#action-items)")
        if summary.participants:
            lines.append("4. [Participants](#participants)")
        if summary.screenshots:
            lines.append("5. [Screenshots](#screenshots)")
        lines.append("")

        # Executive Summary
        lines.append("## Executive Summary")
        lines.append("")
        lines.append(summary.executive_summary)
        lines.append("")

        # Topics
        if summary.topics:
            lines.append("## Topics")
            lines.append("")
            for i, topic in enumerate(summary.topics, 1):
                lines.append(f"### {i}. {topic.title}")
                lines.append("")
                lines.append(f"**Time:** {format_timestamp(topic.start_time)} - {format_timestamp(topic.end_time)}")
                lines.append(f"**Duration:** {format_duration(topic.end_time - topic.start_time)}")
                lines.append("")

                if topic.key_points:
                    lines.append("**Key Points:**")
                    for point in topic.key_points:
                        lines.append(f"- {point}")
                    lines.append("")

                if topic.screenshots:
                    lines.append("**Screenshots:**")
                    for sc in topic.screenshots:
                        rel_path = screenshot_map.get(sc, sc)
                        lines.append(f"- ![{sc}]({rel_path})")
                    lines.append("")

                if topic.notable_quotes:
                    lines.append("**Notable Quotes:**")
                    for quote in topic.notable_quotes:
                        speaker = quote.get('speaker', 'Unknown')
                        text = quote.get('text', '')
                        lines.append(f"> **{speaker}**: {text}")
                    lines.append("")

        # Action Items
        if summary.action_items:
            lines.append("## Action Items")
            lines.append("")
            for item in summary.action_items:
                status = "✓" if item.completed else "☐"
                assignee = f" (@{item.assignee})" if item.assignee else ""
                ts = f" [{format_timestamp(item.timestamp)}]" if item.timestamp else ""
                lines.append(f"- {status} {item.text}{assignee}{ts}")
            lines.append("")

        # Participants
        if summary.participants:
            lines.append("## Participants")
            lines.append("")
            lines.append("| Name | Role | Speaking Time |")
            lines.append("|------|------|---------------|")
            for p in summary.participants:
                role = p.role or "Participant"
                time_str = format_duration(p.speaking_time)
                lines.append(f"| {p.name} | {role} | {time_str} |")
            lines.append("")

        # Screenshots
        if summary.screenshots:
            lines.append("## Screenshots")
            lines.append("")
            for sc in summary.screenshots:
                filename = sc.get('filename', 'unknown.jpg')
                rel_path = screenshot_map.get(filename, filename)
                desc = sc.get('description', '')
                ts = sc.get('timestamp', 0)
                lines.append(f"### {filename}")
                lines.append(f"**Time:** {format_timestamp(ts)}")
                lines.append(f"**Description:** {desc}")
                lines.append(f"![{filename}]({rel_path})")
                lines.append("")

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

        logger.info(f"Markdown report saved to {output_path}")
        return output_path

    def generate_html(
        self,
        summary: SummaryResult,
        frames_dir: Optional[Path] = None,
        base_name: str = "summary"
    ) -> Path:
        """Generate interactive HTML report."""
        output_path = self.config.output_dir / f"{base_name}.html"

        # Copy screenshots if needed
        screenshot_map = {}
        if self.config.include_screenshots and frames_dir:
            screenshot_map = self._copy_screenshots(summary, frames_dir)

        # Prepare screenshot data for embedding
        screenshot_data = {}
        if self.config.embed_images and frames_dir:
            for sc in summary.screenshots:
                filename = sc.get('filename', '')
                if filename:
                    src = frames_dir / filename
                    if src.exists():
                        with open(src, 'rb') as f:
                            b64 = base64.b64encode(f.read()).decode()
                            screenshot_data[filename] = f"data:image/jpeg;base64,{b64}"

        html = self._build_html(summary, screenshot_map, screenshot_data)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)

        logger.info(f"HTML report saved to {output_path}")
        return output_path

    def _copy_screenshots(
        self,
        summary: SummaryResult,
        frames_dir: Path
    ) -> Dict[str, str]:
        """Copy referenced screenshots to report directory."""
        screenshots_dir = self.config.output_dir / "screenshots"
        screenshots_dir.mkdir(exist_ok=True)

        screenshot_map = {}
        for sc in summary.screenshots:
            filename = sc.get('filename', '')
            if not filename:
                continue
            src = frames_dir / filename
            if src.exists():
                dst = screenshots_dir / filename
                if not dst.exists():
                    shutil.copy2(src, dst)
                screenshot_map[filename] = f"screenshots/{filename}"
            else:
                screenshot_map[filename] = filename

        return screenshot_map

    def _build_html(
        self,
        summary: SummaryResult,
        screenshot_map: Dict[str, str],
        screenshot_data: Dict[str, str]
    ) -> str:
        """Build HTML report with embedded styles and scripts."""

        def get_img_src(filename: str) -> str:
            if filename in screenshot_data:
                return screenshot_data[filename]
            return screenshot_map.get(filename, filename)

        html_parts = [
            "<!DOCTYPE html>",
            "<html lang='en'>",
            "<head>",
            "<meta charset='UTF-8'>",
            "<meta name='viewport' content='width=device-width, initial-scale=1.0'>",
            f"<title>Meeting Summary: {summary.meeting_date}</title>",
            self._get_html_styles(),
            "</head>",
            "<body>",
            "<div class='container'>",
            self._build_header(summary),
            self._build_toc(summary),
            self._build_executive_summary(summary),
            self._build_topics(summary, get_img_src),
            self._build_action_items(summary),
            self._build_participants(summary),
            self._build_screenshots(summary, get_img_src),
            "</div>",
            self._get_html_scripts(),
            "</body>",
            "</html>"
        ]

        return '\n'.join(html_parts)

    def _get_html_styles(self) -> str:
        return """
<style>
    * { box-sizing: border-box; }
    body {
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        line-height: 1.6;
        color: #333;
        background: #fafafa;
        margin: 0;
        padding: 20px;
    }
    .container {
        max-width: 900px;
        margin: 0 auto;
        background: white;
        padding: 40px;
        border-radius: 8px;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
    }
    h1 { color: #1a1a2e; border-bottom: 3px solid #4a90d9; padding-bottom: 10px; }
    h2 { color: #2c3e50; border-bottom: 1px solid #eee; padding-bottom: 5px; margin-top: 40px; }
    h3 { color: #34495e; margin-top: 30px; }
    h4 { color: #4a90d9; }

    .meta { color: #666; font-size: 0.9em; margin-bottom: 20px; }
    .meta span { margin-right: 20px; }

    .toc {
        background: #f8f9fa;
        padding: 20px;
        border-radius: 6px;
        margin: 20px 0;
    }
    .toc ul { list-style: none; padding-left: 0; }
    .toc li { margin: 8px 0; }
    .toc a { color: #4a90d9; text-decoration: none; }
    .toc a:hover { text-decoration: underline; }

    .topic {
        border-left: 4px solid #4a90d9;
        padding-left: 20px;
        margin: 30px 0;
    }
    .topic-header { display: flex; gap: 15px; flex-wrap: wrap; margin-bottom: 10px; }
    .badge {
        background: #4a90d9;
        color: white;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.8em;
    }

    .screenshot {
        max-width: 100%;
        height: auto;
        border: 1px solid #ddd;
        border-radius: 4px;
        margin: 10px 0;
        cursor: pointer;
        transition: transform 0.2s;
    }
    .screenshot:hover { transform: scale(1.02); }
    .screenshot-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
        gap: 15px;
        margin: 20px 0;
    }
    .screenshot-item { text-align: center; }
    .screenshot-item img { max-width: 100%; }
    .screenshot-item p { font-size: 0.85em; color: #666; margin: 5px 0; }

    .quote {
        border-left: 3px solid #4a90d9;
        padding-left: 15px;
        margin: 15px 0;
        font-style: italic;
        color: #555;
    }
    .quote-speaker { font-weight: bold; color: #2c3e50; }

    .action-item {
        display: flex;
        align-items: flex-start;
        gap: 10px;
        padding: 10px;
        background: #f8f9fa;
        border-radius: 4px;
        margin: 10px 0;
    }

    table { width: 100%; border-collapse: collapse; margin: 20px 0; }
    th, td { padding: 12px; text-align: left; border-bottom: 1px solid #eee; }
    th { background: #f8f9fa; font-weight: 600; }

    .lightbox {
        display: none;
        position: fixed;
        top: 0; left: 0;
        width: 100%; height: 100%;
        background: rgba(0,0,0,0.9);
        z-index: 1000;
        justify-content: center;
        align-items: center;
    }
    .lightbox.active { display: flex; }
    .lightbox img { max-width: 90%; max-height: 90%; }
    .lightbox-close {
        position: absolute;
        top: 20px; right: 30px;
        color: white;
        font-size: 40px;
        cursor: pointer;
    }
</style>
"""

    def _get_html_scripts(self) -> str:
        return """
<script>
    // Lightbox for screenshots
    const lightbox = document.createElement('div');
    lightbox.className = 'lightbox';
    lightbox.innerHTML = '<span class="lightbox-close">&times;</span><img src="">';
    document.body.appendChild(lightbox);

    const lbImg = lightbox.querySelector('img');
    const lbClose = lightbox.querySelector('.lightbox-close');

    document.querySelectorAll('.screenshot, .screenshot-item img').forEach(img => {
        img.addEventListener('click', () => {
            lbImg.src = img.src;
            lightbox.classList.add('active');
        });
    });

    lbClose.addEventListener('click', () => lightbox.classList.remove('active'));
    lightbox.addEventListener('click', (e) => {
        if (e.target === lightbox) lightbox.classList.remove('active');
    });

    // Keyboard navigation
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') lightbox.classList.remove('active');
    });
</script>
"""

    def _build_header(self, summary: SummaryResult) -> str:
        return f"""
<header>
    <h1>Meeting Summary: {summary.meeting_date}</h1>
    <div class='meta'>
        <span>📅 Date: {summary.meeting_date}</span>
        <span>⏱️ Duration: {format_duration(summary.meeting_duration)}</span>
    </div>
</header>
"""

    def _build_toc(self, summary: SummaryResult) -> str:
        items = [
            ("#executive-summary", "Executive Summary"),
        ]
        if summary.topics:
            items.append(("#topics", f"Topics ({len(summary.topics)})"))
        if summary.action_items:
            items.append(("#action-items", f"Action Items ({len(summary.action_items)})"))
        if summary.participants:
            items.append(("#participants", f"Participants ({len(summary.participants)})"))
        if summary.screenshots:
            items.append(("#screenshots", f"Screenshots ({len(summary.screenshots)})"))

        toc_items = ''.join(f"<li><a href='{href}'>{label}</a></li>" for href, label in items)
        return f"""
<nav class='toc'>
    <h2>Table of Contents</h2>
    <ul>{toc_items}</ul>
</nav>
"""

    def _build_executive_summary(self, summary: SummaryResult) -> str:
        return f"""
<section id='executive-summary'>
    <h2>Executive Summary</h2>
    <div>{summary.executive_summary.replace(chr(10), '<br>')}</div>
</section>
"""

    def _build_topics(self, summary: SummaryResult, get_img_src) -> str:
        if not summary.topics:
            return ""

        topics_html = []
        for i, topic in enumerate(summary.topics, 1):
            time_range = f"{format_timestamp(topic.start_time)} - {format_timestamp(topic.end_time)}"
            duration = format_duration(topic.end_time - topic.start_time)

            # Screenshots
            screenshots_html = ""
            if topic.screenshots:
                screenshots_html = "<div class='screenshot-grid'>"
                for sc in topic.screenshots:
                    src = get_img_src(sc)
                    screenshots_html += f"""
                    <div class='screenshot-item'>
                        <img src='{src}' alt='{sc}' class='screenshot' loading='lazy'>
                        <p>{sc}</p>
                    </div>
                    """
                screenshots_html += "</div>"

            # Quotes
            quotes_html = ""
            if topic.notable_quotes:
                quotes_html = "<div class='quotes'>"
                for quote in topic.notable_quotes:
                    speaker = quote.get('speaker', 'Unknown')
                    text = quote.get('text', '')
                    quotes_html += f"""
                    <div class='quote'>
                        <span class='quote-speaker'>{speaker}</span>: {text}
                    </div>
                    """
                quotes_html += "</div>"

            # Key points
            points_html = ""
            if topic.key_points:
                points_html = "<ul>" + ''.join(f"<li>{p}</li>" for p in topic.key_points) + "</ul>"

            topics_html.append(f"""
            <section class='topic' id='topic-{i}'>
                <h3>{i}. {topic.title}</h3>
                <div class='topic-header'>
                    <span>⏱️ {time_range} ({duration})</span>
                </div>
                {points_html}
                {screenshots_html}
                {quotes_html}
            </section>
            """)

        return f"""
<section id='topics'>
    <h2>Topics ({len(summary.topics)})</h2>
    {''.join(topics_html)}
</section>
"""

    def _build_action_items(self, summary: SummaryResult) -> str:
        if not summary.action_items:
            return ""

        items_html = []
        for item in summary.action_items:
            status = "✅" if item.completed else "☐"
            assignee = f"<span class='assignee'>@{item.assignee}</span>" if item.assignee else ""
            ts = f"<span class='timestamp'>[{format_timestamp(item.timestamp)}]</span>" if item.timestamp else ""

            items_html.append(f"""
            <div class='action-item'>
                <span>{status}</span>
                <div>
                    <div>{item.text}</div>
                    <div style='font-size:0.85em;color:#666;'>{assignee} {ts}</div>
                </div>
            </div>
            """)

        return f"""
<section id='action-items'>
    <h2>Action Items ({len(summary.action_items)})</h2>
    {''.join(items_html)}
</section>
"""

    def _build_participants(self, summary: SummaryResult) -> str:
        if not summary.participants:
            return ""

        rows = ''.join(
            f"<tr><td>{p.name}</td><td>{p.role or 'Participant'}</td>"
            f"<td>{format_duration(p.speaking_time)}</td></tr>"
            for p in summary.participants
        )

        return f"""
<section id='participants'>
    <h2>Participants ({len(summary.participants)})</h2>
    <table>
        <thead><tr><th>Name</th><th>Role</th><th>Speaking Time</th></tr></thead>
        <tbody>{rows}</tbody>
    </table>
</section>
"""

    def _build_screenshots(self, summary: SummaryResult, get_img_src) -> str:
        if not summary.screenshots:
            return ""

        shots_html = []
        for sc in summary.screenshots:
            filename = sc.get('filename', '')
            if not filename:
                continue
            src = get_img_src(filename)
            desc = sc.get('description', '')
            ts = sc.get('timestamp', 0)
            shots_html.append(f"""
            <div class='screenshot-item'>
                <img src='{src}' alt='{filename}' class='screenshot' loading='lazy'>
                <p><strong>{filename}</strong></p>
                <p class='timestamp'>{format_timestamp(ts)}</p>
                <p>{desc}</p>
            </div>
            """)

        return f"""
<section id='screenshots'>
    <h2>Screenshots ({len(summary.screenshots)})</h2>
    <div class='screenshot-grid'>
        {''.join(shots_html)}
    </div>
</section>
"""


def format_duration(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def format_timestamp(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


if __name__ == "__main__":
    # Test with a sample summary
    from .llm_summarizer import SummaryResult, SummaryTopic, ActionItem, Participant

    test_summary = SummaryResult(
        meeting_date="2024-01-15",
        meeting_duration=3600,
        executive_summary="This was a math class covering quadratic equations.",
        topics=[
            SummaryTopic(
                title="Quadratic Equations Introduction",
                start_time=0,
                end_time=600,
                key_points=["Definition of quadratic equations", "Standard form ax²+bx+c=0"],
                screenshots=["frame_000000.jpg"],
                notable_quotes=[{"speaker": "Teacher", "text": "Today we learn quadratics"}]
            )
        ],
        action_items=[
            ActionItem(text="Complete exercises 1-10", assignee="Students", timestamp=3500)
        ],
        participants=[
            Participant(name="Teacher", speaking_time=2400, role="presenter"),
            Participant(name="Students", speaking_time=1200)
        ],
        screenshots=[
            {"filename": "frame_000000.jpg", "timestamp": 0, "description": "Title slide"}
        ]
    )

    config = ReportConfig(output_dir=Path("./test_reports"))
    generator = ReportGenerator(config)
    paths = generator.generate_all(test_summary)
    print("Generated:", paths)