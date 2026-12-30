"""Frozen upstream feature definitions, used ONLY by the inherited v1 estimator.

Corrected measurements live in feature_extraction.py and process_metrics.py.
Do not silently feed their changed definitions to a model trained on these features.
"""
import os
import re
from datetime import datetime, timezone
from git import Repo

class LegacyStaticExtractor:
    def extract_from_file(self, file_path: str, extension: str) -> dict:
        if extension == ".java":
            return self.extract_from_java_file(file_path)

        if extension == ".py":
            return self.extract_from_python_file(file_path)

        return self.extract_from_cpp_file(file_path)

    def extract_from_java_file(self, file_path: str) -> dict:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
            code = file.read()

        return self._extract_brace_language_metrics(
            code=code,
            comment_prefixes=("//", "*", "/*"),
            method_pattern=r"(public|private|protected|static|\s)+[\w\<\>\[\]]+\s+\w+\s*\([^)]*\)\s*\{",
            import_pattern=r"\bimport\s+",
            object_creation_pattern=r"\bnew\s+[A-Z][A-Za-z0-9_]*\s*\(",
            inheritance_pattern=r"\bextends\b",
            field_pattern=r"(private|protected|public)\s+[\w\<\>\[\]]+\s+\w+\s*;",
            static_call_pattern=r"\b[A-Z][A-Za-z0-9_]*\.[a-zA-Z_][A-Za-z0-9_]*\s*\(",
        )

    def extract_from_python_file(self, file_path: str) -> dict:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
            code = file.read()

        lines = code.splitlines()
        clean_lines = [
            line.strip()
            for line in lines
            if line.strip()
            and not line.strip().startswith("#")
            and not line.strip().startswith('"""')
            and not line.strip().startswith("'''")
        ]

        loc = len(clean_lines)
        total_methods = len(re.findall(r"^\s*(def|async\s+def)\s+\w+\s*\(", code, re.MULTILINE))

        if_qty = len(re.findall(r"\bif\b", code))
        for_qty = len(re.findall(r"\bfor\b", code))
        while_qty = len(re.findall(r"\bwhile\b", code))
        except_qty = len(re.findall(r"\bexcept\b", code))
        match_qty = len(re.findall(r"\bmatch\b", code))

        comparisons_qty = len(re.findall(r"==|!=|<=|>=|<|>|(?:\bis\b)|(?:\bin\b)", code))
        return_qty = len(re.findall(r"\breturn\b", code))
        imports = len(re.findall(r"^\s*(import|from)\s+", code, re.MULTILINE))

        class_names = re.findall(r"^\s*class\s+([A-Z][A-Za-z0-9_]*)", code, re.MULTILINE)
        class_name_pattern = "|".join(re.escape(name) for name in class_names)
        object_creations = 0

        if class_name_pattern:
            object_creations = len(re.findall(rf"\b({class_name_pattern})\s*\(", code))

        cbo = imports + object_creations
        rfc = len(re.findall(r"\.\s*[a-zA-Z_][A-Za-z0-9_]*\s*\(", code))
        nosi = len(re.findall(r"\b[A-Z][A-Za-z0-9_]*\.[a-zA-Z_][A-Za-z0-9_]*\s*\(", code))
        dit = 2 if re.search(r"^\s*class\s+\w+\s*\([^)]", code, re.MULTILINE) else 1
        wmc = total_methods + if_qty + for_qty + while_qty + except_qty + match_qty

        fields = len(re.findall(r"\bself\.[a-zA-Z_][A-Za-z0-9_]*\s*=", code))
        lcom = max(0, total_methods - fields) if total_methods > 0 else 0

        return {
            "nosi": nosi,
            "dit": dit,
            "cbo": cbo,
            "rfc": rfc,
            "loc": loc,
            "comparisonsQty": comparisons_qty,
            "returnQty": return_qty,
            "wmc": wmc,
            "lcom": lcom,
            "totalMethods": total_methods
        }

    def extract_from_cpp_file(self, file_path: str) -> dict:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
            code = file.read()

        return self._extract_brace_language_metrics(
            code=code,
            comment_prefixes=("//", "*", "/*"),
            method_pattern=r"(?:^|[;\n}])\s*(?:[\w:<>\*&]+\s+)+[A-Za-z_][A-Za-z0-9_:]*\s*\([^;{}]*\)\s*(?:const\s*)?\{",
            import_pattern=r"^\s*#\s*include\b|^\s*using\s+namespace\b",
            object_creation_pattern=r"\bnew\s+[A-Z][A-Za-z0-9_:]*\s*(?:\(|;)",
            inheritance_pattern=r"\bclass\s+\w+\s*:\s*(public|private|protected)\s+",
            field_pattern=r"(private|protected|public)\s*:\s*(?:[\s\S]*?;)",
            static_call_pattern=r"\b[A-Z][A-Za-z0-9_]*::[a-zA-Z_][A-Za-z0-9_]*\s*\(",
        )

    def _extract_brace_language_metrics(
        self,
        code: str,
        comment_prefixes: tuple,
        method_pattern: str,
        import_pattern: str,
        object_creation_pattern: str,
        inheritance_pattern: str,
        field_pattern: str,
        static_call_pattern: str,
    ) -> dict:
        lines = code.splitlines()

        clean_lines = [
            line.strip()
            for line in lines
            if line.strip()
            and not line.strip().startswith(comment_prefixes)
        ]

        loc = len(clean_lines)

        methods = re.findall(method_pattern, code)
        total_methods = len(methods)

        if_qty = len(re.findall(r"\bif\s*\(", code))
        for_qty = len(re.findall(r"\bfor\s*\(", code))
        while_qty = len(re.findall(r"\bwhile\s*\(", code))
        switch_qty = len(re.findall(r"\bswitch\s*\(", code))
        catch_qty = len(re.findall(r"\bcatch\s*\(", code))

        comparisons_qty = len(re.findall(r"==|!=|<=|>=|<|>", code))
        return_qty = len(re.findall(r"\breturn\b", code))

        nosi = len(re.findall(static_call_pattern, code))

        dit = 2 if re.search(inheritance_pattern, code) else 1

        imports = len(re.findall(import_pattern, code, re.MULTILINE))
        object_creations = len(re.findall(object_creation_pattern, code))
        cbo = imports + object_creations

        rfc = len(re.findall(r"(?:\.|->|::)\s*[a-zA-Z_][A-Za-z0-9_]*\s*\(", code))

        wmc = total_methods + if_qty + for_qty + while_qty + switch_qty + catch_qty

        fields = len(re.findall(field_pattern, code))

        if total_methods > 0:
            lcom = max(0, total_methods - fields)
        else:
            lcom = 0

        return {
            "nosi": nosi,
            "dit": dit,
            "cbo": cbo,
            "rfc": rfc,
            "loc": loc,
            "comparisonsQty": comparisons_qty,
            "returnQty": return_qty,
            "wmc": wmc,
            "lcom": lcom,
            "totalMethods": total_methods
        }

