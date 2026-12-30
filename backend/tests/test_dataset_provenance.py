"""Temporary Git fixtures only: labels, cutoff isolation and evidence integrity."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest

from git import Actor, Repo

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR / "ml_workspace/scripts"))
sys.path.insert(0, str(PROJECT_DIR))

from labeling import as_utc, label_window, validate_reviews
from snapshot_dataset import collect_repository, save_dataset, apply_labels, feature_history_usable, FEATURE_COLUMNS
from validate_dataset import validate_bundle


class LabelWindowTests(unittest.TestCase):
    def test_known_count_cap_is_usable_but_unknown_history_is_not(self):
        self.assertTrue(feature_history_usable({"status": "truncated", "reasons": ["file_history_limit"], "is_shallow": False}))
        self.assertFalse(feature_history_usable({"status": "truncated", "reasons": ["shallow_repository"], "is_shallow": True}))
        self.assertFalse(feature_history_usable({"status": "unavailable", "reasons": ["history_lookup_failed"]}))
    def event(self, day, decision=None, candidate=True):
        return {"event_id": f"event-{day}", "committed_at": f"2020-02-{day:02d}T00:00:00+00:00", "candidate": candidate, "review_decision": decision}

    def test_normal_commit_does_not_establish_clean_code(self):
        outcome = label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", [self.event(1, candidate=False)])
        self.assertEqual(outcome["defect"], 0)
        self.assertEqual(outcome["label_reason"], "no_observed_qualifying_fix")

    def test_unreviewed_candidate_is_unknown_not_positive_or_negative(self):
        outcome = label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", [self.event(1)])
        self.assertIsNone(outcome["defect"])
        self.assertEqual(outcome["label_reason"], "unreviewed_future_fix_candidate")

    def test_reviewed_positive_requires_complete_window(self):
        accepted = [self.event(1, "accept_fix")]
        complete = label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", accepted)
        incomplete = label_window("2020-01-01T00:00:00Z", "2020-02-10T00:00:00Z", accepted)
        self.assertEqual(complete["defect"], 1)
        self.assertIsNone(incomplete["defect"])

    def test_future_after_horizon_and_anchor_events_do_not_label_snapshot(self):
        events = [{"event_id": "same-time", "committed_at": "2020-01-01T00:00:00Z", "candidate": True, "review_decision": "accept_fix"},
                  {"event_id": "too-late", "committed_at": "2020-05-01T00:00:00Z", "candidate": True, "review_decision": "accept_fix"}]
        self.assertEqual(label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", events)["defect"], 0)

    def test_shallow_or_ambiguous_history_is_unknown(self):
        self.assertIsNone(label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", [], coverage_complete=False)["defect"])

    def test_rejected_candidate_does_not_censor_a_negative(self):
        self.assertEqual(label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", [self.event(1, "reject_fix")])["defect"], 0)

    def test_naive_timestamps_and_invalid_horizon_are_rejected(self):
        with self.assertRaises(ValueError):
            as_utc("2020-01-01")
        with self.assertRaises(ValueError):
            label_window("2020-01-01T00:00:00Z", "2020-06-01T00:00:00Z", [], 0)


class SnapshotCollectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.repo = Repo.init(self.root)
        self.addCleanup(self.repo.close)
        self.actor = Actor("Fixture", "fixture@example.invalid")
        self.url = "https://github.com/local/fixture"
        self.config = {"as_of": "2020-08-01T00:00:00Z", "snapshot_dates": ["2020-01-02T00:00:00Z"], "horizon_days": 90, "max_files_per_snapshot": 100, "sample_seed": 42, "repositories": [{"repo_url": self.url, "cache_name": "fixture"}]}

    def commit(self, day, changes, message):
        for path, code in changes.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(code, encoding="utf-8")
            self.repo.index.add([path])
        date = datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(days=day)
        return self.repo.index.commit(message, author=self.actor, committer=self.actor, author_date=date, commit_date=date)

    def fixture(self):
        anchor = self.commit(0, {"src/a.py": "def f(x):\n    return x\n", "src/b.py": "value=1\n"}, "Add files")
        fix = self.commit(20, {"src/a.py": "def f(x):\n    return x if x else 0\n", "src/b.py": "value=2\n"}, "Fix empty value (#12)")
        self.commit(150, {"README.md": "Observation continues\n"}, "Document project")
        return anchor, fix

    def review(self, event, decision="accept_fix"):
        return {"repo_url": event["repo_url"], "commit_sha": event["commit_sha"], "path_before": event["path_before"], "path_after": event["path_after"], "decision": decision, "reviewer": "fixture-reviewer", "reviewer_kind": "assistant", "reviewed_at": "2020-07-01T00:00:00Z", "rationale": "Synthetic fixture only: accepted one file, not the whole commit", "evidence_kind": "fixture_diff", "diff_sha256": event["diff_sha256"]}

    def test_features_use_snapshot_blob_and_future_labels_are_file_specific(self):
        anchor, fix = self.fixture()
        rows, events, info = collect_repository(self.repo, self.url, self.config)
        event_a = next(e for e in events if e["path_before"] == "src/a.py")
        labeled = apply_labels(rows, events, [self.review(event_a)])
        a = next(r for r in labeled if r["file_path"] == "src/a.py")
        b = next(r for r in labeled if r["file_path"] == "src/b.py")
        self.assertEqual(a["source_commit_used"], anchor.hexsha)
        self.assertEqual(a["source_blob_sha"], (anchor.tree / "src/a.py").hexsha)
        self.assertEqual(a["cyclomatic_complexity"], 1)
        self.assertEqual(a["file_bug_fix_count"], 0)
        self.assertEqual(a["defect"], 1)
        self.assertIsNone(b["defect"])
        self.assertEqual(a["qualifying_fix_ids"], [event_a["event_id"]])

    def test_duplicate_or_changed_reviews_are_rejected(self):
        self.fixture()
        rows, events, _ = collect_repository(self.repo, self.url, self.config)
        review = self.review(events[0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_reviews([review, review])
        review["diff_sha256"] = "wrong-digest"
        with self.assertRaisesRegex(ValueError, "digest"):
            apply_labels(rows, events, [review])

    def test_snapshot_sampling_is_reproducible_and_label_blind(self):
        self.fixture()
        config = {**self.config, "max_files_per_snapshot": 1}
        first, _, info = collect_repository(self.repo, self.url, config)
        second, _, _ = collect_repository(self.repo, self.url, config)
        self.assertEqual([r["sample_id"] for r in first], [r["sample_id"] for r in second])
        self.assertEqual(info["snapshots"][0]["omitted_by_sampling"], 1)

    def test_incomplete_future_window_is_unknown_even_without_candidates(self):
        self.commit(0, {"a.py": "x=1\n"}, "Add file")
        self.commit(10, {"README.md": "short history\n"}, "Document")
        rows, events, _ = collect_repository(self.repo, self.url, self.config)
        self.assertEqual(apply_labels(rows, events, [])[0]["label_reason"], "incomplete_future_window")

    def test_rename_is_followed_to_a_file_specific_fix(self):
        self.commit(0, {"a.py": "x=1\ny=2\n"}, "Add file")
        self.repo.git.mv("a.py", "renamed.py")
        date = datetime(2020, 1, 11, tzinfo=timezone.utc)
        self.repo.index.commit("Rename file", author=self.actor, committer=self.actor, author_date=date, commit_date=date)
        self.commit(20, {"renamed.py": "x=2\ny=2\n"}, "Fix value")
        self.commit(150, {"README.md": "observed\n"}, "Document")
        rows, events, _ = collect_repository(self.repo, self.url, self.config)
        fix = next(e for e in events if e["candidate"])
        self.assertEqual(apply_labels(rows, events, [self.review(fix)])[0]["defect"], 1)

    def test_deleted_file_is_not_rejoined_to_a_later_file_with_same_name(self):
        self.commit(0, {"a.py": "x=1\n"}, "Add file")
        self.repo.index.remove(["a.py"], working_tree=True)
        date = datetime(2020, 1, 11, tzinfo=timezone.utc)
        self.repo.index.commit("Remove obsolete file", author=self.actor, committer=self.actor, author_date=date, commit_date=date)
        self.commit(20, {"a.py": "x=2\n"}, "Add replacement")
        self.commit(30, {"a.py": "x=3\n"}, "Fix replacement")
        self.commit(150, {"README.md": "observed\n"}, "Document")
        rows, events, _ = collect_repository(self.repo, self.url, self.config)
        self.assertFalse(any(event["candidate"] for event in events))
        self.assertEqual(apply_labels(rows, events, [])[0]["defect"], 0)

    def test_dataset_manifest_validates_and_tampering_is_detected(self):
        self.fixture()
        rows, events, info = collect_repository(self.repo, self.url, self.config)
        output = Path(self.temp.name) / "bundle"
        collection = {"config": self.config, "repositories": [info], "collection_code_sha256": {}, "sampling": "fixture"}
        save_dataset(output, rows, events, [], collection)
        self.assertTrue(validate_bundle(output)["valid"])
        with (output / "dataset.csv").open("a", encoding="utf-8") as handle:
            handle.write("corrupt\n")
        self.assertFalse(validate_bundle(output)["valid"])

    def test_future_identifiers_are_not_in_model_feature_allowlist(self):
        forbidden = {"defect", "snapshot_at", "future_event_ids", "qualifying_fix_ids", "horizon_days", "source_commit_used", "repo_url"}
        self.assertFalse(forbidden.intersection(FEATURE_COLUMNS))

    def test_explicit_observation_head_is_immutable_when_branch_moves(self):
        self.fixture()
        pinned_head = self.repo.head.commit.hexsha
        self.commit(200, {"README.md": "later branch tip\n"}, "Document later")
        _, _, info = collect_repository(self.repo, self.url, {**self.config, "ref": pinned_head})
        self.assertEqual(info["collection_head_sha"], pinned_head)

    def test_valid_bundles_append_to_a_new_version_without_duplicate_identities(self):
        from append_snapshot_dataset import append_bundles
        self.fixture()
        base = Path(self.temp.name) / "base"
        extra = Path(self.temp.name) / "extra"
        for url, output in [(self.url, base), ("https://github.com/local/second-fixture", extra)]:
            config = {**self.config, "repositories": [{"repo_url": url, "cache_name": "fixture"}]}
            rows, events, info = collect_repository(self.repo, url, config)
            save_dataset(output, rows, events, [], {"config": config, "repositories": [info], "collection_code_sha256": {}})
        original = (base / "dataset.csv").read_bytes()
        output = Path(self.temp.name) / "merged"
        merged = append_bundles(base, extra, output)
        self.assertEqual(merged["rows"], 4)
        self.assertTrue(validate_bundle(output)["valid"])
        self.assertEqual((base / "dataset.csv").read_bytes(), original)
        with self.assertRaisesRegex(ValueError, "new version"):
            append_bundles(base, extra, base)

    def test_duplicate_snapshot_rows_are_rejected_instead_of_picking_a_label(self):
        self.fixture()
        rows, events, _ = collect_repository(self.repo, self.url, self.config)
        with self.assertRaisesRegex(ValueError, "Duplicate snapshot"):
            apply_labels([*rows, rows[0]], events, [])

    def test_floating_frequency_survives_csv_round_trip(self):
        self.commit(0, {"a.py": "x=1\n"}, "Add file")
        self.commit(2, {"a.py": "x=2\n"}, "Update value")
        self.commit(150, {"README.md": "observed\n"}, "Document")
        config = {**self.config, "snapshot_dates": ["2020-01-04T00:00:00Z"]}
        rows, events, info = collect_repository(self.repo, self.url, config)
        output = Path(self.temp.name) / "frequency"
        save_dataset(output, rows, events, [], {"config": config, "repositories": [info], "collection_code_sha256": {}})
        self.assertTrue(validate_bundle(output)["valid"])


if __name__ == "__main__":
    unittest.main()
