from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class RuleStat:
    id: str
    description: str
    replacements: int = 0


@dataclass
class FileStat:
    path: str
    changed: bool
    replacements_by_rule: dict[str, int] = field(default_factory=dict)
    error: str | None = None


@dataclass
class Rule:
    id: str
    description: str
    apply: Callable[[str], tuple[str, int]]


@dataclass
class MediaReference:
    note_path: Path
    line: int
    raw: str
    target: str


@dataclass
class RunConfig:
    language: str = "ru"
    check_media: bool = True
    check_markup: bool = True
    fix_markup: bool = True
