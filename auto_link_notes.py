from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


REPORTS_DIR = Path("reports")

GENERIC_TERMS = {
    "json",
    "map",
    "filter",
    "reduce",
    "sort",
    "введение",
    "заключение",
    "html",
    "css",
    "js",
}

PROTECTED_RE = re.compile(
    r"(\[\[[^\]]+\]\]|\[[^\]]+\]\([^)]+\)|`[^`\n]+`|https?://\S+)",
    re.IGNORECASE,
)
FENCE_RE = re.compile(r"^\s*```")


@dataclass(frozen=True)
class Note:
    path: Path
    rel: Path
    area: str
    stem: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Candidate:
    alias: str
    target: str
    regex: re.Pattern[str]


def detect_root(cli_path: str | None) -> Path:
    if cli_path:
        root = Path(cli_path).expanduser().resolve()
        if root.exists() and root.is_dir():
            return root
        raise SystemExit(f"Directory not found: {root}")

    cwd = Path.cwd().resolve()
    direct_candidates = [
        cwd / "data/main/03-Ресурсы",
        cwd / "data/03-Ресурсы",
        cwd / "03-Ресурсы",
        cwd / "data/main",
        cwd / "data",
    ]
    for candidate in direct_candidates:
        if candidate.exists() and candidate.is_dir() and any(candidate.rglob("*.md")):
            if candidate.name == "03-Ресурсы":
                return candidate
            nested = candidate / "03-Ресурсы"
            if nested.exists() and nested.is_dir() and any(nested.rglob("*.md")):
                return nested
            return candidate

    found = sorted(p for p in cwd.rglob("03-Ресурсы") if p.is_dir())
    for candidate in found:
        if any(candidate.rglob("*.md")):
            return candidate.resolve()

    raise SystemExit("Unable to detect notes root. Use --path.")


