"""
Builds the candidate Profile used to drive job searches and scoring:
  - roles / locations: read from input/search_profile.txt (user-edited)
  - skills / experience_years: from the same file if provided, else
    auto-detected from the resume in input/

See input/search_profile.txt.example for the expected format.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import resume_parser

_LEADING_NUMBER_PATTERN = re.compile(r"(\d+(?:\.\d+)?)")

INPUT_DIR = Path(__file__).resolve().parent / "input"
PROFILE_FILE = INPUT_DIR / "search_profile.txt"


@dataclass
class Profile:
    roles: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    experience_years: float = 0.0
    resume_text: str = ""
    resume_path: str = ""

    @property
    def wants_remote(self) -> bool:
        return any(loc.strip().lower() in ("remote", "work from home", "wfh") for loc in self.locations)


def _parse_profile_file(path: Path) -> dict[str, str]:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Copy input/search_profile.txt.example to "
            "input/search_profile.txt and fill it in."
        )
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        values[key.strip().lower()] = value.strip()
    return values


def _split_csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _parse_experience_years(value: str) -> float | None:
    """Accepts plain numbers ('7') as well as loose phrasing ('7+ Years', '7+', '7 yrs')."""
    try:
        return float(value)
    except ValueError:
        pass
    match = _LEADING_NUMBER_PATTERN.search(value)
    if match:
        return float(match.group(1))
    return None


def load_profile() -> Profile:
    values = _parse_profile_file(PROFILE_FILE)

    roles = _split_csv(values.get("roles", ""))
    if not roles:
        raise ValueError(
            f"No roles found in {PROFILE_FILE}. Add a line like: "
            "roles: Java Developer, Backend Engineer"
        )
    locations = _split_csv(values.get("locations", ""))

    manual_skills = _split_csv(values.get("skills", ""))
    manual_experience = values.get("experience_years", "").strip()

    resume_text = ""
    resume_path = ""
    detected_skills: list[str] = []
    detected_experience = 0.0

    resume_file = resume_parser.find_resume_file(INPUT_DIR)
    if resume_file:
        resume_path = str(resume_file)
        resume_text = resume_parser.extract_text(resume_file)
        detected_skills = resume_parser.detect_skills(resume_text)
        detected_experience = resume_parser.estimate_experience_years(resume_text)
    elif not manual_skills:
        print(
            "[profile] No resume found in input/ and no 'skills:' line set — "
            "skill matching will rely on role keywords only."
        )

    skills = manual_skills or detected_skills
    if manual_experience:
        parsed = _parse_experience_years(manual_experience)
        if parsed is not None:
            experience_years = parsed
        else:
            print(
                f"[profile] Could not understand experience_years: '{manual_experience}' "
                "(use a plain number like '7') — falling back to auto-detection from your resume."
            )
            experience_years = detected_experience
    else:
        experience_years = detected_experience

    profile = Profile(
        roles=roles,
        locations=locations,
        skills=skills,
        experience_years=experience_years,
        resume_text=resume_text,
        resume_path=resume_path,
    )

    print(f"[profile] Roles: {', '.join(profile.roles)}")
    print(f"[profile] Locations: {', '.join(profile.locations) or '(any)'}")
    print(f"[profile] Skills ({len(profile.skills)}): {', '.join(profile.skills[:15])}{' ...' if len(profile.skills) > 15 else ''}")
    print(f"[profile] Experience: {profile.experience_years:g} years")
    if profile.resume_path:
        print(f"[profile] Resume: {profile.resume_path}")

    return profile
