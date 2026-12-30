"""Conservative future-fix outcome labels; never equate a normal commit with clean code."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re

LABEL_SCHEMA = "snapshot-future-fix-v3"
CANDIDATE_PATTERN = re.compile(r"\b(?:fix(?:e[ds]|ing)?|bugs?|bugfix|defect|fault|crash(?:es)?|regression|incorrect|broken|failure|exception|error|workaround|segfault|correct(?:s|ed|ing|ion)?|repair(?:s|ed|ing)?)\b", re.I)
REFERENCE_PATTERN = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/(?:issues|pull)/\d+|(?<!\w)#\d+")


def as_utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Timestamps must explicitly include a UTC offset")
    return value.astimezone(timezone.utc)


def stable_id(*values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()


def is_fix_candidate(message):
    return bool(CANDIDATE_PATTERN.search(message or ""))


def references(message):
    # Bare # references can be PRs or issues. They are not confirmed issue evidence.
    return sorted(set(REFERENCE_PATTERN.findall(message or "")))


def review_key(repo_url, commit_sha, path_before, path_after):
    return stable_id(repo_url.rstrip("/").removesuffix(".git"), commit_sha, path_before, path_after)


def validate_reviews(reviews):
    seen = set()
    for review in reviews:
        identifier = review_key(review["repo_url"], review["commit_sha"], review["path_before"], review["path_after"])
        if identifier in seen:
            raise ValueError("Duplicate or conflicting file-level review records")
        seen.add(identifier)
        if review["decision"] not in {"accept_fix", "reject_fix", "pending"}:
            raise ValueError("Invalid review decision")
        if review["decision"] != "pending":
            required = ["reviewer", "reviewer_kind", "reviewed_at", "rationale", "diff_sha256"]
            if any(not review.get(name) for name in required):
                raise ValueError("Decided reviews require reviewer, time, rationale and a pinned diff digest")
            as_utc(review["reviewed_at"])
            if review["reviewer_kind"] not in {"human", "assistant"}:
                raise ValueError("Reviewer kind must distinguish human and assistant review")
            if review["decision"] == "accept_fix" and not review.get("evidence_kind"):
                raise ValueError("Accepted fixes require an explicit evidence kind")
    return {review_key(r["repo_url"], r["commit_sha"], r["path_before"], r["path_after"]): r for r in reviews}


def label_window(snapshot_at, observed_through, events, horizon_days=90, coverage_complete=True):
    """Events are already matched to this file's identity along first-parent ancestry.

    Only complete windows receive 0/1 labels. Unreviewed matching candidates censor
    negatives. Positives mean participation in a reviewed future fix, not proven bugs.
    """
    if horizon_days < 1:
        raise ValueError("horizon_days must be positive")
    start = as_utc(snapshot_at)
    end = start + timedelta(days=horizon_days)
    observed = as_utc(observed_through)
    future = [e for e in events if start < as_utc(e["committed_at"]) <= end]
    accepted = [e for e in future if e.get("review_decision") == "accept_fix"]
    unresolved = [e for e in future if e.get("candidate") and e.get("review_decision") not in {"accept_fix", "reject_fix"}]
    reason = ""
    if not coverage_complete:
        reason = "incomplete_or_ambiguous_git_history"
    elif observed < end:
        reason = "incomplete_future_window"
    elif accepted:
        reason = "reviewed_future_fix"
    elif unresolved:
        reason = "unreviewed_future_fix_candidate"
    else:
        reason = "no_observed_qualifying_fix"
    label = 1 if reason == "reviewed_future_fix" else 0 if reason == "no_observed_qualifying_fix" else None
    return {
        "defect": label,
        "label_status": "labeled" if label is not None else "unknown",
        "label_reason": reason,
        "label_schema_version": LABEL_SCHEMA,
        "label_window_start": start.isoformat(),
        "label_window_end": end.isoformat(),
        "observed_through": observed.isoformat(),
        "horizon_days": horizon_days,
        "qualifying_fix_ids": sorted({e["event_id"] for e in accepted}),
        "unreviewed_candidate_ids": sorted({e["event_id"] for e in unresolved}),
        "future_event_ids": sorted({e["event_id"] for e in future}),
    }
