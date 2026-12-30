"""Corrected source measurements: Python AST/tokenize and Lizard for Java/C++.

Object-oriented metrics remain explicitly documented proxies. No source code is executed.
"""
import ast
import io
import os
from pathlib import Path
import re
import tokenize

import lizard
import pandas as pd

from shared.legacy_metrics import LegacyStaticExtractor
from shared.model_inputs import FEATURE_SCHEMA
from shared.source_paths import LANGUAGE_BY_EXTENSION, is_supported_source_path, repo_path, safe_source_file, should_exclude_path, test_file_reason

STATIC_FEATURES = ["nosi", "dit", "cbo", "rfc", "loc", "comparisonsQty", "returnQty", "wmc", "lcom", "totalMethods", "loopQty", "assignmentsQty", "maxNestedBlocks", "cyclomatic_complexity", "max_function_complexity"]
MAX_SOURCE_BYTES = 2 * 1024 * 1024


def python_metrics(code):
    tree = ast.parse(code)
    nodes = list(ast.walk(tree))
    functions = [n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n for n in nodes if isinstance(n, ast.ClassDef)]
    docstring_spans = []
    for node in [tree, *functions, *classes]:
        if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
            doc = node.body[0]
            docstring_spans.append((doc.lineno, doc.col_offset, doc.end_lineno, doc.end_col_offset))
    code_lines = set()
    depth = max_depth = 0
    for token in tokenize.generate_tokens(io.StringIO(code).readline):
        if token.type == tokenize.INDENT:
            depth += 1
            max_depth = max(max_depth, depth)
        elif token.type == tokenize.DEDENT:
            depth -= 1
        elif token.type not in {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.ENDMARKER, tokenize.ENCODING}:
            if not any((start, col) <= token.start and token.end <= (end, endcol) for start, col, end, endcol in docstring_spans):
                code_lines.update(range(token.start[0], token.end[0] + 1))

    def decision_count(node):
        count = 0
        for child in ast.iter_child_nodes(node):
            # Nested definitions have their own base complexity and are counted once.
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
                count += 1
            elif isinstance(child, ast.BoolOp):
                count += len(child.values) - 1
            elif isinstance(child, ast.comprehension):
                count += 1 + len(child.ifs)
            elif isinstance(child, ast.match_case):
                # A plain wildcard/default is not an additional decision.
                if not isinstance(child.pattern, ast.MatchAs) or child.pattern.pattern is not None:
                    count += 1
                if child.guard is not None:
                    count += 1
            count += decision_count(child)
        return count

    complexities = [1 + decision_count(ast.Module(body=function.body, type_ignores=[])) for function in functions]
    # Module/class executable decisions are separate from function bodies.
    outside = decision_count(tree) + sum(decision_count(cls) for cls in classes)
    total_complexity = sum(complexities) + outside
    if not functions and code_lines:
        total_complexity += 1
    field_names = {n.attr for n in nodes if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == "self"}
    class_names = {c.name for c in classes}
    calls = [n.func for n in nodes if isinstance(n, ast.Call)]
    imports = sum(isinstance(n, (ast.Import, ast.ImportFrom)) for n in nodes)
    object_calls = sum(isinstance(n, ast.Name) and n.id in class_names for n in calls)
    return {
        "nosi": sum(isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id[:1].isupper() for n in calls),
        "dit": 2 if any(c.bases for c in classes) else 1,
        "cbo": imports + object_calls,
        "rfc": sum(isinstance(n, ast.Attribute) for n in calls),
        "loc": len(code_lines),
        "comparisonsQty": sum(len(n.ops) for n in nodes if isinstance(n, ast.Compare)),
        "returnQty": sum(isinstance(n, ast.Return) for n in nodes),
        "wmc": total_complexity,
        "lcom": max(0, len(functions) - len(field_names)),
        "totalMethods": len(functions),
        "loopQty": sum(isinstance(n, (ast.For, ast.AsyncFor, ast.While, ast.comprehension)) for n in nodes),
        "assignmentsQty": sum(isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) for n in nodes),
        "maxNestedBlocks": max_depth,
        "cyclomatic_complexity": total_complexity,
        "max_function_complexity": max(complexities, default=0),
    }


def strip_c_like_literals(code):
    # Preserve newlines/columns; protect // inside literals and C++ raw strings.
    pattern = r'R"([^ ()\\\t\r\n]{0,16})\([\s\S]*?\)\1"|"""[\s\S]*?"""|"(?:\\[\s\S]|[^"\\])*"|\'(?:\\[\s\S]|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/'
    return re.sub(pattern, lambda m: "".join("\n" if ch == "\n" else " " for ch in m.group()), code)


