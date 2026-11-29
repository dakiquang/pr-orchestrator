"""ci_check decides CI on the exact head; only the gh transport is a stand-in."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "pr-orchestrator" / "scripts" / "ci_check.py"
HEAD = "a" * 40


def check_run(name, status="completed", conclusion="success", started_at="2026-11-28T10:00:00Z"):
    return {"name": name, "status": status, "conclusion": conclusion, "head_sha": HEAD, "started_at": started_at}


def workflow_run(name, status="completed", conclusion="success", run_number=1, event="pull_request",
                 created_at="2026-11-28T10:00:00Z"):
    return {"id": run_number, "name": name, "workflow_id": 11, "event": event, "run_number": run_number,
            "created_at": created_at, "status": status, "conclusion": conclusion, "head_sha": HEAD}


def pr(rollup, state="OPEN", head=HEAD):
    return {"state": state, "headRefOid": head, "baseRefName": "main", "statusCheckRollup": rollup}


GREEN_ROLLUP = [{"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}]


class CICheckTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(f"#!/bin/sh\nexec {sys.executable!s} {ROOT / 'tests' / 'fake_gh.py'!s} \"$@\"\n")
        gh.chmod(0o755)
        self.env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])
        self.env.pop("GH_TOKEN", None)
        self.env.pop("GITHUB_TOKEN", None)

    def run_check(self, scenario, *extra):
        path = self.tmp / "scenario.json"
        path.write_text(json.dumps(scenario))
        env = dict(self.env, FAKE_GH_SCENARIO=str(path))
        proc = subprocess.run([sys.executable, str(SCRIPT), "--repo", "owner/repo", "--pr", "7", "--head", HEAD,
                               *extra], capture_output=True, text=True, env=env, timeout=30)
        return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else None, proc

    def test_completed_failed_workflow_fails_even_when_the_rollup_is_green(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")],
                                          "workflow_runs": [workflow_run("test"),
                                                            workflow_run("lint", conclusion="startup_failure")]})
        self.assertEqual((code, result["status"]), (1, "failed"))
        self.assertTrue(any("lint" in reason for reason in result["reasons"]))

    def test_failed_check_run_on_the_head_fails(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP),
                                          "check_runs": [check_run("test", conclusion="failure")]})
        self.assertEqual((code, result["status"]), (1, "failed"))

    def test_unfinished_workflow_is_pending(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")],
                                          "workflow_runs": [workflow_run("test", status="in_progress",
                                                                         conclusion=None)]})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_no_checks_at_all_is_no_checks_not_success(self):
        code, result, _ = self.run_check({"pr": pr([])})
        self.assertEqual((code, result["status"]), (2, "no_checks"))

    def test_a_workflow_waiting_for_maintainer_approval_is_not_a_failure(self):
        code, result, _ = self.run_check({"pr": pr([]), "workflow_runs": [workflow_run("ci", conclusion="action_required")]})
        self.assertEqual((code, result["status"]), (2, "awaiting_approval"), result)
        self.assertTrue(any("approv" in reason for reason in result["reasons"]))

    def test_a_real_failure_beside_a_pending_approval_still_fails(self):
        code, result, _ = self.run_check({
            "pr": pr(GREEN_ROLLUP), "check_runs": [check_run("lint", conclusion="failure")],
            "workflow_runs": [workflow_run("ci", conclusion="action_required")]})
        self.assertEqual((code, result["status"]), (1, "failed"))

    def test_a_check_run_asking_for_action_is_a_failure_not_an_approval(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("security", conclusion="action_required")]})
        self.assertEqual((code, result["status"]), (1, "failed"))

    def test_only_skipped_checks_are_pending(self):
        skipped = [{"__typename": "CheckRun", "name": "test", "status": "COMPLETED", "conclusion": "SKIPPED"}]
        code, result, _ = self.run_check({"pr": pr(skipped), "check_runs": [check_run("test", conclusion="skipped")]})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_skipped_beside_success_is_success(self):
        rollup = GREEN_ROLLUP + [{"__typename": "CheckRun", "name": "docs", "status": "COMPLETED",
                                  "conclusion": "SKIPPED"}]
        code, result, _ = self.run_check({"pr": pr(rollup), "check_runs": [check_run("test")],
                                          "workflow_runs": [workflow_run("test")]})
        self.assertEqual((code, result["status"]), (0, "success"))
        self.assertEqual(result["head"], HEAD)

    def test_legacy_status_without_actions_is_success(self):
        rollup = [{"__typename": "StatusContext", "context": "ci/legacy", "state": "SUCCESS"}]
        code, result, _ = self.run_check({"pr": pr(rollup)})
        self.assertEqual((code, result["status"]), (0, "success"))

    def test_expected_legacy_status_is_pending(self):
        rollup = GREEN_ROLLUP + [{"__typename": "StatusContext", "context": "required", "state": "EXPECTED"}]
        code, result, _ = self.run_check({"pr": pr(rollup), "check_runs": [check_run("test")]})
        self.assertEqual((code, result["status"]), (2, "pending"))

    def test_moved_head_is_head_moved_and_closed_pr_is_not_open(self):
        for scenario, status in (({"pr": pr(GREEN_ROLLUP, head="b" * 40)}, "head_moved"),
                                 ({"pr": pr(GREEN_ROLLUP, state="CLOSED")}, "not_open"),
                                 ({"pr": pr(GREEN_ROLLUP, state="MERGED")}, "not_open")):
            with self.subTest(pr=scenario["pr"]):
                code, result, _ = self.run_check(scenario)
                self.assertEqual((code, result["status"]), (3, status))

    def test_a_superseded_cancelled_run_does_not_fail_a_newer_green_run(self):
        rollup = [{"__typename": "CheckRun", "name": "test", "workflowName": "ci", "status": "COMPLETED",
                   "conclusion": "CANCELLED", "startedAt": "2026-11-28T10:00:00Z"},
                  {"__typename": "CheckRun", "name": "test", "workflowName": "ci", "status": "COMPLETED",
                   "conclusion": "SUCCESS", "startedAt": "2026-11-28T10:05:00Z"}]
        code, result, _ = self.run_check({
            "pr": pr(rollup),
            "check_runs": [check_run("test", conclusion="cancelled", started_at="2026-11-28T10:00:00Z"),
                           check_run("test", started_at="2026-11-28T10:05:00Z")],
            "workflow_runs": [workflow_run("ci", conclusion="cancelled", run_number=1),
                              workflow_run("ci", run_number=2, created_at="2026-11-28T10:05:00Z")]})
        self.assertEqual((code, result["status"]), (0, "success"), result)

    def test_the_newest_failed_run_still_fails(self):
        code, result, _ = self.run_check({
            "pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")],
            "workflow_runs": [workflow_run("ci", run_number=1),
                              workflow_run("ci", conclusion="failure", run_number=2,
                                           created_at="2026-11-28T10:05:00Z")]})
        self.assertEqual((code, result["status"]), (1, "failed"))

    def test_gh_user_keeps_the_configured_github_host(self):
        log = self.tmp / "calls.jsonl"
        self.env["GH_HOST"] = "github.example.com"
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")],
                                          "log": str(log)}, "--gh-user", "someone")
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(code, 0, result)
        self.assertIn("github.example.com", calls[0]["args"])
        self.assertTrue(all(call["host"] == "github.example.com" for call in calls))

    def test_a_token_across_the_error_cut_is_still_redacted(self):
        secret = "tok-" + "x" * 60
        padding = "e" * 470
        code, result, proc = self.run_check(
            {"pr": pr(GREEN_ROLLUP), "token": secret,
             "fail": {"pr view": {"code": 1, "stderr": "$GH_TOKEN" + padding}}},
            "--gh-user", "someone")
        self.assertEqual(code, 4)
        self.assertNotIn(secret[-20:], proc.stdout + proc.stderr)


    def test_gh_failure_is_a_tool_error(self):
        code, result, _ = self.run_check({"pr": pr(GREEN_ROLLUP), "fail": {"pr view": {"code": 1,
                                                                                      "stderr": "HTTP 502"}}})
        self.assertEqual((code, result["status"]), (4, "tool_error"))
        self.assertIn("HTTP 502", " ".join(result["reasons"]))

    def test_gh_user_token_reaches_gh_but_never_the_output(self):
        log = self.tmp / "calls.jsonl"
        secret = "private-token-value-123"
        code, result, proc = self.run_check(
            {"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")], "token": secret, "log": str(log),
             "fail": {"api repos/owner/repo/actions/runs?head_sha=" + HEAD + "&per_page=100":
                      {"code": 1, "stderr": "denied for $GH_TOKEN"}}},
            "--gh-user", "someone")
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(calls[0]["args"][:2], ["auth", "token"])
        self.assertTrue(all(call["token"] == secret for call in calls[1:]))
        self.assertNotIn(secret, proc.stdout + proc.stderr)

    def test_actions_failure_is_a_tool_error_and_redacts_the_token(self):
        secret = "private-token-value-456"
        code, result, proc = self.run_check(
            {"pr": pr(GREEN_ROLLUP), "check_runs": [check_run("test")], "token": secret,
             "fail": {"api repos/owner/repo/actions/runs?head_sha=" + HEAD + "&per_page=100":
                      {"code": 1, "stderr": "denied for $GH_TOKEN"}}},
            "--gh-user", "someone")
        self.assertEqual((code, result["status"]), (4, "tool_error"))
        self.assertNotIn(secret, proc.stdout + proc.stderr)
        self.assertIn("[REDACTED]", " ".join(result["reasons"]))


if __name__ == "__main__":
    unittest.main()
