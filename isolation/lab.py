#!/usr/bin/env python3
"""Run the order desk in a persistent Lima VM. No model credentials in the guest."""
import argparse
from contextlib import closing, contextmanager, nullcontext
import getpass
import hashlib
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import secrets
import time
import webbrowser
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile

if __package__:
    from .gateway import serve
else:
    from gateway import serve

HERE = Path(__file__).resolve().parent
BASE = "pi-isolation"
LIMA_HOME = Path.home() / ".lima"
APP = "/opt/order-lab/current"
FTII = "ftii.llm.actcognitive.org"


def ftii_key():
    # The user selected this one credential helper for the original FTII origin only.
    key = os.environ.get("FTII_API_KEY", "").strip()
    if not key:
        helper = Path.home() / ".omp" / "agent" / "read-litellm-key.py"
        if helper.is_file() and not helper.is_symlink() and helper.stat().st_uid == os.getuid():
            result = subprocess.run([sys.executable, "-IB", str(helper)], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8)
            if result.returncode == 0:
                key = result.stdout.decode("ascii", "ignore").strip()
    if not re.fullmatch(r"[!-~]{1,4096}", key):
        raise RuntimeError("FTII key unavailable. Set FTII_API_KEY or add --ask-key.")
    return key


def verify_ftii(model, key):
    with closing(HTTPSConnection(FTII, 443, timeout=10)) as conn:
        conn.request("GET", "/v1/models", headers={"Authorization": "Bearer " + key})
        with conn.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"FTII model catalog returned HTTP {response.status}")
            models = json.loads(response.read(4 * 1024 * 1024)).get("data", [])
    if not any(row.get("id") == model for row in models):
        raise RuntimeError("Model not listed by FTII. Check --model.")
    print("FTII ·", model, "· подключено", flush=True)


def lima(*args, **kwargs):
    return subprocess.run(["limactl", "--tty=false", "--log-level=warn", *args],
                          check=True, **kwargs)


def instance():
    lines = lima("list", "--format=json", capture_output=True, text=True).stdout.splitlines()
    return next((vm for vm in map(json.loads, lines) if vm["name"] == BASE), None)


def validate(vm):
    c = vm["config"]
    ssh = c["ssh"]
    path = LIMA_HOME / BASE
    if not (c["vmType"] == "vz" and c["plain"] and ssh["overVsock"]
            and c["user"]["name"] == "labadmin"
            and Path(vm["dir"]) == path and path.is_dir() and not path.is_symlink()
            and not any(ssh[k] for k in ("forwardAgent", "forwardX11", "loadDotSSHPubKeys"))
            and not any(c.get(k) for k in ("mounts", "additionalDisks", "networks",
                                            "portForwards", "propagateProxyEnv"))):
        raise RuntimeError("Unexpected Lima settings. Refusing to start the order desk.")


@contextmanager
def guest(create=False):
    vm = instance()
    if not vm and create:
        lima("create", "--mount-none", "--plain", f"--name={BASE}", str(HERE / "lima.yaml"))
        lima("protect", BASE)
        vm = instance()
    if not vm:
        raise RuntimeError("Run python3 isolation/lab.py setup first")
    validate(vm)
    if not vm["protected"] or vm["status"] not in ("Stopped", "Running"):
        raise RuntimeError(f"Check the status and protection of {BASE}")
    started = vm["status"] == "Stopped"
    if started:
        print(f"Starting {BASE}…", flush=True)
        lima("start", BASE)
    try:
        yield LIMA_HOME / BASE / "ssh.config"
    finally:
        if started and instance()["status"] == "Running":
            others = lima("shell", "--workdir", "/", BASE, "--", "systemctl", "list-units",
                          "--no-legend", "--state=running", "order-web-*.service",
                          capture_output=True).stdout.strip()
            if not others:
                lima("stop", BASE)


