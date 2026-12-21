"""Shared helpers of the homelab tools: env files, private files, ntfy messages, AdGuard, ssh to a PC.

    sys.path.insert(0, str(ROOT / "admin")); import kidlib
"""
import base64
import contextlib
import fcntl
import http.client
import json
import os
import pathlib
import ssl
import subprocess
import urllib.parse
import urllib.request

import site_config as sc


def read_env(path):
    """{name: value} from a NAME=value file. Skips comments; drops one pair of quotes around a value."""
    env = {}
    for line in pathlib.Path(path).read_text().splitlines():
        line = line.strip()
        if "=" not in line or line.startswith("#"):
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        env[name] = value
    return env


def write_private(path, text):
    """Replace a file in one step, readable by this account only. A reader never sees half a file."""
    path = pathlib.Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextlib.contextmanager
def locked(path):
    """Hold the lock file next to path. Take it around every load, change and save of a shared file."""
    path = pathlib.Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(str(path) + ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def header(text):
    """Text for an HTTP header: one line, as UTF-8 bytes, which ntfy expects. urllib alone takes Latin-1 only."""
    return " ".join(str(text).split()).encode("utf-8", "replace").decode("latin-1")


def ntfy_send(env, token, title, body, seq="", prio=3, tags="", actions="", markdown=False):
    """Post to the kidpcs topic. The same seq replaces an earlier message. Raises OSError when it fails."""
    url = "%s/%s" % (env["NTFY_URL"].rstrip("/"), env["NTFY_TOPIC"])
    if seq:
        url += "/" + urllib.parse.quote(seq)
    headers = {"Authorization": "Bearer " + token, "Title": header(title), "Priority": str(prio)}
    if tags:
        headers["Tags"] = tags
    if actions:
        headers["Actions"] = actions
    if markdown:
        headers["Markdown"] = "yes"
    req = urllib.request.Request(url, data=body.encode(), method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()
        return r.status


class _NamedHTTPS(urllib.request.HTTPSHandler):
    """HTTPS to an IP address, with the certificate checked for a name."""

    def __init__(self, name):
        super().__init__(context=ssl.create_default_context())
        self.name = name

    def https_open(self, req):
        name = self.name

        class Connection(http.client.HTTPSConnection):
            def connect(self):
                http.client.HTTPConnection.connect(self)
                self.sock = self._context.wrap_socket(self.sock, server_hostname=name)

        return self.do_open(Connection, req, context=self._context)


def pinned_context(pem):
    """A TLS context for a server with a self-signed certificate: it accepts only the certificate saved in pem.

    The strict mode of Python 3.13 and later is off. It refuses certificates like UniFi's, which do not say if they
    are a CA. The name is not checked, because the server is reached by its IP address.
    """
    context = ssl.create_default_context(cafile=str(pem))
    context.verify_flags &= ~ssl.VERIFY_X509_STRICT
    context.check_hostname = False
    return context


class AdGuard:
    """The API of one AdGuard Home server. which = "ORIGIN" or "REPLICA": the PCs use both.

    The scripts use the server's IP address, because they must work when DNS does not. A certificate holds a name, so
    network.adguard_tls_name in local/site.yml gives the name to check it for. A server without a name there is
    used without a check: the login then goes to whatever answers on that address.
    """

    def __init__(self, env, which, tls_name=None):
        self.base = env["ADGUARD_%s_URL" % which].rstrip("/")
        login = "%s:%s" % (env["ADGUARD_%s_USER" % which], env["ADGUARD_%s_PASS" % which])
        self.auth = "Basic " + base64.b64encode(login.encode()).decode()
        name = tls_name or (sc.NET.get("adguard_tls_name") or {}).get(which.lower())
        if name:
            handler = _NamedHTTPS(name)
        else:
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            handler = urllib.request.HTTPSHandler(context=context)
        self.opener = urllib.request.build_opener(handler)

    def call(self, path, body=None, timeout=30):
        """The JSON answer of one request, or None when the answer is empty. A body makes it a POST."""
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": self.auth, "Content-Type": "application/json"})
        with self.opener.open(req, timeout=timeout) as r:
            raw = r.read()
        return json.loads(raw) if raw.strip() else None


def ssh_run(host, command, data=None, timeout=20, text=True):
    """Run a command on a PC. No prompt can stop it. A PC that does not answer in time gives exit code 255."""
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", sc.ssh(host), command]
    try:
        return subprocess.run(argv, input=data, capture_output=True, text=text, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 255, "" if text else b"", "timed out" if text else b"timed out")


def ssh_problem(r):
    """Why an ssh_run failed: 'not reachable' (PC off), or the last error line of the command. '' when it worked."""
    if r.returncode == 0:
        return ""
    if r.returncode == 255:                                  # ssh's own exit code: no connection
        return "not reachable"
    err = r.stderr if isinstance(r.stderr, str) else r.stderr.decode(errors="replace")
    lines = err.strip().splitlines()
    return "FAILED: %s" % (lines[-1][:200] if lines else "exit code %d" % r.returncode)