class LegacyProcessExtractor:
    BUG_KEYWORDS = ["fix", "fixed", "fixes", "bug", "bugfix", "defect", "fault", "crash", "exception", "error", "failure", "broken", "incorrect"]
    def __init__(self, history_limit=200, recent_days=90):
        self.history_limit = history_limit
        self.recent_days = recent_days

    def extract_for_file(self, repo: Repo, target_commit, file_path: str) -> dict:
        history = self._get_file_history(repo, target_commit.hexsha, file_path)
        history_before_target = [
            commit for commit in history
            if commit.hexsha != target_commit.hexsha
        ]

        recent_file_change_count = 0
        file_bug_fix_count = 0
        author_file_change_count = 0
        days_since_last_change = 9999
        last_change_lines_added = 0
        last_change_lines_deleted = 0
        last_change_churn = 0
        last_change_file_count = 0

        target_author = self._author_key(target_commit)
        target_date = self._as_utc(target_commit.committed_datetime)

        for commit in history_before_target:
            commit_date = self._as_utc(commit.committed_datetime)
            age_days = max(0, (target_date - commit_date).days)

            if age_days <= self.recent_days:
                recent_file_change_count += 1

            if self._is_bug_fix_message(commit.message):
                file_bug_fix_count += 1

            if self._author_key(commit) == target_author:
                author_file_change_count += 1

        if history_before_target:
            last_change = history_before_target[0]
            days_since_last_change = max(
                0,
                (target_date - self._as_utc(last_change.committed_datetime)).days
            )
            last_stats = self._get_file_stats(last_change, file_path)
            last_change_lines_added = last_stats["lines_added"]
            last_change_lines_deleted = last_stats["lines_deleted"]
            last_change_churn = last_stats["code_churn"]
            last_change_file_count = len(last_change.stats.files)

        return {
            "file_change_count": len(history_before_target),
            "file_bug_fix_count": file_bug_fix_count,
            "recent_file_change_count": recent_file_change_count,
            "days_since_last_change": days_since_last_change,
            "last_change_lines_added": last_change_lines_added,
            "last_change_lines_deleted": last_change_lines_deleted,
            "last_change_churn": last_change_churn,
            "last_change_file_count": last_change_file_count,
            "author_file_change_count": author_file_change_count,
        }

    def _get_file_history(self, repo: Repo, commit_sha: str, file_path: str) -> list:
        try:
            return list(
                repo.iter_commits(
                    rev=commit_sha,
                    paths=file_path,
                    max_count=self.history_limit
                )
            )
        except Exception:
            return []

    def _get_file_stats(self, commit, file_path: str) -> dict:
        stats = commit.stats.files
        normalized_path = self._to_git_path(file_path)
        file_stats = stats.get(normalized_path)

        if not file_stats:
            matching_paths = [
                path for path in stats
                if self._to_git_path(path).endswith(normalized_path)
                or normalized_path.endswith(self._to_git_path(path))
            ]
            file_stats = stats.get(matching_paths[0], {}) if matching_paths else {}

        lines_added = int(file_stats.get("insertions", 0) or 0)
        lines_deleted = int(file_stats.get("deletions", 0) or 0)

        return {
            "lines_added": lines_added,
            "lines_deleted": lines_deleted,
            "code_churn": lines_added + lines_deleted,
        }

    def _is_bug_fix_message(self, message: str) -> bool:
        message = (message or "").lower()
        return any(
            re.search(rf"\b{re.escape(keyword)}\b", message)
            for keyword in self.BUG_KEYWORDS
        )

    def _author_key(self, commit) -> str:
        return f"{commit.author.name} {commit.author.email}".strip().lower()

    def _as_utc(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)

    def _to_git_path(self, file_path: str) -> str:
        return str(file_path).replace(os.sep, "/")
