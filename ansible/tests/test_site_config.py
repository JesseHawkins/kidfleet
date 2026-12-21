"""Offline test: without a settings file every live tool and playbook stops. None falls back to the example kids.
Run: python3 -I ansible/tests/test_site_config.py"""
import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
MESSAGE = "cannot read the site settings"
# These two run before local/site.yml exists.
SETUP = {"kidfleet-setup.py", "privacy-check.py"}
CLEAN = {k: v for k, v in os.environ.items() if k != "KIDFLEET_SITE"}

with tempfile.TemporaryDirectory() as d:
    # A clone without local/. Stand-ins for ssh and wol write a mark: no tool may get that far.
    d = pathlib.Path(d)
    repo, fake, mark = d / "repo", d / "bin", d / "reached"
    for part in ("admin", "ansible"):
        shutil.copytree(ROOT / part, repo / part, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "site.example.yml", repo)
    fake.mkdir()
    for name in ("ssh", "wol", "curl"):
        (fake / name).write_text('#!/bin/sh\necho "$0 $*" >> "%s"\nexit 255\n' % mark)
        (fake / name).chmod(0o755)
    env = dict(CLEAN, PATH="%s:%s" % (fake, os.environ["PATH"]), HOME=str(d), SUDO_PW="x")

    def run(*cmd, cwd=repo, **extra):
        return subprocess.run(cmd, cwd=cwd, env=dict(env, **extra), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60)

    tools = [p for p in sorted((repo / "admin").glob("*")) if p.suffix in (".py", ".sh") and p.name not in SETUP
             and p.name not in ("site_config.py", "kidlib.py") and "site_config" in p.read_text()]
    assert len(tools) > 12, [p.name for p in tools]

    def stops(tool):
        r = run(*(["bash"] if tool.suffix == ".sh" else [sys.executable, "-I"]), str(tool))
        assert r.returncode != 0 and MESSAGE in r.stderr and "Traceback" not in r.stderr, (tool.name, r.returncode, r.stdout, r.stderr)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(stops, tools))

    r = run("ansible-playbook", "timekpr.yml", "--list-hosts", cwd=repo / "ansible")
    assert r.returncode != 0 and MESSAGE in r.stdout + r.stderr, (r.returncode, r.stdout, r.stderr)
    assert not mark.exists(), "reached the network: " + mark.read_text()

    # The same playbook finds its hosts when the file is named.
    example = str(repo / "site.example.yml")
    r = run("ansible-playbook", "timekpr.yml", "--list-hosts", cwd=repo / "ansible", KIDFLEET_SITE=example)
    assert r.returncode == 0 and "kidpc-ben" in r.stdout, (r.stdout, r.stderr)

    site = [sys.executable, "-I", str(repo / "admin/site_config.py")]
    assert run(*site, "kids", KIDFLEET_SITE=example).stdout.split() == ["ben", "ada", "cleo"]
    (d / "empty.yml").write_text("")
    r = run(*site, "kids", KIDFLEET_SITE=str(d / "empty.yml"))
    assert r.returncode != 0 and "missing key" in r.stderr, r.stderr

    # A fresh clone can be set up: show, init, and then the tools read the new file.
    setup = [sys.executable, "-I", str(repo / "admin/kidfleet-setup.py")]
    r = run(*setup, "show")
    assert r.returncode == 0 and "site.example.yml" in r.stdout, r.stdout + r.stderr
    assert run(*setup, "init").returncode == 0 and (repo / "local/site.yml").exists()
    r = run(*site, "path")
    assert r.stdout.strip() == str((repo / "local/site.yml").resolve()), r.stdout + r.stderr
print("site config tests: PASS (%d tools stop without settings)" % len(tools))
