"""
Extract raw text, skills and approximate years of experience from a resume
file (PDF or DOCX). Used to auto-fill the candidate profile when the user
doesn't set `skills:` / `experience_years:` explicitly in their search
profile file.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from skills_catalog import SKILL_ALIASES, SKILLS_CATALOG

_MONTHS = (
    "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|"
    "january|february|march|april|may|june|july|august|september|october|november|december"
)

_EXPLICIT_EXPERIENCE_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s*(?:of)?\s*(?:professional\s+)?experience",
    re.I,
)

_DATE_RANGE_PATTERN = re.compile(
    rf"(?:({_MONTHS})[\s.,-]*)?(\d{{4}})\s*(?:-|–|—|to)\s*(?:({_MONTHS})[\s.,-]*)?(\d{{4}}|present|current|now)",
    re.I,
)


def find_resume_file(input_dir: Path) -> Path | None:
    """Find the resume.<ext> file in the input directory (must be named exactly 'resume')."""
    for ext in ("pdf", "docx", "doc", "txt"):
        match = input_dir / f"resume.{ext}"
        if match.exists():
            return match
    return None


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf_text(path)
    if suffix == ".docx":
        return _extract_docx_text(path)
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="ignore")
    raise ValueError(f"Unsupported resume format: {suffix} (use .pdf, .docx or .txt)")


def _extract_pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "pypdf is required to read PDF resumes. Install with: pip install pypdf"
        ) from exc

    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx_text(path: Path) -> str:
    try:
        import docx
    except ImportError as exc:
        raise RuntimeError(
            "python-docx is required to read DOCX resumes. Install with: pip install python-docx"
        ) from exc

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def detect_skills(text: str) -> list[str]:
    """Return catalog skills found in the resume text, preserving catalog order."""
    text_lower = text.lower()
    found: list[str] = []
    for skill in SKILLS_CATALOG:
        pattern = r"\b" + re.escape(skill.lower()) + r"\b"
        if re.search(pattern, text_lower):
            found.append(skill)
    for alias, label in SKILL_ALIASES.items():
        if alias in text_lower and label not in found:
            found.append(label)
    return found


def estimate_experience_years(text: str) -> float:
    """
    Best-effort estimate of total years of professional experience.
    1) Look for an explicit "X years of experience" statement.
    2) Otherwise, sum date ranges (e.g. "Jan 2021 - Present", "2019-2022")
       found in the resume, as a rough proxy for work history span.
    Returns 0.0 if nothing could be detected (treated as fresher/entry-level).
    """
    explicit = [float(m.group(1)) for m in _EXPLICIT_EXPERIENCE_PATTERN.finditer(text)]
    if explicit:
        return max(explicit)

    current_year = datetime.now().year
    spans: list[tuple[int, int]] = []
    for m in _DATE_RANGE_PATTERN.finditer(text):
        start_year = int(m.group(2))
        end_raw = m.group(4).lower()
        end_year = current_year if end_raw in ("present", "current", "now") else int(end_raw)
        if 1980 <= start_year <= current_year and start_year <= end_year <= current_year:
            spans.append((start_year, end_year))

    if not spans:
        return 0.0

    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    total_years = sum(end - start for start, end in merged)
    return float(min(total_years, 40))
