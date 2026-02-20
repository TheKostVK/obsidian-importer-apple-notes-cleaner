from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from cleaner.i18n import tr
from cleaner.media_validation import validate_media_links
from cleaner.models import FileStat, RuleStat, RunConfig
from cleaner.rules_engine import load_rules


def iter_markdown_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".md", ".markdown", ".mdown"}:
            yield path


def process_directory(
    target_dir: Path,
    rules_path: Path,
    dry_run: bool = False,
    run_config: RunConfig | None = None,
) -> dict[str, Any]:
    cfg = run_config or RunConfig()
    rules = []
    rule_warnings: list[str] = []
    if cfg.check_markup:
        rules, rule_warnings = load_rules(rules_path, language=cfg.language)
    rule_stats = {rule.id: RuleStat(id=rule.id, description=rule.description) for rule in rules}

    scanned_total = 0
    file_stats: list[FileStat] = []
    chars_before = 0
    chars_after = 0

    for file_path in iter_markdown_files(target_dir):
        scanned_total += 1
        relative = str(file_path.relative_to(target_dir))

        try:
            original = file_path.read_text(encoding="utf-8", errors="ignore")
            text = original
            per_file_replacements: dict[str, int] = {}

            if cfg.check_markup:
                for rule in rules:
                    text, changed = rule.apply(text)
                    if changed:
                        per_file_replacements[rule.id] = changed
                        rule_stats[rule.id].replacements += changed

            text = text.replace("\r\n", "\n")
            text = re.sub(r"[ \t]+\n", "\n", text)
            text = re.sub(r"\n{4,}", "\n\n\n", text)

            chars_before += len(original)
            chars_after += len(text)

            changed = text != original
            should_write = cfg.check_markup and cfg.fix_markup and not dry_run
            if changed and should_write:
                file_path.write_text(text, encoding="utf-8")

            file_stats.append(
                FileStat(
                    path=relative,
                    changed=changed,
                    replacements_by_rule=per_file_replacements,
                )
            )
        except Exception as exc:  # noqa: BLE001
            file_stats.append(FileStat(path=relative, changed=False, error=str(exc)))

    changed_count = sum(1 for stat in file_stats if stat.changed)
    failed_count = sum(1 for stat in file_stats if stat.error is not None)
    note_paths = [target_dir / stat.path for stat in file_stats if stat.error is None]
    media_stats: dict[str, Any] = {}
    if cfg.check_media:
        media_stats = validate_media_links(target_dir=target_dir, note_paths=note_paths)

    return {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "target_dir": str(target_dir),
        "rules_file": str(rules_path),
        "dry_run": dry_run,
        "run_config": {
            "language": cfg.language,
            "check_media": cfg.check_media,
            "check_markup": cfg.check_markup,
            "fix_markup": cfg.fix_markup,
        },
        "rule_warnings": rule_warnings,
        "files": {
            "markdown_scanned": scanned_total,
            "changed": changed_count,
            "unchanged": scanned_total - changed_count - failed_count,
            "failed": failed_count,
        },
        "size": {
            "chars_before": chars_before,
            "chars_after": chars_after,
            "delta": chars_after - chars_before,
        },
        "rules": [
            {
                "id": stat.id,
                "description": stat.description,
                "replacements": stat.replacements,
            }
            for stat in rule_stats.values()
        ],
        "file_results": [
            {
                "path": stat.path,
                "changed": stat.changed,
                "replacements_by_rule": stat.replacements_by_rule,
                "error": stat.error,
            }
            for stat in file_stats
        ],
        "media_validation": media_stats,
    }


def print_summary(stats: dict[str, Any], language: str = "ru") -> None:
    files = stats["files"]
    size = stats["size"]
    print(f"\n{tr(language, 'summary')}")
    print(tr(language, "folder", value=stats["target_dir"]))
    print(tr(language, "scanned", value=files["markdown_scanned"]))
    print(tr(language, "changed", value=files["changed"]))
    print(tr(language, "unchanged", value=files["unchanged"]))
    print(tr(language, "failed", value=files["failed"]))
    print(tr(language, "chars_before", value=size["chars_before"]))
    print(tr(language, "chars_after", value=size["chars_after"]))
    print(tr(language, "delta", value=size["delta"]))
    print(tr(language, "rules_file", value=stats["rules_file"]))

    if stats.get("rule_warnings"):
        print(f"\n{tr(language, 'warnings')}")
        for warning in stats["rule_warnings"]:
            print(f"- {warning}")

    print(f"\n{tr(language, 'rules_block')}")
    for rule in stats["rules"]:
        print(f"- {rule['id']}: {rule['replacements']}")

    media = stats.get("media_validation", {})
    if media:
        print(f"\n{tr(language, 'media_block')}")
        print(tr(language, "media_total", value=media.get("total_image_references", 0)))
        print(tr(language, "media_checked", value=media.get("local_references_checked", 0)))
        print(tr(language, "media_found", value=media.get("local_references_found", 0)))
        print(tr(language, "media_missing", value=media.get("local_references_missing", 0)))
        print(tr(language, "media_remote", value=media.get("remote_references_skipped", 0)))


def save_stats(stats: dict[str, Any], script_file: str) -> Path:
    script_dir = Path(script_file).resolve().parent
    reports_dir = script_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = reports_dir / f"cleanup_stats_{timestamp}.json"
    output.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
