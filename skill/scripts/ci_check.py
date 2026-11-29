#!/usr/bin/env python3
"""Decide a pull request's CI on its exact head, read-only.

Reads the PR's status rollup, the check runs of the head commit and the GitHub Actions runs of the head commit,
including each run's conclusion: a workflow that fails before creating jobs (startup failure) has no check in the
rollup, so the rollup alone can look green.

Only the newest run of each workflow and the newest check of each name count: a run replaced on the same head (for
example cancelled by a newer run) does not decide CI.

Prints one JSON object and exits 0 success, 1 failed, 2 not decided yet (`pending`: checks still running, or nothing
succeeded yet such as only skipped checks; `awaiting_approval`: a GitHub Actions run waits for a maintainer to approve
it; `no_checks`: nothing reported for this head),
3 head moved (`head_moved`) or PR not open (`not_open`), 4 tool error. Never writes to GitHub and never retries.
"""

import argparse
import json
import os
import subprocess
import sys


OK = {"SUCCESS", "SKIPPED", "NEUTRAL"}
WAITING = {"PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS", "WAITING", "REQUESTED"}
APPROVAL = {"ACTION_REQUIRED"}  # e.g. a fork's workflow waiting for a maintainer to approve the run
EXIT = {"success": 0, "failed": 1, "pending": 2, "awaiting_approval": 2, "no_checks": 2,
        "head_moved": 3, "not_open": 3, "tool_error": 4}
TIMEOUT = 60


class ToolError(Exception):
    pass


def redact(text, secrets):
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    return text


def gh(args, env, secrets):
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True, env=env, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ToolError(f"gh {' '.join(args[:2])}: {redact(str(error), secrets)}") from None
    if proc.returncode:
        detail = redact((proc.stderr or proc.stdout).strip(), secrets)[-500:]
        raise ToolError(f"gh {' '.join(args[:2])} exited {proc.returncode}: {detail}")
    return proc.stdout


def json_lines(text, what):
    try:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    except ValueError:
        raise ToolError(f"{what}: response is not JSON lines") from None


def newest(entries, key, order):
    """Keep the newest entry per key; on a tie the later entry in the response wins."""
    kept = {}
    for entry in entries:
        group = key(entry)
        if group not in kept or order(entry) >= order(kept[group]):
            kept[group] = entry
    return list(kept.values())


def rollup_items(rollup):
    items = []
    statuses = [entry for entry in rollup or [] if entry.get("__typename") == "StatusContext" or "context" in entry]
    checks = [entry for entry in rollup or [] if entry not in statuses]
    for entry in newest(statuses, lambda e: e.get("context"), lambda e: str(e.get("startedAt") or "")):
        items.append({"source": "status", "name": entry.get("context"), "result": str(entry.get("state") or "")})
    for entry in newest(checks, lambda e: (e.get("workflowName"), e.get("name")),
                        lambda e: str(e.get("startedAt") or e.get("completedAt") or "")):
        done = str(entry.get("status") or "").upper() == "COMPLETED"
        items.append({"source": "rollup", "name": entry.get("name"),
                      "result": str(entry.get("conclusion") or "") if done else "PENDING"})
    return items


def api_items(entries, source):
    items = []
    for entry in entries:
        done = str(entry.get("status") or "").lower() == "completed"
        # A completed run without a conclusion is not evidence of success.
        result = str(entry.get("conclusion") or "NONE") if done else "PENDING"
        items.append({"source": source, "name": entry.get("name"), "result": result})
    return items


def decide(items):
    for item in items:
        item["result"] = item["result"].upper() or "PENDING"
    def awaiting(item):  # only an Actions run waits for approval; an app's check asking for action is a failure
        return item["source"] == "workflow_run" and item["result"] in APPROVAL

    failed = [item for item in items if item["result"] not in OK | WAITING and not awaiting(item)]
    if failed:
        return "failed", [f"{item['source']} {item['name']}: {item['result']}" for item in failed]
    approval = [item for item in items if awaiting(item)]
    if approval:
        return "awaiting_approval", [f"{item['source']} {item['name']}: waiting for a maintainer to approve the run"
                                     for item in approval]
    waiting = [item for item in items if item["result"] in WAITING]
    if waiting:
        return "pending", [f"{item['source']} {item['name']}: {item['result']}" for item in waiting]
    if not items:
        return "no_checks", ["the repository reported no checks or workflow runs for this head"]
    if not any(item["result"] == "SUCCESS" for item in items):
        return "pending", ["no successful check reported for this head"]
    return "success", []


def check(repo, number, head, gh_user):
    env = dict(os.environ)
    secrets = [env.get("GH_TOKEN", ""), env.get("GITHUB_TOKEN", "")]
    if gh_user:
        host = env.get("GH_HOST") or "github.com"
        env.pop("GH_TOKEN", None)
        env.pop("GITHUB_TOKEN", None)
        env["GH_HOST"] = host
        token = gh(["auth", "token", "--hostname", host, "--user", gh_user], env, secrets).strip()
        if not token:
            raise ToolError(f"gh auth token: no token for {gh_user}")
        env["GH_TOKEN"] = token
        secrets.append(token)
    raw = gh(["pr", "view", str(number), "--repo", repo, "--json", "state,headRefOid,baseRefName,statusCheckRollup"],
             env, secrets)
    try:
        pr = json.loads(raw)
    except ValueError:
        raise ToolError("gh pr view: response is not JSON") from None
    result = {"status": None, "head": head, "pr_state": pr.get("state"), "pr_head": pr.get("headRefOid"),
              "items": [], "reasons": []}
    if pr.get("state") != "OPEN":
        result.update(status="not_open", reasons=[f"PR is {pr.get('state')}; nothing left to merge"])
        return result
    if pr.get("headRefOid") != head:
        result.update(status="head_moved",
                      reasons=[f"PR head is {pr.get('headRefOid')}; reviewed head is {head}"])
        return result
    items = rollup_items(pr.get("statusCheckRollup"))
    runs = gh(["api", f"repos/{repo}/commits/{head}/check-runs?per_page=100", "--paginate", "--jq",
               ".check_runs[] | {name, status, conclusion, head_sha, started_at} | @json"], env, secrets)
    runs = newest(json_lines(runs, "check runs"), lambda e: e.get("name"), lambda e: str(e.get("started_at") or ""))
    items += api_items(runs, "check_run")
    workflows = gh(["api", f"repos/{repo}/actions/runs?head_sha={head}&per_page=100", "--paginate", "--jq",
                    ".workflow_runs[] | {id, name, workflow_id, event, run_number, created_at, status, conclusion,"
                    " head_sha} | @json"], env, secrets)
    workflows = newest(json_lines(workflows, "workflow runs"),
                       lambda e: (e.get("workflow_id") or e.get("name"), e.get("event")),
                       lambda e: (e.get("run_number") or 0, str(e.get("created_at") or "")))
    items += api_items(workflows, "workflow_run")
    status, reasons = decide(items)
    result.update(status=status, items=items, reasons=reasons)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", required=True, help="the reviewed head SHA")
    parser.add_argument("--gh-user", default="", help="gh login whose token is used, for this process only")
    args = parser.parse_args(argv)
    try:
        result = check(args.repo, args.pr, args.head, args.gh_user)
    except ToolError as error:
        result = {"status": "tool_error", "head": args.head, "items": [], "reasons": [str(error)]}
    print(json.dumps(result, ensure_ascii=False))
    return EXIT[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
