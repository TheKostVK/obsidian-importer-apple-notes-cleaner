from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

from cleaner.models import Rule
from cleaner.i18n import DEFAULT_RULES_FILE

FENCE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)


def split_fenced(text: str) -> list[tuple[bool, str]]:
    chunks: list[tuple[bool, str]] = []
    last = 0
    for match in FENCE_RE.finditer(text):
        if match.start() > last:
            chunks.append((False, text[last : match.start()]))
        chunks.append((True, match.group(0)))
        last = match.end()
    if last < len(text):
        chunks.append((False, text[last:]))
    return chunks


def apply_outside_fenced(
    text: str, transformer: Callable[[str], tuple[str, int]]
) -> tuple[str, int]:
    parts = split_fenced(text)
    total = 0
    output: list[str] = []
    for is_fenced, chunk in parts:
        if is_fenced:
            output.append(chunk)
            continue
        updated, changed = transformer(chunk)
        total += changed
        output.append(updated)
    return "".join(output), total


def _parse_flags(flags: str) -> int:
    parsed = 0
    if "i" in flags:
        parsed |= re.IGNORECASE
    if "m" in flags:
        parsed |= re.MULTILINE
    if "s" in flags:
        parsed |= re.DOTALL
    return parsed


def _apply_with_scope(
    text: str, outside_fenced: bool, transformer: Callable[[str], tuple[str, int]]
) -> tuple[str, int]:
    if outside_fenced:
        return apply_outside_fenced(text, transformer)
    return transformer(text)


def _build_regex_replace_rule(rule_cfg: dict[str, Any]) -> Callable[[str], tuple[str, int]]:
    pattern = str(rule_cfg["pattern"])
    replacement = str(rule_cfg.get("replacement", ""))
    regex = re.compile(pattern, _parse_flags(str(rule_cfg.get("flags", ""))))
    repeat_until_stable = bool(rule_cfg.get("repeat_until_stable", False))
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))

    def transformer(chunk: str) -> tuple[str, int]:
        if not repeat_until_stable:
            return regex.subn(replacement, chunk)
        total = 0
        current = chunk
        while True:
            current, changed = regex.subn(replacement, current)
            total += changed
            if changed == 0:
                break
        return current, total

    return lambda text: _apply_with_scope(text, outside_fenced, transformer)


def _build_unwrap_rule(rule_cfg: dict[str, Any]) -> Callable[[str], tuple[str, int]]:
    tags = rule_cfg.get("tags", ["span", "p"])
    contains_any = [str(x).lower() for x in rule_cfg.get("contains_any", [])]
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))
    repeat_until_stable = bool(rule_cfg.get("repeat_until_stable", True))

    tags_pattern = "|".join(re.escape(str(tag)) for tag in tags)
    wrapper_re = re.compile(
        rf"<(?P<tag>{tags_pattern})\b(?P<attrs>[^>]*)>(?P<content>[\s\S]*?)</(?P=tag)>",
        re.IGNORECASE,
    )

    def one_pass(chunk: str) -> tuple[str, int]:
        out: list[str] = []
        cursor = 0
        changed = 0
        for match in wrapper_re.finditer(chunk):
            out.append(chunk[cursor : match.start()])
            attrs = (match.group("attrs") or "").lower()
            if any(token in attrs for token in contains_any):
                out.append(match.group("content"))
                changed += 1
            else:
                out.append(match.group(0))
            cursor = match.end()
        out.append(chunk[cursor:])
        return "".join(out), changed

    def transformer(chunk: str) -> tuple[str, int]:
        if not repeat_until_stable:
            return one_pass(chunk)
        total = 0
        current = chunk
        while True:
            current, changed = one_pass(current)
            total += changed
            if changed == 0:
                break
        return current, total

    return lambda text: _apply_with_scope(text, outside_fenced, transformer)


def _build_links_rule(rule_cfg: dict[str, Any]) -> Callable[[str], tuple[str, int]]:
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))
    link_re = re.compile(
        r"<a\s+[^>]*href=\"(?P<href>[^\"]+)\"[^>]*>(?P<label>[\s\S]*?)</a>",
        re.IGNORECASE,
    )

    def to_md(match: re.Match[str]) -> str:
        href = match.group("href").strip()
        label = re.sub(r"<[^>]+>", "", match.group("label")).strip()
        if not label:
            label = href
        return f"[{label}]({href})"

    return lambda text: _apply_with_scope(text, outside_fenced, lambda c: link_re.subn(to_md, c))


