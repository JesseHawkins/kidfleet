#!/usr/bin/env python3
"""Offline test of admin/kidpc-build-check.py: which build states raise an alert."""
import datetime
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ADMIN = pathlib.Path(__file__).resolve().parents[2] / "admin"
spec = importlib.util.spec_from_file_location("build_check", ADMIN / "kidpc-build-check.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)
NOW = datetime.datetime.now(datetime.timezone.utc)


def run(hours, conclusion="success", event="schedule"):
    return {"run_number": 7, "html_url": "https://example.com/7", "conclusion": conclusion, "event": event,
            "run_started_at": (NOW - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def check(ok, what):
    if not ok:
        sys.exit("FAIL: " + what)


check(bc.problem([run(4)], NOW) is None, "fresh green build is healthy")
check("failure" in bc.problem([run(4, "failure"), run(20)], NOW), "newest build failed")
check(bc.problem([run(1), run(4, "failure")], NOW) is None, "fixed by a later build")
check("No image build for 30 hours" in bc.problem([run(30)], NOW), "no build for too long")
check("No finished" in bc.problem([], NOW), "no builds at all")
check(bc.problem([run(1, "failure", "pull_request"), run(4)], NOW) is None, "a pull request does not count")


def script(url):
    return subprocess.run([sys.executable, str(ADMIN / "kidpc-build-check.py")], capture_output=True, text=True,
                          env={**os.environ, "KIDPC_BUILD_API": url})


with tempfile.TemporaryDirectory() as d:
    f = pathlib.Path(d, "runs.json")
    for runs, code in ([run(4)], 0), ([run(4, "failure")], 1):
        f.write_text(json.dumps({"workflow_runs": runs}))
        r = script(f.as_uri())
        check(r.returncode == code, "exit code %d: %s" % (code, r.stdout + r.stderr))
    check("Runbook" in r.stdout, "the alert names the runbook")
print("build check: PASS")