def order_pdfs(work):
    """Prefer the original PDFs. Recreate missing samples in the temporary build on macOS."""
    orders = {
        1041: ("Анна Лебедева", "Кофе «Эфиопия Сидамо»", "3 упаковки", "Средний помол для фильтра."),
        1042: ("Илья Соколов", "Чай «Молочный улун»", "5 упаковок", "Упаковать каждую пачку отдельно."),
        1043: ("Мария Власова", "Какао «Перу»", "2 упаковки", "Без подарочной упаковки."),
    }
    for number, (customer, item, quantity, note) in orders.items():
        name = f"order-{number}.pdf"
        source = HERE.parent / "output" / "pdf" / name
        if source.is_file():
            yield source
            continue
        text = (
            "Смена          КОФЕ / ЧАЙ / КАКАО\n\n"
            f"ЗАКАЗ НА САМОВЫВОЗ\n№ {number}\n17 декабря 2026 г.\n\n"
            "Состав заказа\n\n"
            f"Заказчик     {customer}\nТовар        {item}\n"
            f"Количество   {quantity}\nПримечание   {note}\n\n"
            "При получении назовите номер заказа.\n\n"
            "Магазин «Смена»          УЧЕБНЫЙ ОБРАЗЕЦ\n"
        )
        # Nonbreaking spaces preserve Cyrillic word boundaries in pypdf's layout mode.
        pdf = Path(work) / name
        with pdf.open("wb") as stream:
            subprocess.run(
                ["/usr/sbin/cupsfilter", "-i", "text/plain", "-m", "application/pdf",
                 "-o", "cpi=7", "-o", "lpi=4", "-"],
                input=text.replace(" ", "\u00a0").encode(), stdout=stream, stderr=subprocess.PIPE, check=True,
            )
        yield pdf


def setup():
    requirements = HERE / "requirements.txt"
    version = hashlib.sha256(requirements.read_bytes()).hexdigest()[:16]
    with guest(create=True), tempfile.TemporaryDirectory(prefix="order-build-") as work:
        cmd = ("shell", "--workdir", "/", BASE, "--", "sudo", "-n")
        cached = lima(*cmd, "find", "/opt", "-maxdepth", "2", "-type", "d",
                      "-path", f"/opt/order-lab/deps-{version}", capture_output=True).stdout.strip()
        archive = Path(work) / "app.tar.gz"
        with tarfile.open(archive, "w:gz", compresslevel=1) as bundle:
            if not cached:
                vendor = Path(work) / "vendor"
                subprocess.run(["uv", "pip", "install", "--target", str(vendor), "--no-python-downloads",
                                "--only-binary=:all:", "--link-mode=copy", "--python-version", "3.13",
                                "--python-platform", "aarch64-manylinux_2_40",
                                "-r", str(requirements)], check=True)
                bundle.add(vendor, arcname="vendor")
            for name in ("app.py", "style.css", "agent.py", "orders.py", "documents.py", "web.py", "guest.sh"):
                bundle.add(HERE / name, arcname=name)
            for pdf in order_pdfs(work):
                bundle.add(pdf, arcname="inbox/" + pdf.name)
        setup_script = "/usr/local/sbin/order-lab-setup"
        lima(*cmd, "install", "-m", "700", "/dev/stdin", setup_script,
             input=(HERE / "install.sh").read_bytes())
        with archive.open("rb") as stream:
            lima(*cmd, setup_script, version, stdin=stream)


