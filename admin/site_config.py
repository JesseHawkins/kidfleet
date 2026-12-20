"""Site settings for every homelab tool: kids, their PCs, the admin account, addresses, secret paths.

Real values live in local/site.yml (gitignored). Without it, site.example.yml (neutral values) is used,
so a fresh clone, the tests and CI run without private data. KIDFLEET_SITE=<file> overrides both.

    sys.path.insert(0, str(ROOT / "admin")); import site_config as sc
    sc.PCS     {"ben": "kidpc-ben", ...}  kid -> PC host name, in file order
    sc.KIDS    ("ben", ...)
    sc.ADMIN   "admin"                    the SSH and sudo account on the PCs
    sc.ssh(host)                          "admin@kidpc-ben"
"""
import os
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "site.example.yml"
LOCAL = ROOT / "local/site.yml"


def path():
    """The settings file in use."""
    if os.environ.get("KIDFLEET_SITE"):
        return pathlib.Path(os.environ["KIDFLEET_SITE"])
    return LOCAL if LOCAL.exists() else EXAMPLE


def load(p=None):
    with open(p or path(), encoding="utf-8") as f:
        site = yaml.safe_load(f)
    for key in ("admin_user", "kids", "network", "secrets"):
        if key not in site:
            raise SystemExit("%s: missing key %r (see site.example.yml)" % (p or path(), key))
    return site


SITE = load()
ADMIN = SITE["admin_user"]
PARENTS = SITE.get("parents") or []
PCS = {kid: v["pc"] for kid, v in SITE["kids"].items()}
KIDS = tuple(PCS)
IPS = {kid: v["ip"] for kid, v in SITE["kids"].items()}
MACS = {kid: v.get("mac") for kid, v in SITE["kids"].items()}
NET = SITE["network"]
SECRETS = SITE["secrets"]


def ssh(host):
    """user@host for ssh to a kid PC."""
    return "%s@%s" % (ADMIN, host)


def parents_text():
    """'Parent One and Parent Two' for messages."""
    return " and ".join(PARENTS) if PARENTS else "the parents"


if __name__ == "__main__":
    # For shell scripts:  python3 admin/site_config.py pcs|kids|admin|macs|ips|path
    import sys
    what = sys.argv[1] if len(sys.argv) > 1 else "path"
    print({"pcs": " ".join(PCS.values()), "kids": " ".join(KIDS), "admin": ADMIN, "path": str(path()),
           "macs": " ".join(m for m in MACS.values() if m), "ips": " ".join(IPS.values())}[what])
