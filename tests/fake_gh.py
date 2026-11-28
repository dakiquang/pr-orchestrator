"""A stand-in `gh` for ci_check tests. The scenario is a JSON file named by FAKE_GH_SCENARIO:

- pr: object printed for `gh pr view`
- check_runs, workflow_runs: lists printed one JSON object per line for the matching `gh api` call
- token: printed for `gh auth token`
- fail: {"<first two args>": {"code": N, "stderr": "..."}} makes that call fail
- log: optional path; every call's args and GH_TOKEN presence are appended as JSON lines
"""

import json
import os
import sys


def main():
    args = sys.argv[1:]
    scenario = json.loads(open(os.environ["FAKE_GH_SCENARIO"], encoding="utf-8").read())
    if scenario.get("log"):
        with open(scenario["log"], "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"args": args, "token": os.environ.get("GH_TOKEN"),
                                     "host": os.environ.get("GH_HOST")}) + "\n")
    key = " ".join(args[:2])
    failure = scenario.get("fail", {}).get(key)
    if failure:
        sys.stderr.write(failure.get("stderr", "fake failure").replace("$GH_TOKEN", os.environ.get("GH_TOKEN", "")))
        return failure.get("code", 1)
    if key == "auth token":
        print(scenario.get("token", "fake-token"))
    elif key == "pr view":
        print(json.dumps(scenario["pr"]))
    elif args[:1] == ["api"] and "/check-runs" in args[1]:
        for item in scenario.get("check_runs", []):
            print(json.dumps(item))
    elif args[:1] == ["api"] and "/actions/runs" in args[1]:
        for item in scenario.get("workflow_runs", []):
            print(json.dumps(item))
    else:
        sys.stderr.write("unexpected gh call: " + key + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
