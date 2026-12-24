"""install.sh and uninstall.sh with stand-ins for sudo and systemctl. The real thing runs in the GitHub workflow."""
import http.server
import os
import subprocess
import sys
import threading

from rig import ROOT, check, finish, folder

T = folder()
BIN, UNITS, SUDOERS, DATA = (f"{T}/{d}" for d in ("bin", "units", "sudoers", "my data"))
for d in (BIN, UNITS, SUDOERS):
    os.makedirs(d)
page = {"answer": b'{"job": null}'}


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(page["answer"])

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(("", 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
PORT = str(server.server_address[1])


def tool(name, text):
    with open(f"{BIN}/{name}", "w") as f:
        f.write("#!/bin/bash\n" + text + "\n")
    os.chmod(f"{BIN}/{name}", 0o755)


def installed(yes):
    tool("systemctl", f'echo "$@" >> "{T}/calls"\n[ "$1" != is-active ] || exit {0 if yes else 3}')


def read(path):
    with open(path) as f:
        return f.read()


def run(name, *args):
    """Exit code, output, and what systemctl was asked to do."""
    open(T + "/calls", "w").close()
    env = {**os.environ, "PATH": f"{BIN}:{os.environ['PATH']}", "ZEICHENKNECHT_UNITS": UNITS, "ZEICHENKNECHT_SUDOERS": SUDOERS,
           "ZEICHENKNECHT_DATA": DATA}
    r = subprocess.run(["bash", f"{T}/{name}", *args], capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout + r.stderr, read(T + "/calls")


tool("uname", "echo Linux")
tool("sudo", '"$@"')
tool("visudo", 'grep -q "NOPASSWD: /" "${@: -1}"')
tool("hostname", '[ "${1:-}" = -I ] && echo "10.0.0.7 fe80::1" || echo mypi')
tool("saxi", "exit 0")
tool("python3", f'exec "{sys.executable}" "$@"')
for name in ("install.sh", "uninstall.sh"):      # the scripts under test, with a python3 that has numpy
    with open(f"{T}/{name}", "w") as f:
        f.write(read(f"{ROOT}/{name}").replace("PY=/usr/bin/python3", f"PY={BIN}/python3"))

installed(False)
code, out, calls = run("install.sh", "--port", PORT)
check("refuses a port that is in use", code == 1 and "another program" in out and not os.listdir(UNITS), out.strip())
installed(True)
page["answer"] = b'{"job": {"file": "x"}}'
code, out, calls = run("install.sh", "--port", PORT)
check("refuses during a plot", code == 1 and "plot is running" in out and not os.listdir(UNITS))
page["answer"] = b'{"job": null}'
for args, why in ((("--port", "abc"), "number"), (("--port",), "number"), (("--port", "70000"), "between"),
                  (("--what",), "unknown option"), (("--saxi", "saxi"), "full path"),
                  (("--saxi", BIN + "/saxi", "--port", "8080"), "needed for saxi")):
    code, out, calls = run("install.sh", *args)
    check(f"refuses {' '.join(args)[-30:]}", code == 1 and why in out and not os.listdir(UNITS), out.strip()[-90:])
check("help", "--saxi" in run("install.sh", "--help")[1])

code, out, calls = run("install.sh", "--port", PORT)
check("installs", code == 0, out if code else "")
check("two services", sorted(os.listdir(UNITS)) == ["zeichenknecht-motor.service", "zeichenknecht-web.service"])
web, motor = read(UNITS + "/zeichenknecht-web.service"), read(UNITS + "/zeichenknecht-motor.service")
check("web service", f'web.py" "{DATA}" {PORT}\n' in web and "CAP_NET_BIND_SERVICE" in web)
check("motor service", f'motor.py" "{DATA}"\n' in motor and "SupplementaryGroups=dialout" in motor)
rule = read(SUDOERS + "/zeichenknecht")
check("rule allows only shutting down", rule.count(BIN + "/systemctl") == 2 and "saxi" not in rule, rule.strip())
check("services are enabled and started", "enable -q zeichenknecht-motor zeichenknecht-web" in calls
      and "restart zeichenknecht-motor zeichenknecht-web" in calls)
check("shows the addresses", f"http://mypi.local:{PORT}" in out and f"http://10.0.0.7:{PORT}" in out and "fe80" not in out)
before = [web, motor, rule]
code, out, calls = run("install.sh", "--port", PORT)
after = [read(UNITS + "/zeichenknecht-web.service"), read(UNITS + "/zeichenknecht-motor.service"), read(SUDOERS + "/zeichenknecht")]
check("a second time changes nothing", code == 0 and before == after)
code, out, calls = run("install.sh", "--port", PORT, "--saxi", BIN + "/saxi")
saxi = read(UNITS + "/zeichenknecht-saxi.service")
check("with saxi", code == 0 and "Conflicts=zeichenknecht-motor.service" in saxi and f'ExecStart="{BIN}/saxi" --port 8080' in saxi)
check("saxi does not start by itself", "WantedBy" not in saxi and "\nstart zeichenknecht-saxi" not in calls)
check("rule for switching", read(SUDOERS + "/zeichenknecht").count(BIN + "/systemctl") == 5)
code, out, calls = run("install.sh", "--port", PORT)
check("saxi stays after an update", code == 0 and read(SUDOERS + "/zeichenknecht").count(BIN + "/systemctl") == 5)

page["answer"] = b'{"job": {"file": "x"}}'
code, out, calls = run("uninstall.sh")
check("no uninstalling during a plot", code == 1 and len(os.listdir(UNITS)) == 3)
page["answer"] = b'{"job": null}'
code, out, calls = run("uninstall.sh")
check("uninstall", code == 0 and not os.listdir(UNITS) and not os.listdir(SUDOERS), out if code else "")
check("data stays", os.path.isdir(DATA) and DATA in out)
finish()
