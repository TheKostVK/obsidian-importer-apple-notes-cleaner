from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cleaner.i18n import (
    DEFAULT_RULES_FILE,
    available_languages,
    language_name,
    resolve_language,
    tr,
)
from cleaner.models import RunConfig
from cleaner.processor import print_summary, process_directory, save_stats


def choose_target_dir(cli_path: str | None) -> Path:
    if cli_path:
        target = Path(cli_path).expanduser().resolve()
        if not target.exists() or not target.is_dir():
            raise ValueError(f"Folder not found: {target}")
        return target

    default = (Path.cwd() / "data").resolve()
    user_input = input(f"Target folder (Enter = {default}): ").strip()
    if not user_input:
        return default

    target = Path(user_input).expanduser().resolve()
    if not target.exists() or not target.is_dir():
        raise ValueError(f"Folder not found: {target}")
    return target


def _ask_yes_no(prompt: str, default_yes: bool = True) -> bool:
    raw = input(prompt).strip().lower()
    if raw == "":
        return default_yes
    return raw in {"y", "yes", "д", "да", "1"}


def _prompt_menu(default_target: Path, default_rules: Path) -> tuple[Path, Path, RunConfig]:
    languages = available_languages()
    default_language = resolve_language("ru")
    if default_language not in languages and languages:
        default_language = languages[0]
    default_index = (languages.index(default_language) + 1) if languages else 1

    print("=== Language / Язык ===")
    print(tr(default_language, "menu_ai_notice"))
    for idx, code in enumerate(languages, start=1):
        print(f"{idx}) {language_name(code)} [{code}]")
    lang_choice = input(tr(default_language, "menu_lang", default_index=default_index)).strip()
    if lang_choice.isdigit():
        selected_index = int(lang_choice) - 1
        if 0 <= selected_index < len(languages):
            language = languages[selected_index]
        else:
            language = default_language
    else:
        language = resolve_language(lang_choice or default_language)

    print(tr(language, "menu_title"))
    setup_mode = input(tr(language, "menu_setup_mode")).strip().lower()
    configure = setup_mode in {"c", "с"}

    if not configure:
        return default_target, default_rules, RunConfig(
            language=language,
            check_media=True,
            check_markup=True,
            fix_markup=True,
        )

    target_input = input(tr(language, "menu_path", default=default_target)).strip()
    target = Path(target_input).expanduser().resolve() if target_input else default_target

    rules_input = input(tr(language, "menu_rules", default_rules=default_rules)).strip()
    rules_path = Path(rules_input).expanduser().resolve() if rules_input else default_rules

    check_media = _ask_yes_no(tr(language, "menu_media"), default_yes=True)
    check_markup = _ask_yes_no(tr(language, "menu_markup"), default_yes=True)

    fix_markup = False
    if check_markup:
        fix_markup = _ask_yes_no(tr(language, "menu_fix"), default_yes=True)

    return target, rules_path, RunConfig(
        language=language,
        check_media=check_media,
        check_markup=check_markup,
        fix_markup=fix_markup,
    )


def parse_args() -> argparse.Namespace:
    languages_hint = ", ".join(available_languages())
    parser = argparse.ArgumentParser(
        description="Cleanup markdown after importing Apple Notes to Obsidian."
    )
    parser.add_argument(
        "--path",
        type=str,
        default=None,
        help="Target folder. If omitted, path can be selected in menu.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze only. Do not write changes.",
    )
    parser.add_argument(
        "--rules",
        type=str,
        default=None,
        help=f"Rules JSON path. Default: {DEFAULT_RULES_FILE} near script.",
    )
    parser.add_argument(
        "--lang",
        type=str,
        default="ru",
        help=f"Interface language code (loaded from locales/*.json). Available: {languages_hint}",
    )
    parser.add_argument(
        "--menu",
        action="store_true",
        help="Force interactive run menu.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    default_target = (Path.cwd() / "data").resolve()
    default_rules = Path(__file__).resolve().parent / DEFAULT_RULES_FILE

    run_cfg = RunConfig(
        language=resolve_language(args.lang),
        check_media=True,
        check_markup=True,
        fix_markup=not args.dry_run,
    )

    use_menu = args.menu or len(sys.argv) == 1
    if use_menu:
        target, rules_path, menu_cfg = _prompt_menu(default_target, default_rules)
        run_cfg = menu_cfg
    else:
        try:
            target = choose_target_dir(args.path)
        except ValueError as exc:
            print(tr(run_cfg.language, "err_dir", path=str(exc)))
            return
        rules_path = Path(args.rules).expanduser().resolve() if args.rules else default_rules

    if not target.exists() or not target.is_dir():
        print(tr(run_cfg.language, "err_dir", path=str(target)))
        return

    if args.dry_run:
        run_cfg.fix_markup = False

    stats = process_directory(
        target_dir=target,
        rules_path=rules_path,
        dry_run=args.dry_run,
        run_config=run_cfg,
    )
    print_summary(stats, language=run_cfg.language)
    stats_path = save_stats(stats, script_file=__file__)
    print(f"\n{tr(run_cfg.language, 'stats_saved', value=stats_path)}")


if __name__ == "__main__":
    main()
