"""Offline test of admin/kidlib.py and the scripts that read a PC over ssh, with a stand-in ssh.
Run: python3 -I ansible/tests/test_kidlib.py"""
import os
import pathlib
import stat
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
os.environ["KIDFLEET_SITE"] = str(ROOT / "site.example.yml")
sys.path.insert(0, str(ROOT / "admin"))
import kidlib  # noqa: E402

tmp = pathlib.Path(tempfile.mkdtemp())

env = tmp / "x.env"
env.write_text("# note\nA=1\n B = two words \nC='q=r'\nD=\"d\"\nE=it's\nno value\n")
assert kidlib.read_env(env) == {"A": "1", "B": "two words", "C": "q=r", "D": "d", "E": "it's"}, kidlib.read_env(env)

assert kidlib.header("plain") == "plain" and kidlib.header("two\r\nlines") == "two lines"
assert kidlib.header("Ada\u2019s").encode("latin-1").decode() == "Ada\u2019s"

secret = tmp / "new/secret.json"
os.umask(0o022)
kidlib.write_private(secret, "1")
kidlib.write_private(secret, "2")
assert secret.read_text() == "2" and stat.S_IMODE(secret.stat().st_mode) == 0o600
assert stat.S_IMODE(secret.parent.stat().st_mode) == 0o700 and [p.name for p in secret.parent.iterdir()] == ["secret.json"]

# A stand-in ssh. SSH_CASE says how the PC behaves.
fake = tmp / "bin"
fake.mkdir()
(fake / "ssh").write_text(r"""#!/usr/bin/env bash
case "$SSH_CASE" in
  off)    exit 255 ;;
  sudo)   echo "sudo: a password is required" >&2; exit 1 ;;
  slow)   exec sleep 20 ;;
esac
cat >/dev/null
case "$*" in
  *"rpm-ostree status"*)
    n=$(cat "$COUNT" 2>/dev/null || echo 0); echo $((n + 1)) > "$COUNT"
    [ "$SSH_CASE" = lost ] && [ "$n" -gt 0 ] && exit 255      # the status can be read once only
    echo '{"deployments":[{"booted":true,"checksum":"abc","version":"1","container-image-reference":"ostree-image-signed:docker://ghcr.io/jessehawkins/kidfleet:latest"}]}' ;;
esac
""")
(fake / "ssh").chmod(0o755)
os.environ["PATH"] = "%s:%s" % (fake, os.environ["PATH"])


def problem(case, **kw):
    os.environ["SSH_CASE"] = case
    return kidlib.ssh_problem(kidlib.ssh_run("kidpc-ben", "true", "", **kw))


assert problem("on") == "" and problem("off") == "not reachable" and problem("slow", timeout=0.3) == "not reachable"
assert problem("sudo") == "FAILED: sudo: a password is required"


def sync(case):
    count = tmp / ("count-" + case)
    r = subprocess.run(["bash", str(ROOT / "admin/kidpc-sync.sh"), "kidpc-ben"], capture_output=True, text=True, timeout=30,
                       env=dict(os.environ, SSH_CASE=case, COUNT=str(count), SUDO_PW="x", BUSY_RETRIES="1", BUSY_WAIT="0"))
    return r.returncode, r.stdout


code, out = sync("on")
assert code == 0 and "PASS  kidpc-ben: up to date" in out, out
code, out = sync("lost")
assert code == 1 and "could not read rpm-ostree status" in out and "lockstep" not in out, out

r = subprocess.run(["bash", str(ROOT / "admin/kidpc-wake.sh")], capture_output=True, env=dict(os.environ, KIDFLEET_SITE="/none"))
assert r.returncode != 0, "no site file: the wake script must fail"
r = subprocess.run([sys.executable, str(ROOT / "admin/kidpc-state.py"), "kidpc-ben"], capture_output=True, text=True)
assert r.returncode == 1 and "unknown kid kidpc-ben (use: " in r.stderr, r.stderr
print("kidlib tests: PASS")
