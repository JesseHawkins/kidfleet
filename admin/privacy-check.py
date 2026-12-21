#!/usr/bin/env python3
"""Fail when a private value from local/site.yml shows up in the repo (the repo is public).

Private values: each kid's name, PC host name, IP and MAC; the network addresses; and the extra words in
private_terms (a family member's name, the home domain, account names). Matching ignores case. A value
counts when no letter or digit touches it: "ben" is found in "ben_notes", "app-ben" and "bens", not in
"bench". Addresses are also found with dashes, and percent-encoded text is decoded first.

Usage:
  python3 admin/privacy-check.py            tracked files on disk, staged content, and all their paths
  python3 admin/privacy-check.py --history  also every version of every file, commit, branch and tag
  ... --require-site                        fail when there are no private values to look for (the hook)

The git pre-push hook (admin/kidfleet-setup.py apply) runs --history --require-site before anything
leaves homelab. Reads KIDFLEET_SITE when set (the hook and the tests set it), else local/site.yml.
Without --require-site a clone with only the example file passes: there is nothing private to look for.

Limit: in binary files (images) only values of 6 or more characters are searched, because short names
match random bytes. Look at new images yourself.
"""
import argparse
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# This tool must also run before local/site.yml exists. Then it uses the example settings.
if not os.environ.get("KIDFLEET_SITE") and not (HERE.parent / "local/site.yml").exists():
    os.environ["KIDFLEET_SITE"] = str(HERE.parent / "site.example.yml")
import site_config as sc  # noqa: E402

ROOT = sc.ROOT
BINARY_MIN = 6  # shortest value to search for in binary data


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


def variants(word):
    """The word, plus the dash and no-separator forms of a MAC and the dash form of an IP."""
    if re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", word, re.I):
        return [word, word.replace(":", "-"), word.replace(":", "")]
    if re.fullmatch(r"\d+(?:\.\d+){3}", word):
        return [word, word.replace(".", "-")]
    return [word]


class Pattern:
    """Finds any of the words. A plain substring test comes first: it is far faster than the regex."""

    def __init__(self, words):
        self.forms = sorted({v.lower() for w in words for v in variants(w)}, key=len, reverse=True)
        # An optional "s" finds the plural.
        self.rx = re.compile(r"(?<![A-Za-z0-9])(?:%s)s?(?![A-Za-z0-9])" % "|".join(map(re.escape, self.forms)), re.I)

    def _search(self, text):
        low = text.lower()
        return self.rx.search(text) if any(f in low for f in self.forms) else None

    def search(self, text):
        return self._search(text) or (self._search(urllib.parse.unquote(text)) if "%" in text else None)


class Scanner:
    """Collects every place that holds a private value."""

    def __init__(self, site):
        words = terms(site)
        self.rx = Pattern(words)
        self.rx_binary = Pattern([w for w in words if len(w) >= BINARY_MIN])
        self.allow = site.get("privacy_allow") or []  # exact phrases: a real use of a word that is also a name
        self.hits = []

    def text(self, text, where, rx=None):
        rx = rx or self.rx
        if not rx.search(text):  # the usual case: one search per file, not one per line
            return
        for n, line in enumerate(text.splitlines(), 1):
            for phrase in self.allow:
                line = line.replace(phrase, "")
            m = rx.search(line)
            if m:
                self.hits.append("%s:%d: %r" % (where, n, m.group(0)))

    def data(self, data, where):
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            self.text(data.decode("utf-16", "replace"), where)
        elif b"\0" in data[:8192]:
            self.text(data.decode("latin-1"), where, self.rx_binary)
        else:
            self.text(data.decode("utf-8", "replace"), where)


def git(*args, stdin=None):
    """Output of a git command. A failed command stops the check: no answer must not look like no hits."""
    r = subprocess.run(["git", "-C", str(ROOT), *args], input=stdin, capture_output=True)
    if r.returncode:
        sys.exit("privacy-check: FAIL, git %s: %s" % (args[0], r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout


def names(*args):
    return [f for f in git(*args).decode("utf-8", "replace").split("\0") if f]


def scan_tree(scan):
    """Tracked files on disk, staged content (it can differ from the disk), and the paths. Returns the count."""
    tracked = names("ls-files", "-z")
    if not tracked:
        sys.exit("privacy-check: FAIL, git lists no tracked files")
    for f in tracked:
        scan.text(f, "file name")
        p = ROOT / f
        if p.is_file() and not p.is_symlink():
            scan.data(p.read_bytes(), f)
    for f in names("diff", "--cached", "--name-only", "--diff-filter=d", "-z"):
        scan.data(git("show", ":" + f), "staged " + f)
    return len(tracked)


def scan_history(scan):
    """Every blob, path, commit (message and people), branch name and tag that a push could publish."""
    paths = {}
    for line in git("rev-list", "--all", "--objects").decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition(" ")
        if path:
            paths.setdefault(sha, path)
            scan.text(path, "history file name")
    # One cat-file process for all objects: "<sha> <type> <size>\n<data>\n" for each.
    out, pos = git("cat-file", "--batch", stdin="".join(s + "\n" for s in paths).encode()), 0
    while pos < len(out):
        end = out.index(b"\n", pos)
        sha, kind, size = out[pos:end].decode().split()
        if kind == "blob":
            scan.data(out[end + 1:end + 1 + int(size)], "history %s (%s)" % (paths[sha], sha[:8]))
        pos = end + 1 + int(size) + 1
    for entry in git("log", "--all", "-z", "--format=%h%n%an <%ae>%n%cn <%ce>%n%B").decode("utf-8", "replace").split("\0"):
        sha, _, body = entry.partition("\n")
        scan.text(body, "commit " + sha)
    scan.text(git("for-each-ref", "--format=%(refname)%0a%(if:equals=tag)%(objecttype)%(then)%(contents)%(end)")
              .decode("utf-8", "replace"), "branch or tag")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--require-site", action="store_true")
    args = ap.parse_args(argv)
    src = pathlib.Path(sc.path())
    if src.resolve() == pathlib.Path(sc.EXAMPLE).resolve() or not src.exists():
        print("privacy-check: %sno local/site.yml, nothing private to look for" % ("FAIL, " if args.require_site else ""))
        return 1 if args.require_site else 0
    scan = Scanner(sc.load(src))
    count = scan_tree(scan)
    if args.history:
        scan_history(scan)
    for h in scan.hits[:200]:
        print(h)
    if scan.hits:
        print("privacy-check: FAIL, %d private value(s) found (list above). Use the example values from "
              "site.example.yml instead." % len(scan.hits))
        return 1
    print("privacy-check: PASS (%d files%s)" % (count, ", full history" if args.history else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
