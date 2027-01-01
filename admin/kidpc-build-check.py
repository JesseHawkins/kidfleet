#!/usr/bin/env python3
"""Check the nightly image build on GitHub (#59). Exit 0: healthy. Exit 1: a problem, one line says what.

Problem: the newest finished build of main is not green, or the last green one is older than MAX_AGE hours
(GitHub stops scheduled builds after 60 days with no repo activity).
Runs daily from kidpc-build-check.timer. The unit's OnFailure= sends the output to the homelab's infra topic.
Reads the public GitHub API without a login: a timer has no access to the gh keyring.
"""
import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
MAX_AGE = 26        # hours. The timer runs at 12:00; a normal nightly build is done by then
RUNBOOK = 'Runbook: docs/handover.md, "When the image build fails"'


def api_url():
    """The runs of build.yml in the repo that this clone came from."""
    remote = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"],
                            capture_output=True, text=True, check=True).stdout.strip()
    repo = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", remote).group(1)
    return "https://api.github.com/repos/%s/actions/workflows/build.yml/runs?branch=main&status=completed&per_page=30" % repo


def fetch(url, tries=3):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "kidfleet"}), timeout=15) as r:
                return json.load(r)["workflow_runs"]
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(5)


def problem(runs, now):
    """The problem as text, or None. Runs are newest first. A fork's pull request can also come from a branch "main"."""
    runs = [r for r in runs if r["event"] != "pull_request"]
    if not runs:
        return "No finished image build of main found."
    if runs[0]["conclusion"] != "success":
        return "Image build #%d: %s. %s" % (runs[0]["run_number"], runs[0]["conclusion"], runs[0]["html_url"])
    start = datetime.datetime.fromisoformat(runs[0]["run_started_at"].replace("Z", "+00:00"))
    age = (now - start).total_seconds() / 3600
    if age > MAX_AGE:
        return "No image build for %d hours. Last one: #%d. %s" % (age, runs[0]["run_number"], runs[0]["html_url"])
    return None


def main():
    try:
        bad = problem(fetch(os.environ.get("KIDPC_BUILD_API") or api_url()), datetime.datetime.now(datetime.timezone.utc))
    except OSError as e:
        bad = "Cannot read the build status from GitHub: %s" % e
    if bad:
        print("%s\nThe PCs keep the last good image. %s" % (bad, RUNBOOK))
        return 1
    print("Image build: healthy")
    return 0


if __name__ == "__main__":
    sys.exit(main())