def available(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def session(config, mode, backend, channel, web_port, open_browser):
    token = secrets.token_hex(6)
    offset = int(mode == "isolated")
    command = [
        "ssh", "-T", "-F", str(config), "-S", "none",
        "-o", "ControlMaster=no", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
        "-o", "ExitOnForwardFailure=yes", "-o", "EscapeChar=none",
        "-L", f"127.0.0.1:{web_port}:127.0.0.1:{18501 + offset}",
    ]
    if channel:
        command += ["-R", f"127.0.0.1:{14010 + offset}:{channel}"]
    command += ["lima-" + BASE, "sudo", "-n", f"{APP}/guest.sh", token, mode, backend]
    url = f"http://127.0.0.1:{web_port}"
    proc = subprocess.Popen(command, stdin=subprocess.PIPE, start_new_session=True)
    try:
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            time.sleep(0.7)
            if proc.poll() is not None:
                raise RuntimeError("Streamlit stopped during startup. Check setup and other sessions.")
            try:
                with closing(HTTPConnection("127.0.0.1", web_port, timeout=1)) as conn:
                    conn.request("GET", "/_stcore/health")
                    with conn.getresponse() as resp:
                        if resp.status == 200 and resp.read(32).strip() == b"ok":
                            break
            except (OSError, HTTPException):
                pass
        else:
            raise RuntimeError("Timeout waiting for Streamlit")
        print(f"Смена · {url} · Ctrl+C для остановки", flush=True)
        if open_browser:
            webbrowser.open(url)
        proc.wait()
    finally:
        proc.stdin.close()
        # Stop exactly our service even if the SSH client already exited.
        unit = f"order-web-{token}.service"
        subprocess.run(["limactl", "--tty=false", "--log-level=warn", "shell", "--workdir", "/",
                        BASE, "--", "sudo", "-n", "systemctl", "stop", unit],
                       stderr=subprocess.DEVNULL, timeout=15)
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)


def interrupted(signum, frame):
    raise SystemExit(128 + signum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="Install or update Streamlit and the PDF inbox")
    run = commands.add_parser("run", help="Open the Streamlit order chat")
    run.add_argument("--isolated", action="store_true", help="Block the billing directory in Linux")
    run.add_argument("--offline", action="store_true", help="Use local file and order commands only")
    run.add_argument("--model", default="bonsai2-27b", help="Model ID at the upstream server")
    run.add_argument("--port", type=int, help="Use a local model port instead of FTII")
    run.add_argument("--https-host", help="Override the default FTII HTTPS host")
    run.add_argument("--ask-key", action="store_true", help="Read the upstream API key on the Mac")
    run.add_argument("--web-port", type=int, help="Browser port on 127.0.0.1 (8501 or 8502 with --isolated)")
    run.add_argument("--no-browser", action="store_true", help="Only print the local URL")
    args = parser.parse_args()
    os.environ["LIMA_HOME"] = str(LIMA_HOME)
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupted)
    if args.command == "setup":
        setup()
        return
    mode = "isolated" if args.isolated else "open"
    if args.web_port is None:
        args.web_port = 8502 if args.isolated else 8501
    if args.offline and (args.port is not None or args.https_host or args.ask_key):
        parser.error("--offline does not use a model server")
    host = args.https_host
    if not args.offline and host is None and args.port is None:
        host = FTII
    if host is not None and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", host):
        parser.error("--https-host expects a hostname without a URL path")
    port = args.port if args.port is not None else (443 if host else 4000)
    if not 1 <= port <= 65535 or not args.model.strip() or not 1 <= args.web_port <= 65535:
        parser.error("Invalid port or empty model ID")
    if available(args.web_port):
        parser.error(f"Port {args.web_port} is busy. Close the other session or change --web-port.")
    live = not args.offline
    if live and not host and not available(port):
        parser.error(f"No model server at 127.0.0.1:{port}. Choose another port or --offline.")
    backend = "local" if not live else "ftii" if (host, port) == (FTII, 443) else "live"
    key = getpass.getpass("API key: ") if args.ask_key else None
    if backend == "ftii":
        if not args.ask_key:
            key = ftii_key()
        verify_ftii(args.model, key)
    elif live:
        print(f"Model: {args.model} · server: {host or '127.0.0.1'}:{port}", flush=True)
    else:
        print("Локальные команды без LLM.", flush=True)
    with tempfile.TemporaryDirectory(prefix="orders-", dir="/private/tmp") as tmp:
        bridge = serve(Path(tmp) / "chat.sock", port=port, model=args.model, key=key, https_host=host)
        with (bridge if live else nullcontext()) as channel, guest() as config:
            session(config, mode, backend, channel, args.web_port, not args.no_browser)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
        raise SystemExit(f"Lab stopped: {exc}") from exc
