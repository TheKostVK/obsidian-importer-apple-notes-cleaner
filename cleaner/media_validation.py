from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import unquote, urlparse

from cleaner.models import MediaReference
from cleaner.rules_engine import split_fenced

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".bmp",
    ".heic",
    ".tif",
    ".tiff",
    ".avif",
}


def iter_non_fenced_chunks_with_line(text: str) -> Iterable[tuple[int, str]]:
    line_no = 1
    for is_fenced, chunk in split_fenced(text):
        if is_fenced:
            line_no += chunk.count("\n")
            continue
        yield line_no, chunk
        line_no += chunk.count("\n")


def normalize_media_target(raw_target: str) -> str:
    target = raw_target.strip()
    if target.startswith("<") and target.endswith(">") and len(target) > 2:
        target = target[1:-1].strip()
    target = unquote(target)
    if "|" in target:
        target = target.split("|", 1)[0].strip()
    if "#" in target:
        target = target.split("#", 1)[0].strip()
    if "?" in target:
        target = target.split("?", 1)[0].strip()
    if target.startswith("./"):
        target = target[2:]
    target = target.replace("\\", "/")
    return target


def is_image_target(target: str) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    if parsed.scheme in {"http", "https", "file"}:
        path = parsed.path
    else:
        path = target
    return Path(path).suffix.lower() in IMAGE_EXTENSIONS


def extract_media_references(note_path: Path, text: str) -> list[MediaReference]:
    refs: list[MediaReference] = []
    wikilink_re = re.compile(r"!?\[\[([^\]\n]+)\]\]")
    md_link_re = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")

    for base_line, chunk in iter_non_fenced_chunks_with_line(text):
        for match in wikilink_re.finditer(chunk):
            target = normalize_media_target(match.group(1))
            if not is_image_target(target):
                continue
            refs.append(
                MediaReference(
                    note_path=note_path,
                    line=base_line + chunk.count("\n", 0, match.start()),
                    raw=match.group(0),
                    target=target,
                )
            )
        for match in md_link_re.finditer(chunk):
            target = normalize_media_target(match.group(1))
            if not is_image_target(target):
                continue
            refs.append(
                MediaReference(
                    note_path=note_path,
                    line=base_line + chunk.count("\n", 0, match.start()),
                    raw=match.group(0),
                    target=target,
                )
            )
    return refs


def build_file_index(target_dir: Path) -> tuple[dict[str, list[Path]], dict[str, list[Path]]]:
    by_name: dict[str, list[Path]] = {}
    by_rel_path: dict[str, list[Path]] = {}
    for file_path in target_dir.rglob("*"):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(target_dir).as_posix().lower()
        by_rel_path.setdefault(rel, []).append(file_path)
        by_name.setdefault(file_path.name.lower(), []).append(file_path)
    return by_name, by_rel_path


def resolve_media_reference(
    ref: MediaReference,
    target_dir: Path,
    top_level_dirs: list[Path],
    by_name: dict[str, list[Path]],
    by_rel_path: dict[str, list[Path]],
) -> Path | None:
    target = ref.target
    parsed = urlparse(target)

    if parsed.scheme == "file":
        file_uri_path = Path(unquote(parsed.path))
        if file_uri_path.exists():
            return file_uri_path
        return None

    if parsed.scheme in {"http", "https"}:
        return None

    note_dir = ref.note_path.parent
    raw_path = Path(target)
    base_name = raw_path.name

    candidates: list[Path] = []
    candidates.append((note_dir / raw_path).resolve())
    candidates.append((target_dir / raw_path).resolve())
    for top in top_level_dirs:
        candidates.append((top / raw_path).resolve())
    if base_name:
        candidates.append((note_dir / base_name).resolve())
        candidates.append((target_dir / base_name).resolve())
        for top in top_level_dirs:
            candidates.append((top / base_name).resolve())

    seen = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if candidate.exists():
            return candidate

    rel_key = target.replace("\\", "/").lower()
    if rel_key in by_rel_path and by_rel_path[rel_key]:
        return by_rel_path[rel_key][0]
    if base_name.lower() in by_name and by_name[base_name.lower()]:
        return by_name[base_name.lower()][0]
    return None


def validate_media_links(target_dir: Path, note_paths: list[Path]) -> dict[str, Any]:
    top_level_dirs = [p for p in target_dir.iterdir() if p.is_dir()]
    by_name, by_rel_path = build_file_index(target_dir)

    refs: list[MediaReference] = []
    for note_path in note_paths:
        try:
            text = note_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        refs.extend(extract_media_references(note_path, text))

    total = len(refs)
    checked = 0
    found = 0
    remote = 0
    missing: list[dict[str, Any]] = []

    for ref in refs:
        parsed = urlparse(ref.target)
        if parsed.scheme in {"http", "https"}:
            remote += 1
            continue
        checked += 1
        resolved = resolve_media_reference(
            ref=ref,
            target_dir=target_dir,
            top_level_dirs=top_level_dirs,
            by_name=by_name,
            by_rel_path=by_rel_path,
        )
        if resolved:
            found += 1
            continue
        missing.append(
            {
                "note_file": str(ref.note_path.relative_to(target_dir)),
                "line": ref.line,
                "raw_reference": ref.raw,
                "target": ref.target,
            }
        )

    return {
        "total_image_references": total,
        "remote_references_skipped": remote,
        "local_references_checked": checked,
        "local_references_found": found,
        "local_references_missing": len(missing),
        "missing_references": missing,
    }