def _build_remove_unicode_rule(rule_cfg: dict[str, Any]) -> Callable[[str], tuple[str, int]]:
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))
    chars = [str(x) for x in rule_cfg.get("chars", ["\u2800", "\u200B", "\u200C", "\u200D", "\uFEFF"])]
    pattern = "[" + "".join(re.escape(ch) for ch in chars) + "]"
    regex = re.compile(pattern)
    return lambda text: _apply_with_scope(text, outside_fenced, lambda c: regex.subn("", c))


def _build_span_style_to_inline_code_rule(
    rule_cfg: dict[str, Any]
) -> Callable[[str], tuple[str, int]]:
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))
    style_contains = [str(x).lower() for x in rule_cfg.get("style_contains", [])]
    repeat_until_stable = bool(rule_cfg.get("repeat_until_stable", True))

    span_re = re.compile(
        r"<span\s+[^>]*style=\"(?P<style>[^\"]*)\"[^>]*>(?P<content>[\s\S]*?)</span>",
        re.IGNORECASE,
    )

    def wrap_inline_code(content: str) -> str:
        max_run = 0
        for run in re.findall(r"`+", content):
            if len(run) > max_run:
                max_run = len(run)
        delimiter = "`" * (max_run + 1 if max_run else 1)
        return f"{delimiter}{content}{delimiter}"

    def one_pass(chunk: str) -> tuple[str, int]:
        out: list[str] = []
        cursor = 0
        changed = 0
        for match in span_re.finditer(chunk):
            out.append(chunk[cursor : match.start()])
            style = (match.group("style") or "").lower()
            content = match.group("content")
            if style_contains and any(token in style for token in style_contains):
                out.append(wrap_inline_code(content))
                changed += 1
            else:
                out.append(match.group(0))
            cursor = match.end()
        out.append(chunk[cursor:])
        return "".join(out), changed

    def transformer(chunk: str) -> tuple[str, int]:
        if not repeat_until_stable:
            return one_pass(chunk)
        total = 0
        current = chunk
        while True:
            current, changed = one_pass(current)
            total += changed
            if changed == 0:
                break
        return current, total

    return lambda text: _apply_with_scope(text, outside_fenced, transformer)


def _build_bold_line_to_h2_rule(rule_cfg: dict[str, Any]) -> Callable[[str], tuple[str, int]]:
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))
    require_plain_bold = bool(rule_cfg.get("require_plain_bold", True))

    def transformer(chunk: str) -> tuple[str, int]:
        lines = chunk.splitlines(keepends=True)
        out: list[str] = []
        changed = 0
        for line in lines:
            line_no_nl = line.rstrip("\r\n")
            suffix = line[len(line_no_nl) :]
            stripped = line_no_nl.strip()

            if stripped.startswith("## **") and stripped.endswith("**"):
                out.append(line)
                continue

            if require_plain_bold:
                m = re.match(r"^(\s*)\*\*(.+?)\*\*(\s*)$", line_no_nl)
                if m:
                    content = m.group(2)
                    if content.strip():
                        out.append(f"{m.group(1)}## **{content}**{m.group(3)}{suffix}")
                        changed += 1
                        continue

            out.append(line)
        return "".join(out), changed

    return lambda text: _apply_with_scope(text, outside_fenced, transformer)


def _build_wrap_code_rule(rule_cfg: dict[str, Any]) -> Callable[[str], tuple[str, int]]:
    outside_fenced = bool(rule_cfg.get("outside_fenced", True))
    min_block_lines = int(rule_cfg.get("min_block_lines", 2))

    html_line = re.compile(
        r"^\s*</?(audio|video|source|script|style|div|form|input|button|table|thead|tbody|tr|td|th|ul|ol|li|header|footer|main|nav|section|article|aside|iframe|canvas|meta|link|head|body|title|img)\b",
        re.IGNORECASE,
    )
    sql_line = re.compile(
        r"^\s*(SELECT|INSERT\s+INTO|UPDATE\b|DELETE\s+FROM|CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE|WITH)\b",
        re.IGNORECASE,
    )
    js_line = re.compile(
        r"^\s*(const|let|var|function|class|import|export|if\s*\(|for\s*\(|while\s*\(|document\.|window\.)"
    )
    css_line = re.compile(
        r"^\s*([.#]?[a-zA-Z_][\w-]*(\s*[>+~ ]\s*[.#]?[a-zA-Z_][\w-]*)*\s*\{|\s*[a-zA-Z-]+\s*:\s*[^;]+;)\s*$"
    )
    cli_line = re.compile(
        r"^\s*(npm|yarn|pnpm|pip|python|node|go|git|docker|kubectl|psql|mysql|sqlite3)\b"
    )

    def infer_language(lines: list[str]) -> str:
        joined = "\n".join(lines)
        if any(sql_line.match(line) for line in lines):
            return "sql"
        if any(css_line.match(line) for line in lines):
            return "css"
        if any(js_line.match(line) for line in lines):
            return "javascript"
        if any(html_line.match(line) for line in lines) or "<" in joined:
            return "html"
        if any(cli_line.match(line) for line in lines):
            return "bash"
        return ""

    def is_code_line(line: str) -> bool:
        if not line.strip():
            return False
        return bool(
            html_line.match(line)
            or sql_line.match(line)
            or js_line.match(line)
            or css_line.match(line)
            or cli_line.match(line)
        )

    def transformer(chunk: str) -> tuple[str, int]:
        lines = chunk.splitlines(keepends=True)
        out: list[str] = []
        idx = 0
        wrapped = 0

        while idx < len(lines):
            line = lines[idx]
            raw = line.rstrip("\n")
            if not is_code_line(raw):
                out.append(line)
                idx += 1
                continue

            block: list[str] = [raw]
            next_idx = idx + 1
            while next_idx < len(lines):
                candidate = lines[next_idx].rstrip("\n")
                if candidate.strip() == "":
                    break
                if is_code_line(candidate):
                    block.append(candidate)
                    next_idx += 1
                    continue
                break

            if len(block) >= min_block_lines:
                lang = infer_language(block)
                opening = f"```{lang}".rstrip() + "\n"
                out.append(opening)
                out.append("\n".join(block))
                out.append("\n```\n")
                wrapped += 1
                idx = next_idx
                continue

            out.append(line)
            idx += 1

        return "".join(out), wrapped

    return lambda text: _apply_with_scope(text, outside_fenced, transformer)


