"""One full-precision ranking for scans, stored history and exports."""
import math


def risk_key(row):
    score = float(row["defect_risk_probability"])
    if not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Risk scores must be finite and between zero and one")
    return (-score, row["file_path"])


def rank_results(results):
    if len({row["file_path"] for row in results}) != len(results):
        raise ValueError("File paths must be unique within a scan")
    return [{**row, "risk_rank": index, "is_top_five": index <= 5}
            for index, row in enumerate(sorted(results, key=risk_key), 1)]


def prediction_response(results, repo_url, commit_sha, threshold, clone_mode):
    ordered = rank_results(results)
    coverage = getattr(results, "scan_coverage", {})
    return {
        "repo_url": repo_url, "commit_sha": commit_sha,
        "prediction_threshold": threshold, "clone_mode": clone_mode,
        "total_files_scanned": coverage.get("scanned_files", len(ordered)),
        "scan_coverage": coverage, "results": ordered,
        **getattr(results, "metadata", {}),
        "ranking": {"method": "descending unrounded score; exact ties by file path Unicode order",
                    "scope": "successfully predicted supported files only; not guaranteed repository-wide",
                    "top_five_files": [row["file_path"] for row in ordered[:5]]},
        "top_five": ordered[:5],
    }
