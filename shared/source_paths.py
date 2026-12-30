"""Consistent repository-relative filtering and test-file classification."""
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

LANGUAGE_BY_EXTENSION = {".py": "Python", ".java": "Java", ".cpp": "C++", ".cc": "C++", ".cxx": "C++", ".hpp": "C++", ".h": "C++", ".hh": "C++"}
EXCLUDED_DIRECTORIES = frozenset({".git", ".venv", "venv", "__pycache__", "target", "build", "generated", "vendor", "third_party", "node_modules", "dist"})


def repo_path(value):
    value = str(value).replace("\\", "/")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or PureWindowsPath(value).drive or ".." in path.parts:
        raise ValueError("Expected a safe repository-relative path")
    return path.as_posix()


def should_exclude_path(value):
    try:
        return bool({part.lower() for part in PurePosixPath(repo_path(value)).parts} & EXCLUDED_DIRECTORIES)
    except ValueError:
        return True


def is_supported_source_path(value):
    return not should_exclude_path(value) and PurePosixPath(str(value).replace("\\", "/")).suffix.lower() in LANGUAGE_BY_EXTENSION


def safe_source_file(root, relative_path):
    root = Path(root).resolve()
    relative_path = repo_path(relative_path)
    candidate = root / relative_path
    # Do not follow file or directory symlinks when scanning untrusted repositories.
    if any(part.is_symlink() for part in [candidate, *candidate.parents] if part != root and root in part.parents):
        raise ValueError("Symlinked source paths are excluded")
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Source path escapes repository")
    return resolved


def test_file_reason(value):
    parts = str(value).replace("\\", "/").lower().split("/")
    for part in parts[:-1]:
        if part in {"test", "tests", "__tests__", "spec", "specs", "testing"}:
            return f"Path contains a common test folder: {part}"
    filename = parts[-1]
    patterns = [r"(^|[_\-.])test[_\-.]", r"[_\-.](test|spec)\.", r"(test|spec)\.(py|java|cpp|cc|cxx|h|hpp)$", r"test(case)?\.(py|cpp|cc|cxx|h|hpp)$", r".+tests\.(py|cpp|cc|cxx|h|hpp)$"]
    if any(re.search(pattern, filename) for pattern in patterns):
        return "Filename matches a common test-file naming pattern"
    return ""
