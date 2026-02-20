# Obsidian Importer Apple Notes Cleaner

**Obsidian Importer Apple Notes Cleaner** is a Python tool that cleans Markdown after importing notes from **Apple Notes** via the **Obsidian Importer** plugin.

It removes Apple-specific HTML noise, fixes broken Markdown formatting, normalizes links/media references, and validates local image references.

## Why this project exists

After importing from Apple Notes, Markdown often contains:

- inline HTML wrappers like `<span style="...">`, `<p style="...">`
- broken formatting from migration
- HTML where Markdown syntax should be used
- invalid emphasis/heading artifacts
- inconsistent media links

This tool recursively processes `.md` files and:

- cleans imported HTML artifacts
- normalizes Markdown structure
- fixes/converts links and media references
- validates image file existence in common locations
- saves a detailed JSON report

## SEO Keywords

- obsidian importer apple notes cleanup
- apple notes to obsidian markdown fix
- remove span style from markdown python
- broken markdown after obsidian importer
- python markdown cleaner apple notes

## Features

- Interactive launch menu (multilingual, from `locales/*.json`)
- Configurable run modes:
  - markup check only (report)
  - markup fix mode
  - image existence validation
- Extensible rules via `cleanup_rules.json`
- Full console summary
- Auto-saved JSON report: `cleanup_stats_YYYYMMDD_HHMMSS.json`

## How it works

1. Finds all Markdown files recursively in a target folder
2. Applies cleanup rules pipeline
3. Validates image references in these locations:
   - note folder
   - target root folder
   - top-level folders inside target
   - fallback by filename index
4. Prints and saves full report

## Requirements

- Python 3.10+

```bash
python3 --version
```

## Quick Start

### Interactive menu

```bash
python3 main.py
```

Menu options:

- language (auto-detected from `locales/*.json`)
- target folder
- image validation toggle
- markup validation toggle
- markup fix toggle (or report-only)

### CLI mode

```bash
python3 main.py --path data --lang en
```

Dry-run (no file writes):

```bash
python3 main.py --path data --dry-run
```

## CLI Arguments

- `--path` target folder
- `--rules` custom rules JSON path
- `--lang` language code from `locales/*.json` (for example `en`, `ru`, `es`, `fr`)
- `--dry-run` analyze only, no write
- `--menu` force interactive menu

## Rules Config

Rules are stored in `cleanup_rules.json`.

You can:

- enable/disable rules (`enabled`)
- reorder rules
- add your own rules
- localize rule descriptions via `description_i18n` (e.g. `ru`, `en`)

Supported rule types:

- `regex_replace`
- `unwrap_tag_if_opening_contains`
- `html_links_to_markdown`
- `remove_unicode_chars`
- `span_style_to_inline_code`
- `bold_line_to_h2`
- `wrap_code_like_blocks`

## Example Transformations

- `<span style="font-family:.AppleSystemUIFontMonospaced-Regular;font-size:12pt;">src</span>`
  → `` `src` ``

- `**Auto rename tag**`
  → `## **Auto rename tag**`

- `[[00-03-design_1681463720 1.png]]`
  → `![[00-03-design_1681463720 1.png]]`

## Report Output

Each run creates a file like:

- `cleanup_stats_20260220_101648.json`

Report includes:

- file scan summary
- replacements per rule
- per-file results
- media validation summary
- missing media list (if any)

## Auto Linker

The project also includes `auto_link_notes.py` for automatic Obsidian wikilink creation between notes.

What it does:

- scans all `.md` notes in a detected root folder (or `--path`)
- infers area-to-area link rules from existing wiki links (no hardcoded keywords)
- keeps isolated domains isolated (for example, `GO -> GO` if cross-links are absent)
- adds new links only in safe text zones (not in fenced code blocks, inline code, URLs, existing links)
- writes a JSON report to `reports/linking_report_YYYYMMDD_HHMMSS.json`

Run:

```bash
python3 auto_link_notes.py --dry-run
python3 auto_link_notes.py
```

Options:

- `--path` root folder with notes (auto-detected by default)
- `--dry-run` analyze only
- `--max-links-per-file` limit new links per file (default: `6`)

## Russian (RU)

**Obsidian Importer Apple Notes Cleaner** — Python-инструмент для очистки Markdown после импорта заметок из **Apple Notes** через плагин **Obsidian Importer**.

Проект автоматически исправляет «мусорную» HTML-разметку и типичные артефакты переноса, чтобы заметки в Obsidian были читаемыми и консистентными.

### Для чего нужен проект

После импорта из Apple Notes в Markdown часто остаются:

- лишние теги `<span style="...">`, `<p style="...">`
- кривые переносы разметки
- HTML вместо markdown-стиля
- сломанные акценты и форматирование
- некорректные медиа-ссылки

Скрипт проходит по `.md` файлам и:

- удаляет лишнюю разметку
- нормализует markdown
- исправляет/конвертирует ссылки и медиа
- проверяет наличие файлов изображений
- сохраняет подробный JSON-отчёт

### Быстрый запуск

```bash
python3 main.py
```

или

```bash
python3 main.py --path data --lang ru
```

### Аргументы

- `--path` — путь к папке
- `--rules` — путь к JSON-файлу правил
- `--lang` — код языка из `locales/*.json` (например `ru`, `en`, `es`, `fr`)
- `--dry-run` — только анализ
- `--menu` — принудительно открыть меню

### Автолинкер заметок

В проекте есть `auto_link_notes.py` для автоматической расстановки Obsidian-ссылок между заметками.

Что делает:

- сканирует `.md` файлы в найденной папке заметок (или из `--path`)
- сам определяет правила связей между областями по уже существующим `[[...]]` ссылкам
- не использует словари ключевых слов
- добавляет ссылки только в «безопасный» текст (не в code block, inline code, URL и существующие ссылки)
- сохраняет отчёт в `reports/linking_report_YYYYMMDD_HHMMSS.json`

Запуск:

```bash
python3 auto_link_notes.py --dry-run
python3 auto_link_notes.py
```

Параметры:

- `--path` — корневая папка с заметками (по умолчанию автоопределение)
- `--dry-run` — только анализ
- `--max-links-per-file` — лимит новых ссылок на файл (по умолчанию `6`)