def normalize_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def alias_variants(stem: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    raw = [stem, re.sub(r"^\d+[\.\)]\s*", "", stem).strip()]
    for item in raw:
        alias = normalize_spaces(item)
        key = alias.casefold()
        if not alias or key in seen:
            continue
        seen.add(key)
        out.append(alias)
    return out


def discover_notes(root: Path) -> list[Note]:
    notes: list[Note] = []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if not rel.parts:
            continue
        area = rel.parts[0]
        stem = path.stem
        notes.append(
            Note(
                path=path,
                rel=rel,
                area=area,
                stem=stem,
                aliases=tuple(alias_variants(stem)),
            )
        )
    return notes


def build_stem_area_index(notes: list[Note]) -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for note in notes:
        key = note.stem.casefold()
        index.setdefault(key, set()).add(note.area)
    return index


def build_path_area_index(notes: list[Note]) -> dict[str, str]:
    index: dict[str, str] = {}
    for note in notes:
        rel_no_ext = str(note.rel.with_suffix("")).replace("\\", "/")
        index[rel_no_ext.casefold()] = note.area
    return index


def resolve_link_target_area(
    raw_target: str,
    areas: set[str],
    path_area_index: dict[str, str],
    stem_area_index: dict[str, set[str]],
) -> str | None:
    target = raw_target.strip()
    if not target:
        return None

    if "/" in target:
        first = target.split("/", 1)[0].strip()
        if first in areas:
            return first
        path_area = path_area_index.get(target.casefold())
        if path_area:
            return path_area

    stem_key = Path(target).name.casefold()
    stem_areas = stem_area_index.get(stem_key, set())
    if len(stem_areas) == 1:
        return next(iter(stem_areas))

    return None


def infer_area_relations(
    notes: list[Note],
    areas: set[str],
    stem_area_index: dict[str, set[str]],
    path_area_index: dict[str, str],
) -> dict[tuple[str, str], int]:
    counts: dict[tuple[str, str], int] = {}
    link_re = re.compile(r"\[\[([^\]]+)\]\]")

    for note in notes:
        text = note.path.read_text(encoding="utf-8", errors="ignore")
        for match in link_re.finditer(text):
            raw = match.group(1).split("|", 1)[0].strip()
            target_area = resolve_link_target_area(raw, areas, path_area_index, stem_area_index)
            if not target_area:
                continue
            key = (note.area, target_area)
            counts[key] = counts.get(key, 0) + 1

    return counts


def build_area_rules(
    areas: set[str],
    relation_counts: dict[tuple[str, str], int],
    min_cross_links: int = 2,
) -> dict[str, set[str]]:
    rules: dict[str, set[str]] = {area: {area} for area in areas}
    for (src, dst), count in relation_counts.items():
        if src == dst:
            continue
        if count >= min_cross_links:
            rules.setdefault(src, {src}).add(dst)
    return rules


def make_target(note: Note, stem_counts: dict[str, int]) -> str:
    if stem_counts.get(note.stem.casefold(), 0) == 1:
        return note.stem
    return str(note.rel.with_suffix("")).replace("\\", "/")


def compile_alias_regex(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias)
    if re.fullmatch(r"[\wА-Яа-яЁё0-9\s\-\+\.]+", alias):
        return re.compile(rf"(?<![\wА-Яа-яЁё])({escaped})(?![\wА-Яа-яЁё])", re.IGNORECASE)
    return re.compile(rf"({escaped})", re.IGNORECASE)


def build_candidates(
    source: Note,
    notes: list[Note],
    stem_counts: dict[str, int],
    area_rules: dict[str, set[str]],
) -> list[Candidate]:
    allowed = area_rules.get(source.area, {source.area})
    out: list[Candidate] = []
    seen: set[tuple[str, str]] = set()
    for target_note in notes:
        if target_note.path == source.path:
            continue
        if target_note.area not in allowed:
            continue
        target = make_target(target_note, stem_counts)
        for alias in target_note.aliases:
            alias_n = normalize_spaces(alias)
            key = alias_n.casefold()
            if len(alias_n) < 4 or key in GENERIC_TERMS:
                continue
            dedup_key = (key, target)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            out.append(Candidate(alias=alias_n, target=target, regex=compile_alias_regex(alias_n)))
    out.sort(key=lambda c: len(c.alias), reverse=True)
    return out


def existing_link_targets(text: str) -> set[str]:
    out: set[str] = set()
    for match in re.finditer(r"\[\[([^\]]+)\]\]", text):
        raw = match.group(1).split("|", 1)[0].strip()
        if raw:
            out.add(raw.casefold())
    return out


def replace_unprotected(
    segment: str,
    candidates: list[Candidate],
    known_targets: set[str],
    budget: int,
) -> tuple[str, int, set[str]]:
    if budget <= 0 or not segment.strip():
        return segment, 0, set()

    text = segment
    added = 0
    new_targets: set[str] = set()

    for cand in candidates:
        if added >= budget:
            break
        target_key = cand.target.casefold()
        if target_key in known_targets or target_key in new_targets:
            continue
        text_new, changed = cand.regex.subn(f"[[{cand.target}]]", text, count=1)
        if changed:
            text = text_new
            added += 1
            new_targets.add(target_key)
    return text, added, new_targets


def link_text(text: str, candidates: list[Candidate], max_links: int) -> tuple[str, int]:
    known = existing_link_targets(text)
    out_lines: list[str] = []
    in_fence = False
    added_total = 0

    for line in text.splitlines(keepends=True):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence or added_total >= max_links:
            out_lines.append(line)
            continue

        parts: list[str] = []
        cursor = 0
        line_added = 0
        line_targets: set[str] = set()

        for m in PROTECTED_RE.finditer(line):
            if m.start() > cursor:
                chunk, added, targets = replace_unprotected(
                    line[cursor : m.start()],
                    candidates,
                    known,
                    max_links - added_total - line_added,
                )
                parts.append(chunk)
                line_added += added
                line_targets.update(targets)
            parts.append(m.group(0))
            cursor = m.end()

        if cursor < len(line):
            chunk, added, targets = replace_unprotected(
                line[cursor:],
                candidates,
                known,
                max_links - added_total - line_added,
            )
            parts.append(chunk)
            line_added += added
            line_targets.update(targets)

        known.update(line_targets)
        added_total += line_added
        out_lines.append("".join(parts))

    return "".join(out_lines), added_total


def run(root: Path, dry_run: bool, max_links_per_file: int) -> dict[str, object]:
    notes = discover_notes(root)
    areas = {n.area for n in notes}
    stem_area_index = build_stem_area_index(notes)
    path_area_index = build_path_area_index(notes)
    relation_counts = infer_area_relations(notes, areas, stem_area_index, path_area_index)
    area_rules = build_area_rules(areas, relation_counts=relation_counts, min_cross_links=2)
    stem_counts: dict[str, int] = {}
    for n in notes:
        key = n.stem.casefold()
        stem_counts[key] = stem_counts.get(key, 0) + 1

    changed_files = 0
    links_added = 0
    per_file: list[dict[str, object]] = []

    for note in notes:
        source = note.path.read_text(encoding="utf-8", errors="ignore")
        candidates = build_candidates(note, notes, stem_counts, area_rules=area_rules)
        updated, added = link_text(source, candidates, max_links_per_file)
        if added > 0 and updated != source:
            changed_files += 1
            links_added += added
            if not dry_run:
                note.path.write_text(updated, encoding="utf-8")
            per_file.append({"file": str(note.rel), "area": note.area, "links_added": added})

    return {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "root": str(root),
        "dry_run": dry_run,
        "max_links_per_file": max_links_per_file,
        "notes_total": len(notes),
        "areas_total": len(areas),
        "area_relations_inferred": [
            {"source": src, "target": dst, "count": count}
            for (src, dst), count in sorted(
                relation_counts.items(),
                key=lambda item: (-item[1], item[0][0], item[0][1]),
            )
        ],
        "area_rules": {k: sorted(v) for k, v in sorted(area_rules.items())},
        "files_changed": changed_files,
        "links_added_total": links_added,
        "files": per_file,
    }


def save_report(report: dict[str, object]) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = REPORTS_DIR / f"linking_report_{ts}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create logical Obsidian links between notes.")
    parser.add_argument("--path", type=str, default=None, help="Root notes directory (auto-detected by default).")
    parser.add_argument("--dry-run", action="store_true", help="Analyze only, do not write files.")
    parser.add_argument("--max-links-per-file", type=int, default=6, help="Max added links per file.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = detect_root(args.path)

    report = run(root=root, dry_run=args.dry_run, max_links_per_file=max(1, args.max_links_per_file))
    report_path = save_report(report)

    print(f"Notes total: {report['notes_total']}")
    print(f"Areas total: {report['areas_total']}")
    print(f"Files changed: {report['files_changed']}")
    print(f"Links added: {report['links_added_total']}")
    print(f"Report saved: {report_path}")


if __name__ == "__main__":
    main()
