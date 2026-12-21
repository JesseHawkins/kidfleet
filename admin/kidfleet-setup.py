#!/usr/bin/env python3
"""Personalize a kidfleet clone for one home LAN. Everything it writes is under local/ or .git/ (never committed).

  python3 admin/kidfleet-setup.py init     create local/site.yml from site.example.yml (0600); then edit it
  python3 admin/kidfleet-setup.py apply    from local/site.yml: write local/wall.env, install the git
                                           pre-push privacy hook, check that each PC name resolves to its IP
  python3 admin/kidfleet-setup.py show     print the settings in use (kids, PCs, admin account), no secrets

After apply: install the homelab timers with `bash admin/kidpc-schedule-timer.sh install`
and start the wall server with `docker compose -f admin/wall/docker-compose.yml up -d`.
"""
import os
import pathlib
import shutil
import socket
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# This tool must also run before local/site.yml exists. Then it uses the example settings.
if not os.environ.get("KIDFLEET_SITE") and not (HERE.parent / "local/site.yml").exists():
    os.environ["KIDFLEET_SITE"] = str(HERE.parent / "site.example.yml")
import site_config as sc  # noqa: E402

ROOT = sc.ROOT
HOOK_MARK = "Installed by admin/kidfleet-setup.py"
# Worktrees share this hook but have no local/ of their own, so the settings come from the main clone.
HOOK = """#!/bin/sh
# %s: block a push that carries a private value from local/site.yml.
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
KIDFLEET_SITE="$main/local/site.yml"
export KIDFLEET_SITE
[ -r "$KIDFLEET_SITE" ] || { echo "pre-push: cannot read $KIDFLEET_SITE, push stopped" >&2; exit 1; }
exec python3 -I "$(git rev-parse --show-toplevel)/admin/privacy-check.py" --history --require-site
""" % HOOK_MARK


def install_hook(repo=ROOT):
    """Install the pre-push hook. A hook that this script did not write stays; returns False then."""
    hook = pathlib.Path(subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push"],
        check=True, capture_output=True, text=True).stdout.strip())
    if hook.exists() and HOOK_MARK not in hook.read_text(errors="replace"):
        print("CHECK  %s is not ours and was not replaced. Call admin/privacy-check.py --history "
              "--require-site from it." % hook)
        return False
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(HOOK)
    hook.chmod(0o755)
    print("installed %s (privacy-check --history before every push)" % hook)
    return True


def init():
    if sc.LOCAL.exists():
        print("%s exists; not touched" % sc.LOCAL)
        return 0
    sc.LOCAL.parent.mkdir(mode=0o700, exist_ok=True)
    shutil.copyfile(sc.EXAMPLE, sc.LOCAL)
    os.chmod(sc.LOCAL, 0o600)
    print("wrote %s: put in your kids, PCs, addresses and private_terms, then run: %s apply" % (sc.LOCAL, sys.argv[0]))
    return 0


def apply():
    if not sc.LOCAL.exists():
        sys.exit("no local/site.yml: run init first")
    site = sc.load(sc.LOCAL)
    # local/ holds the secrets and the kids' data: other accounts on this computer have no business there.
    for d in (sc.LOCAL.parent, sc.LOCAL.parent / "state"):
        if d.exists():
            os.chmod(d, 0o700)
    wall = ROOT / "local/wall.env"
    wall.write_text("# From local/site.yml by admin/kidfleet-setup.py. The only client the wall server answers.\n"
                    "WALL_CLIENT_IP=%s\n" % site["network"]["kindle_ip"])
    print("wrote %s" % wall)
    bad = 0 if install_hook() else 1
    for kid, v in site["kids"].items():
        try:
            ip = socket.gethostbyname(v["pc"])
        except OSError:
            ip = None
        ok = ip == v["ip"]
        bad += not ok
        print("%-6s %-12s %-15s %s" % ("ok" if ok else "CHECK", v["pc"], ip or "no DNS answer", "" if ok else "(site.yml says %s)" % v["ip"]))
    return 1 if bad else 0


def show():
    print("settings: %s" % sc.path())
    print("admin account: %s" % sc.ADMIN)
    for kid, host in sc.PCS.items():
        print("kid %-8s PC %-14s %s" % (kid, host, sc.IPS[kid]))
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit({"init": init, "apply": apply, "show": show}.get(cmd, lambda: sys.exit(__doc__))())
