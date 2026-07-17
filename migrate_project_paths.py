#!/usr/bin/env python3
"""
Convert hard-coded C:\\AI_PDF_Analyzer paths into portable paths based on
the location of each Python file.

Default behavior is a dry run.

Usage:
    python migrate_project_paths.py
    python migrate_project_paths.py --apply
"""

from __future__ import annotations

import argparse
import ast
import re
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parent
OLD_ROOT = r"C:\AI_PDF_Analyzer"

EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".idea",
    ".vscode",
}

PYTHON_PATH_PATTERN = re.compile(
    r"""Path\(\s*r?["']C:\\AI_PDF_Analyzer(?P<suffix>(?:\\[^"']*)?)["']\s*\)"""
)

STRING_PATH_PATTERN = re.compile(
    r"""r?["']C:\\AI_PDF_Analyzer(?P<suffix>(?:\\[^"']*)?)["']"""
)


def is_excluded(path: Path) -> bool:
    """Return True when a file is inside an excluded directory."""
    try:
        relative = path.relative_to(REPOSITORY_ROOT)
    except ValueError:
        return True

    return any(part in EXCLUDED_DIRECTORIES for part in relative.parts)


def root_expression_for_file(path: Path) -> str:
    """
    Build the expression that resolves from the current file back to the
    repository root.

    Root file:
        Path(__file__).resolve().parent

    scripts/example.py:
        Path(__file__).resolve().parent.parent
    """
    relative_parent = path.parent.relative_to(REPOSITORY_ROOT)
    directory_depth = len(relative_parent.parts)

    expression = "Path(__file__).resolve()"
    expression += ".parent" * (directory_depth + 1)

    return expression


def suffix_expression(root_expression: str, suffix: str) -> str:
    """Append Windows path components using pathlib's / operator."""
    if not suffix:
        return root_expression

    components = [
        component
        for component in suffix.lstrip("\\").split("\\")
        if component
    ]

    expression = root_expression

    for component in components:
        escaped = component.replace("\\", "\\\\").replace('"', '\\"')
        expression += f' / "{escaped}"'

    return expression


def ensure_path_import(source: str) -> str:
    """Add `from pathlib import Path` when the updated file needs it."""
    if "Path(" not in source:
        return source

    if re.search(r"^\s*from\s+pathlib\s+import\s+.*\bPath\b", source, re.MULTILINE):
        return source

    lines = source.splitlines(keepends=True)
    insertion_line = 0

    if lines and lines[0].startswith("#!"):
        insertion_line = 1

    if (
        insertion_line < len(lines)
        and re.match(r"#.*coding[:=]\s*[-\w.]+", lines[insertion_line])
    ):
        insertion_line += 1

    try:
        tree = ast.parse(source)

        if (
            tree.body
            and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant)
            and isinstance(tree.body[0].value.value, str)
        ):
            insertion_line = max(
                insertion_line,
                getattr(tree.body[0], "end_lineno", tree.body[0].lineno),
            )
    except SyntaxError:
        pass

    lines.insert(insertion_line, "from pathlib import Path\n")

    return "".join(lines)


def migrate_python_source(path: Path, source: str) -> tuple[str, int]:
    """Replace hard-coded project paths in one Python file."""
    root_expression = root_expression_for_file(path)
    replacements = 0

    def replace_path_object(match: re.Match[str]) -> str:
        nonlocal replacements
        replacements += 1

        suffix = match.group("suffix") or ""
        return suffix_expression(root_expression, suffix)

    updated = PYTHON_PATH_PATTERN.sub(replace_path_object, source)

    def replace_string_path(match: re.Match[str]) -> str:
        nonlocal replacements
        replacements += 1

        suffix = match.group("suffix") or ""
        expression = suffix_expression(root_expression, suffix)

        # Preserve string behavior for code using os.path, glob, subprocess, etc.
        return f"str({expression})"

    updated = STRING_PATH_PATTERN.sub(replace_string_path, updated)

    if replacements:
        updated = ensure_path_import(updated)

    return updated, replacements


def migrate_batch_source(source: str) -> tuple[str, int]:
    """Make the launcher run from the directory containing the batch file."""
    patterns = [
        "cd /d C:\\AI_PDF_Analyzer",
        'cd /d "C:\\AI_PDF_Analyzer"',
    ]

    updated = source
    replacements = 0

    for old_value in patterns:
        if old_value in updated:
            updated = updated.replace(old_value, 'cd /d "%~dp0"')
            replacements += 1

    return updated, replacements


def collect_files() -> list[Path]:
    """Collect files that may contain executable hard-coded paths."""
    files: list[Path] = []

    for path in REPOSITORY_ROOT.rglob("*.py"):
        if not is_excluded(path) and path.name != Path(__file__).name:
            files.append(path)

    launcher = REPOSITORY_ROOT / "run_alpha_app.bat"

    if launcher.exists():
        files.append(launcher)

    return sorted(files)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert hard-coded project paths to portable paths."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the proposed changes. Without this flag, no files are modified.",
    )
    args = parser.parse_args()

    changed_files = 0
    total_replacements = 0

    print("=" * 88)
    print("Portable Path Migration")
    print("=" * 88)
    print(f"Repository: {REPOSITORY_ROOT}")
    print(f"Mode:       {'APPLY' if args.apply else 'DRY RUN'}")
    print()

    for path in collect_files():
        try:
            original = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"SKIPPED non-UTF-8 file: {path.relative_to(REPOSITORY_ROOT)}")
            continue

        if path.suffix.lower() == ".py":
            updated, replacements = migrate_python_source(path, original)
        elif path.suffix.lower() == ".bat":
            updated, replacements = migrate_batch_source(original)
        else:
            continue

        if not replacements or updated == original:
            continue

        relative_path = path.relative_to(REPOSITORY_ROOT)
        changed_files += 1
        total_replacements += replacements

        action = "UPDATED" if args.apply else "WOULD UPDATE"
        print(f"{action}: {relative_path} ({replacements} replacement(s))")

        if args.apply:
            path.write_text(updated, encoding="utf-8", newline="")

    print()
    print("-" * 88)
    print(f"Files affected:       {changed_files}")
    print(f"Path replacements:    {total_replacements}")

    if args.apply:
        print("Changes were written.")
    else:
        print("No files were changed.")
        print("Run again with --apply after reviewing this list.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())