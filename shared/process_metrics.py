"""Bounded, first-parent, rename-aware file history, shared by collection and serving."""
from collections import OrderedDict
from datetime import timezone
from pathlib import Path
import re

PROCESS_FEATURES = ["file_change_count", "file_bug_fix_count", "recent_file_change_count", "days_since_last_change", "last_change_lines_added", "last_change_lines_deleted", "last_change_churn", "last_change_file_count", "author_file_change_count"]
BUG_KEYWORDS = ("fix", "fixed", "fixes", "bug", "bugfix", "defect", "fault", "crash", "exception", "error", "failure", "broken", "incorrect")


def is_bug_fix_message(message):
    return bool(re.search(r"\b(?:" + "|".join(BUG_KEYWORDS) + r")\b", message or "", re.I))


def author_key(commit):
    return f"{commit.author.name} {commit.author.email}".strip().lower()


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def parse_numstat(output):
    """Parse NUL-separated numstat; rename paths can contain spaces or tabs."""
    fields = output.split("\0")
    changes = []
    index = 0
    while index < len(fields) and fields[index]:
        added, deleted, path = fields[index].split("\t", 2)
        index += 1
        if path:
            old_path = new_path = path
        else:
            old_path, new_path = fields[index:index + 2]
            index += 2
        changes.append({"old_path": old_path, "new_path": new_path, "added": None if added == "-" else int(added), "deleted": None if deleted == "-" else int(deleted)})
    return changes


def parse_history_log(output):
    """Read NUL-delimited commit/path events from one rename-following Git log."""
    events = []
    for section in output.split("\0SDP_COMMIT\0")[1:]:
        fields = section.split("\0")
        sha = fields[0]
        index = 1
        while index < len(fields):
            status = fields[index].strip("\n")
            index += 1
            if not status:
                continue
            if status.startswith(("R", "C")):
                old_path, new_path = fields[index:index + 2]
                index += 2
            else:
                old_path = new_path = fields[index]
                index += 1
            events.append((sha, old_path, new_path))
    return events


class HistoryExtractor:
    def __init__(self, repo, history_limit=200, recent_days=90):
        if history_limit < 1 or recent_days < 1:
            raise ValueError("History limit and recent days must be positive")
        self.repo = repo
        self.history_limit = history_limit
        self.recent_days = recent_days
        self._changes_cache = OrderedDict()

    def _changes(self, commit):
        if commit.hexsha in self._changes_cache:
            self._changes_cache.move_to_end(commit.hexsha)
            return self._changes_cache[commit.hexsha]
        if commit.parents:
            output = self.repo.git.diff("--numstat", "-z", "-M", commit.parents[0].hexsha, commit.hexsha)
        else:
            output = self.repo.git.diff_tree("--root", "--no-commit-id", "--numstat", "-z", "-r", "-M", commit.hexsha)
        changes = parse_numstat(output)
        self._changes_cache[commit.hexsha] = changes
        if len(self._changes_cache) > 128:
            self._changes_cache.popitem(last=False)
        return changes

    def extract_for_file(self, target_commit, file_path):
        metadata = {"policy": "first-parent-follow-renames-v2", "status": "complete", "reasons": [], "history_limit": self.history_limit, "recent_days": self.recent_days, "is_shallow": None, "recent_window_complete": False, "observed_file_changes": None}
        result = dict.fromkeys(PROCESS_FEATURES)
        result["recent_change_frequency"] = None
        result["history_coverage"] = metadata
        try:
            target_commit.tree / file_path
            metadata["is_shallow"] = self.repo.git.rev_parse("--is-shallow-repository").strip() == "true"
            # One extra entry for the excluded anchor and one to detect truncation.
            output = self.repo.git.log("--follow", "--first-parent", "--format=%x00SDP_COMMIT%x00%H%x00", "--name-status", "-z", "-M", f"--max-count={self.history_limit + 2}", target_commit.hexsha, "--", f":(literal){file_path}")
            shallow_file = Path(self.repo.git_dir) / "shallow"
            boundaries = set(shallow_file.read_text(encoding="ascii").splitlines()) if shallow_file.is_file() else set()
            entries = []
            for sha, old_path, new_path in parse_history_log(output):
                if sha in boundaries:
                    # Git presents the cut boundary as a root. Its true diff is
                    # unavailable and must not be invented as an initial addition.
                    break
                commit = self.repo.commit(sha)
                if sha != target_commit.hexsha:
                    entries.append((commit, new_path))
            if len(entries) > self.history_limit:
                metadata["reasons"].append("file_history_limit")
                entries = entries[:self.history_limit]
            if metadata["is_shallow"]:
                metadata["reasons"].append("shallow_repository")
            anchor_date = utc(target_commit.committed_datetime)
            ages = [(anchor_date - utc(commit.committed_datetime)).total_seconds() / 86400 for commit, _ in entries]
            if any(age < 0 for age in ages):
                metadata["reasons"].append("non_monotonic_commit_dates")
            metadata["status"] = "truncated" if metadata["reasons"] else "complete"
            metadata["observed_file_changes"] = len(entries)
            # Conservative: a shallow repository cannot prove path completeness.
            metadata["recent_window_complete"] = metadata["status"] == "complete"
            result.update(
                file_change_count=len(entries),
                file_bug_fix_count=sum(is_bug_fix_message(commit.message) for commit, _ in entries),
                recent_file_change_count=sum(0 <= age <= self.recent_days for age in ages),
                author_file_change_count=sum(author_key(commit) == author_key(target_commit) for commit, _ in entries),
            )
            if entries:
                previous, previous_path = entries[0]
                changes = self._changes(previous)
                last = next((item for item in changes if item["new_path"] == previous_path), None)
                if last is None:
                    raise ValueError("Previous file change could not be resolved")
                result.update(
                    days_since_last_change=int(ages[0]) if ages[0] >= 0 else None,
                    last_change_lines_added=last["added"],
                    last_change_lines_deleted=last["deleted"],
                    last_change_churn=None if last["added"] is None or last["deleted"] is None else last["added"] + last["deleted"],
                    last_change_file_count=len(changes),
                )
            if metadata["recent_window_complete"]:
                result["recent_change_frequency"] = result["recent_file_change_count"] / self.recent_days
        except Exception:
            # Missing history is not a zero change count. Keep values unavailable.
            result.update(dict.fromkeys([*PROCESS_FEATURES, "recent_change_frequency"]))
            metadata.update(status="unavailable", reasons=["history_lookup_failed"], recent_window_complete=False, observed_file_changes=None)
        return result
