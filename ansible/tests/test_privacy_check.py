"""admin/privacy-check.py and its pre-push hook: each place a private value can hide, in a scratch repo."""
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOL = ROOT / "admin/privacy-check.py"
EXAMPLE = (ROOT / "site.example.yml").read_text()
WORD = "Zanzibar"  # stands for a private name; no file in the repo holds it except this test
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
for var in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):  # set when a git hook starts the tests
    os.environ.pop(var, None)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- the pattern: forms that must match, and near misses that must not
sys.path.insert(0, str(ROOT / "admin"))
rx = load(TOOL, "pc").Pattern(["ben", "192.0.2.21", "00:00:5e:00:53:02", "home.example"])
for text in ("Ben's PC", "ben_notes", "app-ben", "timekpr.ben.conf", "two bens", "ip 192.0.2.21,", "192-0-2-21",
             "00-00-5E-00-53-02", "00005e005302", "tv.home.example"):
    assert rx.search(text), text
for text in ("bench", "192.0.2.210", "1192.0.2.21", "kidpc-bend", "Reuben"):
    assert not rx.search(text), text

with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    repo, tree, remote = d / "repo", d / "tree", d / "remote.git"

    def git(*args, cwd=repo, ok=True):
        r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd,
                           capture_output=True, text=True)
        assert not ok or r.returncode == 0, (args, r.stderr)
        return r

    def check(*args, cwd=repo, site=None):
        env = {k: v for k, v in os.environ.items() if k != "KIDFLEET_SITE"}
        if site:
            env["KIDFLEET_SITE"] = str(site)
        return subprocess.run([sys.executable, "-I", str(cwd / "admin/privacy-check.py"), *args], env=env,
                              capture_output=True, text=True)

    # The repo itself is only the tool: the example kids are private here, so nothing else may name them.
    (repo / "admin").mkdir(parents=True)
    for f in ("privacy-check.py", "site_config.py", "kidfleet-setup.py"):
        shutil.copy(ROOT / "admin" / f, repo / "admin" / f)
    (repo / "site.example.yml").write_text(EXAMPLE)
    (repo / ".gitignore").write_text("/local\n__pycache__/\n")
    (repo / "local").mkdir()
    site = repo / "local/site.yml"
    site.write_text("admin_user: admin\nkids:\n  qqkid: {pc: qqpc, ip: 192.0.2.99, mac: '00:00:5e:00:53:99'}\n"
                    "network: {}\nsecrets: {}\nprivate_terms: [%s]\n" % WORD)
    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-qm", "start")
    base = git("rev-parse", "HEAD").stdout.strip()
    r = check("--history")
    assert r.returncode == 0 and "PASS" in r.stdout, r.stdout + r.stderr

    def found(label, *args):
        r = check(*args)
        assert r.returncode == 1 and WORD.lower() in r.stdout.lower(), (label, r.stdout, r.stderr)
        git("checkout", "-q", "-f", "main")
        git("reset", "-q", "--hard", base)
        git("clean", "-fdq")

    def commit(name, data, message="add"):
        (repo / name).write_bytes(data)
        git("add", ".")
        git("commit", "-qm", message)

    commit("a.txt", b"hello zanzibar\n")
    found("tracked file")
    commit("a.txt", b"see%20zanzibar%2Dnotes\n")
    found("percent-encoded")
    commit("zanzibar.txt", b"x\n")
    found("file name")
    commit("pic.bin", b"\0\1\2 Zanzibar \0")
    found("binary file")
    commit("wide.txt", "Zanzibar".encode("utf-16"))
    found("UTF-16 file")
    (repo / "a.txt").write_text("zanzibar\n")
    git("add", ".")
    (repo / "a.txt").write_text("clean\n")
    found("staged, clean on disk")
    commit("a.txt", b"zanzibar\n")
    git("rm", "-q", "a.txt")
    git("commit", "-qm", "remove")
    assert check().returncode == 0
    found("old file version", "--history")
    commit("a.txt", b"x\n", "for Zanzibar")
    found("commit message", "--history")
    git("branch", "zanzibar-fix")
    found("branch name", "--history")
    git("branch", "-D", "zanzibar-fix")
    git("tag", "-a", "v1", "-m", "Zanzibar")
    found("tag message", "--history")
    git("tag", "-d", "v1")
    # The dropped commits above are unreachable now; the history is clean again.
    assert check("--history").returncode == 0, check("--history").stdout

    # --- no settings: a stranger's clone passes, the hook does not
    example = repo / "site.example.yml"
    r = check(site=example)
    assert r.returncode == 0 and "nothing private" in r.stdout, r.stdout
    r = check("--require-site", site=example)
    assert r.returncode == 1 and "FAIL" in r.stdout, r.stdout
    # --- git gives no answer: never a PASS
    shutil.copytree(repo / "admin", d / "nogit/admin")
    r = check("--history", cwd=d / "nogit", site=site)
    assert r.returncode == 1 and "PASS" not in r.stdout, r.stdout

    # --- the hook, on a real push, from the clone and from a linked worktree (it has no local/)
    setup = load(repo / "admin/kidfleet-setup.py", "setup_tool")
    assert setup.install_hook(repo)  # name the scratch repo: the default is the real clone
    assert (repo / ".git/hooks/pre-push").exists()
    git("init", "-q", "--bare", str(remote))
    git("remote", "add", "origin", str(remote))
    git("push", "-q", "origin", "main")
    git("worktree", "add", "-q", "-b", "side", str(tree))
    (tree / "ok.txt").write_text("fine\n")
    git("add", ".", cwd=tree)
    git("commit", "-qm", "ok", cwd=tree)
    git("push", "-q", "origin", "side", cwd=tree)
    (tree / "bad.txt").write_text("zanzibar\n")
    git("add", ".", cwd=tree)
    git("commit", "-qm", "bad", cwd=tree)
    r = git("push", "-q", "origin", "side", cwd=tree, ok=False)
    assert r.returncode != 0 and "bad.txt" in r.stdout + r.stderr, r.stdout + r.stderr
    site.rename(d / "away.yml")
    r = git("push", "-q", "origin", "side", cwd=tree, ok=False)
    assert r.returncode != 0 and "push stopped" in r.stderr, r.stderr
    # A hook that someone else wrote stays.
    hook = repo / ".git/hooks/pre-push"
    hook.write_text("#!/bin/sh\nexit 0\n")
    assert not setup.install_hook(repo) and "exit 0" in hook.read_text()
print("privacy-check: PASS")
