#!/usr/bin/env python3
"""Fail when a private value from local/site.yml shows up in the repo (the repo is public).

Private values: each kid's name, PC host name, IP and MAC; the network addresses; and the extra words in
private_terms (a family member's name, the home domain, account names). Matching ignores case and needs
word boundaries, so "ben" does not match "bench".

Usage:
  python3 admin/privacy-check.py            tracked files as they are on disk now, plus staged files
  python3 admin/privacy-check.py --history  also every version of every file and every commit message
The git pre-push hook (admin/kidfleet-setup.py apply) runs --history before anything leaves homelab.
Reads KIDFLEET_SITE when set (tests), else local/site.yml. With only the example file there is nothing
private to look for: it says so and exits 0.
"""
import re
import subprocess
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import site_config as sc  # noqa: E402

ROOT = sc.ROOT


def terms(site):
    """The private strings: everything in local/site.yml that names a person, a host or an address."""
    out = set()
    for kid, v in site["kids"].items():
        out |= {kid, v.get("pc"), v.get("ip"), v.get("mac")}
    for key in ("homelab_ip", "kindle_ip", "unifi_url", "wall_url"):
        val = site.get("network", {}).get(key)
        if val:
            out.add(re.sub(r"^https?://", "", val).split("/")[0].split(":")[0])
    out |= set(site.get("private_terms") or [])
    return sorted(t for t in out if t)


def pattern(words):
    return re.compile("|".join(r"(?<![\w.-])%s(?![\w-])" % re.escape(w) for w in words), re.I)


def git(*args, binary=False):
    r = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


ALLOW = []  # exact phrases from privacy_allow in local/site.yml: a real use of a word that is also a name


def scan_text(rx, text, where, hits):
    for n, line in enumerate(text.splitlines(), 1):
        for phrase in ALLOW:
            line = line.replace(phrase, "")
        m = rx.search(line)
        if m:
            hits.append("%s:%d: %r" % (where, n, m.group(0)))


def main(argv):
    src = pathlib.Path(sc.path())
    if src.resolve() == pathlib.Path(sc.EXAMPLE).resolve() or not src.exists():
        print("privacy-check: no local/site.yml, nothing private to look for")
        return 0
    site = sc.load(src)
    ALLOW.extend(site.get("privacy_allow") or [])
    rx = pattern(terms(site))
    hits = []
    files = set(git("ls-files", "-z").split("\0")) | set(git("diff", "--cached", "--name-only", "-z").split("\0"))
    for f in sorted(x for x in files if x):
        p = ROOT / f
        if p.is_file() and not p.is_symlink():
            data = p.read_bytes()
            if b"\0" not in data[:8192]:
                scan_text(rx, data.decode("utf-8", "replace"), f, hits)
    if "--history" in argv:
        seen = set()
        for line in git("rev-list", "--all", "--objects").splitlines():
            sha, _, path = line.partition(" ")
            if not path or sha in seen:
                continue
            seen.add(sha)
            if git("cat-file", "-t", sha).strip() != "blob":
                continue
            data = git("cat-file", "blob", sha, binary=True)
            if b"\0" not in data[:8192]:
                scan_text(rx, data.decode("utf-8", "replace"), "history %s (%s)" % (path, sha[:8]), hits)
        for c in git("rev-list", "--all").split():
            scan_text(rx, git("log", "-1", "--format=%an %ae%n%cn %ce%n%B", c), "commit %s" % c[:8], hits)
    for h in hits[:200]:
        print(h)
    if hits:
        print("privacy-check: FAIL, %d private value(s) found (list above). Use the example values from "
              "site.example.yml instead." % len(hits))
        return 1
    print("privacy-check: PASS (%d files%s)" % (len(files), ", full history" if "--history" in argv else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