def brace_metrics(code, filename):
    analysis = lizard.analyze_file.analyze_source_code(filename, code)
    functions = analysis.function_list
    clean = strip_c_like_literals(code)
    is_java = filename.lower().endswith(".java")
    # Only unambiguous comparison operators: < and > may be generic/template brackets.
    comparisons = len(re.findall(r"==|!=|<=|>=", clean))
    imports = len(re.findall(r"\bimport\s+", clean)) if is_java else len(re.findall(r"^\s*#\s*include\b|^\s*using\s+namespace\b", clean, re.M))
    fields = len(re.findall(r"\b(?:private|public|protected)\s+[\w<>\[\]]+\s+\w+\s*;", clean))
    complexity = sum(f.cyclomatic_complexity for f in functions)
    depth = max_depth = 0
    for ch in clean:
        if ch == "{":
            depth += 1
            max_depth = max(depth, max_depth)
        elif ch == "}":
            depth = max(0, depth - 1)
    return {
        "nosi": len(re.findall(r"\b[A-Z]\w*(?:\.|::)\w+\s*\(", clean)),
        "dit": 2 if re.search(r"\bextends\b|\bclass\s+\w+\s*:\s*(?:public|private|protected)\b", clean) else 1,
        "cbo": imports + len(re.findall(r"\bnew\s+\w+", clean)),
        "rfc": len(re.findall(r"(?:\.|->|::)\s*\w+\s*\(", clean)),
        "loc": analysis.nloc,
        "comparisonsQty": comparisons,
        "returnQty": len(re.findall(r"\breturn\b", clean)),
        "wmc": complexity,
        "lcom": max(0, len(functions) - fields),
        "totalMethods": len(functions),
        "loopQty": len(re.findall(r"\b(?:for|while)\s*\(", clean)),
        "assignmentsQty": len(re.findall(r"(?<![=!<>])=(?!=)", clean)),
        "maxNestedBlocks": max_depth,
        "cyclomatic_complexity": complexity,
        "max_function_complexity": max((f.cyclomatic_complexity for f in functions), default=0),
    }


def extract_source_file(file_path, include_legacy=False):
    path = Path(file_path)
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError("Source file exceeds the 2 MiB measurement limit")
    result = extract_source_bytes(path.read_bytes(), str(path))
    if include_legacy:
        result["legacy_model_features"] = LegacyStaticExtractor().extract_from_file(str(path), path.suffix.lower())
    return result


def extract_source_bytes(data, filename):
    """Measure the exact Git blob without checkout, imports, or executing source."""
    path = Path(filename)
    extension = path.suffix.lower()
    if extension not in LANGUAGE_BY_EXTENSION:
        raise ValueError(f"Unsupported source extension: {extension}")
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("Source file exceeds the 2 MiB measurement limit")
    result = {"file_path": str(path), "language": LANGUAGE_BY_EXTENSION[extension], "feature_schema_version": FEATURE_SCHEMA, "static_status": "ok", "static_error": "", "complexity_method": "python-ast-v2" if extension == ".py" else "lizard-v2"}
    try:
        encoding = tokenize.detect_encoding(io.BytesIO(data).readline)[0] if extension == ".py" else "utf-8-sig"
        code = data.decode(encoding, errors="strict")
        result.update(python_metrics(code) if extension == ".py" else brace_metrics(code, path.name.lower()))
    except (SyntaxError, tokenize.TokenError, IndentationError, RecursionError):
        result.update(dict.fromkeys(STATIC_FEATURES))
        result.update(static_status="unavailable", static_error="Source could not be parsed; metrics are unavailable")
    reason = test_file_reason(str(path))
    result.update(is_potential_test_file=bool(reason), test_file_reason=reason)
    return result


def scan_project(project_path, target_files=None, max_files=None, include_legacy=False):
    root = Path(project_path).resolve()
    if max_files is not None and max_files < 1:
        raise ValueError("max_files must be positive or None")
    coverage = {"eligible_files": 0, "scanned_files": 0, "omitted_due_to_limit": 0, "unreadable_files": 0, "unsafe_paths": 0, "oversized_files": 0, "unavailable_static_files": 0, "max_files": max_files}

    def candidates():
        if target_files is not None:
            yield from sorted(set(str(p).replace("\\", "/") for p in target_files))
            return
        for current, directories, files in os.walk(root, followlinks=False):
            directories[:] = sorted(d for d in directories if not should_exclude_path(d) and not (Path(current) / d).is_symlink())
            for name in sorted(files):
                yield (Path(current) / name).relative_to(root).as_posix()

    rows = []
    attempts = 0
    for relative in candidates():
        try:
            relative = repo_path(relative)
        except ValueError:
            coverage["unsafe_paths"] += 1
            continue
        if not is_supported_source_path(relative):
            continue
        try:
            path = safe_source_file(root, relative)
        except ValueError:
            coverage["unsafe_paths"] += 1
            continue
        if not path.is_file():
            continue
        coverage["eligible_files"] += 1
        if max_files is not None and attempts >= max_files:
            coverage["omitted_due_to_limit"] += 1
            continue
        attempts += 1
        try:
            if path.stat().st_size > MAX_SOURCE_BYTES:
                coverage["oversized_files"] += 1
                continue
            row = extract_source_file(path, include_legacy=include_legacy)
        except (OSError, UnicodeError):
            coverage["unreadable_files"] += 1
            continue
        row["file_path"] = relative
        reason = test_file_reason(relative)
        row.update(is_potential_test_file=bool(reason), test_file_reason=reason)
        coverage["unavailable_static_files"] += row["static_status"] != "ok"
        rows.append(row)
    coverage["scanned_files"] = len(rows)
    coverage["complete"] = coverage["eligible_files"] == len(rows) and coverage["unsafe_paths"] == 0 and coverage["unavailable_static_files"] == 0
    frame = pd.DataFrame(rows)
    frame.attrs["scan_coverage"] = coverage
    return frame