def _resolve_description(rule_cfg: dict[str, Any], language: str) -> str:
    fallback = str(rule_cfg.get("description", rule_cfg.get("type", "rule")))
    payload = rule_cfg.get("description_i18n")
    if not isinstance(payload, dict):
        return fallback

    normalized = (language or "").strip().lower()
    variants = [normalized]
    if "-" in normalized:
        variants.append(normalized.split("-", 1)[0])
    variants.extend(["en", "ru"])

    for key in variants:
        if key and key in payload:
            return str(payload[key])
    return fallback


def _rule_from_config(rule_cfg: dict[str, Any], language: str = "ru") -> Rule:
    rule_type = str(rule_cfg["type"])
    rule_id = str(rule_cfg["id"])
    description = _resolve_description(rule_cfg, language)

    if rule_type == "regex_replace":
        apply_fn = _build_regex_replace_rule(rule_cfg)
    elif rule_type == "unwrap_tag_if_opening_contains":
        apply_fn = _build_unwrap_rule(rule_cfg)
    elif rule_type == "html_links_to_markdown":
        apply_fn = _build_links_rule(rule_cfg)
    elif rule_type == "remove_unicode_chars":
        apply_fn = _build_remove_unicode_rule(rule_cfg)
    elif rule_type == "span_style_to_inline_code":
        apply_fn = _build_span_style_to_inline_code_rule(rule_cfg)
    elif rule_type == "bold_line_to_h2":
        apply_fn = _build_bold_line_to_h2_rule(rule_cfg)
    elif rule_type == "wrap_code_like_blocks":
        apply_fn = _build_wrap_code_rule(rule_cfg)
    else:
        raise ValueError(f"Неизвестный тип правила: {rule_type}")

    return Rule(id=rule_id, description=description, apply=apply_fn)


def _default_rules_config() -> dict[str, Any]:
    # Keep defaults aligned with cleanup_rules.json
    rules_path = Path(__file__).resolve().parent.parent / DEFAULT_RULES_FILE
    if rules_path.exists():
        return json.loads(rules_path.read_text(encoding="utf-8"))
    return {"version": 1, "description": "Default rules", "rules": []}


def ensure_rules_file(rules_path: Path) -> None:
    if rules_path.exists():
        return
    default_config = _default_rules_config()
    rules_path.write_text(
        json.dumps(default_config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_rules(rules_path: Path, language: str = "ru") -> tuple[list[Rule], list[str]]:
    ensure_rules_file(rules_path)
    raw = json.loads(rules_path.read_text(encoding="utf-8"))
    raw_rules = raw.get("rules", [])
    rules: list[Rule] = []
    warnings: list[str] = []

    for idx, item in enumerate(raw_rules, start=1):
        if not isinstance(item, dict):
            warnings.append(f"Пропущено правило #{idx}: объект некорректного типа.")
            continue
        if not item.get("enabled", True):
            continue
        try:
            rules.append(_rule_from_config(item, language=language))
        except Exception as exc:  # noqa: BLE001
            rule_id = item.get("id", f"#{idx}")
            warnings.append(f"Пропущено правило {rule_id}: {exc}")

    return rules, warnings
