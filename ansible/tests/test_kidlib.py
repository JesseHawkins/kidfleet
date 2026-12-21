"""Offline test of admin/kidlib.py and the scripts that read a PC over ssh, with a stand-in ssh.
Run: python3 -I ansible/tests/test_kidlib.py"""
import http.server
import importlib.util
import os
import pathlib
import socket
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading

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

# AdGuard over TLS: the server is reached by its IP, the certificate is checked for the name in site.yml.
with tempfile.TemporaryDirectory() as d:
    cert, key = d + "/cert.pem", d + "/key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                    "-days", "2", "-subj", "/CN=adguard.example.com", "-addext", "subjectAltName=DNS:adguard.example.com",
                    "-keyout", key, "-out", cert], check=True, capture_output=True)
    logins = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            logins.append(self.headers["Authorization"])
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *args: None                 # a refused certificate is part of the test
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {"ADGUARD_ORIGIN_URL": "https://127.0.0.1:%d/" % server.server_port, "ADGUARD_ORIGIN_USER": "u",
           "ADGUARD_ORIGIN_PASS": "p"}

    def ask(name):
        try:
            return kidlib.AdGuard(env, "ORIGIN", tls_name=name).call("/x", {"a": 1})
        except OSError as e:
            return type(getattr(e, "reason", e)).__name__

    assert ask("adguard.example.com") == "SSLCertVerificationError", "a certificate nobody trusts is refused"
    assert not logins, "the login must not reach a server that fails the check"
    os.environ["SSL_CERT_FILE"] = cert                       # now trust it, as if a public CA had signed it
    assert ask("adguard.example.com") == {"a": 1} and logins == ["Basic dTpw"]
    assert ask("other.example.com") == "SSLCertVerificationError", "a good certificate for another name is refused"
    assert len(logins) == 1
    server.shutdown()

# A saved self-signed certificate that does not say if it is a CA, as the UniFi server shows: only that one is accepted.
with tempfile.TemporaryDirectory() as d:
    pathlib.Path(d, "conf").write_text("[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=unifi.local\n"
                                       "[ext]\nkeyUsage=digitalSignature,keyCertSign\nsubjectAltName=DNS:unifi.local\n")
    for n in ("real", "other"):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                        "-days", "2", "-config", d + "/conf", "-keyout", "%s/%s.key" % (d, n), "-out", "%s/%s.pem" % (d, n)],
                       check=True, capture_output=True)

    def shakes_hands(shown):
        """Does a client that saved real.pem accept a server that shows this certificate? No network needed."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain("%s/%s.pem" % (d, shown), "%s/%s.key" % (d, shown))
        to_client, to_server = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = kidlib.pinned_context(d + "/real.pem").wrap_bio(to_client, to_server, server_hostname="192.0.2.1")
        server = context.wrap_bio(to_server, to_client, server_side=True)
        for side in (client, server, client):
            try:
                side.do_handshake()
            except ssl.SSLWantReadError:
                pass
            except ssl.SSLCertVerificationError:
                return False
        return client.version() is not None

    assert shakes_hands("real"), "the saved certificate is accepted"
    assert not shakes_hands("other"), "another certificate with the same name is refused"

# The test keyboard: Shift around capitals only, and no key code in a command line.
spec = importlib.util.spec_from_file_location("kidinput", ROOT / "admin/kidpc-input.py")
ki = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ki)
assert ki.text_events("aB") == [(30, 1), (30, 0), (42, 1), (48, 1), (48, 0), (42, 0)]
calls = []
ki.ssh = lambda pc, command, stdin=None, check=True: calls.append((command, stdin))
ki.type_events("ben", ki.text_events("a"))
command, script = calls[0]
assert "30" not in command and "(30, 1)" in script
with tempfile.TemporaryDirectory() as d:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind(d + "/sock")
    subprocess.run([sys.executable, "-I", "-"], input=ki.KEYS_PY % (d + "/sock", ki.text_events("a")), text=True, check=True)
    got = [struct.unpack("@llHHi", s.recv(64))[2:] for _ in range(4)]
    assert got == [(1, 30, 1), (0, 0, 0), (1, 30, 0), (0, 0, 0)], got
print("kidlib tests: PASS")
