"""Lifecycle manager for a dedicated Debian 13 guest. See RESTORE.md."""

import argparse
import fcntl
import getpass
import grp
import hashlib
import http.client
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import warnings
import zipfile
from pathlib import Path

ROOT_UID = 0
SRC = Path(__file__).resolve().parent
BASE = Path("/opt/nsx-dev-vm")
QUEUE = Path("/var/lib/dev-vm-command-runner")
CONF = Path("/etc/dev-vm-command-runner")
STATE = CONF / "installer.json"
POLICY = CONF / "policy.json"
ENV = Path("/etc/dev-vm-tunnel/runtime.env")
UNITS = Path("/etc/systemd/system")
SBIN = Path("/usr/local/sbin")
WORK = Path("/home/llm-user/workspace")
MOUNT = Path("/srv/nsx-workspace")
BACKUPS = Path("/var/backups/dev-vm-mcp")
HEALTH = Path("/var/lib/nsx-relay/health.url")
ACCOUNTS = {"llm-user": "claude", "nsx-mcp": "nsx-mcp", "nsx-relay": "nsx-relay"}
SCRIPTS = ("approve-dev-vm-command", "dev-vm-command-policy-worker")
APP = ("server.py", "view.py", "wait", "smoke.py")
TARGET = "dev-vm-stack.target"
SOCKET = "nsx-view.socket"
SERVICES = (
    "dev-vm-tunnel.service",
    "dev-vm-command-policy.service",
    "dev-vm-mcp.service",
)
NAMES = (*SERVICES, TARGET, SOCKET, "nsx-view.service")
VERSION = "v0.0.23"
DIGEST = {
    "amd64": "efec9415c4a565f569d93cb535782428bf53d0ec9566afbb80a352e8525c192f",
    "arm64": "eb2613d8d6dbcfdb6ed1babf9e7cedb031a4294e9ebddeead74b59621a06787a",
}
PACKAGES = [
    "python3-venv",
    "acl",
    "xfce4",
    "xfce4-terminal",
    "dbus-x11",
    "xvfb",
    "xauth",
    "x11-utils",
    "xdotool",
    "scrot",
    "ffmpeg",
    "chromium",
    "chromium-sandbox",
    "fonts-dejavu-core",
    "ca-certificates",
    "git",
    "curl",
    "wget",
    "build-essential",
    "cmake",
    "ninja-build",
    "golang-go",
    "nodejs",
    "npm",
    "rustc",
    "cargo",
    "clang",
    "ripgrep",
    "python3-pip",
    "iproute2",
]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, capture=False, **kw):
    return subprocess.run(
        list(map(str, args)),
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        **kw,
    ).stdout


def ctl(*args):
    run("systemctl", *args)


def directory(path, mode=0o755):
    require(not path.is_symlink(), f"Unexpected symlink at {path}")
    path.mkdir(mode=mode, parents=True, exist_ok=True)
    require(path.stat().st_uid == ROOT_UID, f"Unexpected owner at {path}")
    path.chmod(mode)


def write(path, data, mode=0o644):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(data)
            out.flush()
            os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def save_state(state):
    write(STATE, json.dumps(state, indent=2).encode(), 0o600)


def lookup(fn, key):
    try:
        return fn(key)
    except KeyError:
        return None


def account_setup(state):
    for name, group in ACCOUNTS.items():
        ids = state["accounts"].get(name)
        user = lookup(pwd.getpwnam, name)
        team = lookup(grp.getgrnam, group)
        home = WORK.parent if name == "llm-user" else Path("/var/lib") / name
        if ids is None:
            require(not (user or team), f"Unmanaged identity {name} or {group}")
        if not team:
            run("groupadd", *(["-g", ids[1]] if ids else ["--system"]), group)
            team = grp.getgrnam(group)
        require(not ids or team.gr_gid == ids[1], f"Group mismatch for {group}")
        if not user:
            flags = (
                ["-u", ids[0]] if ids else ([] if name == "llm-user" else ["--system"])
            )
            shell = "/bin/bash" if name == "llm-user" else "/usr/sbin/nologin"
            run(
                "useradd",
                *flags,
                "-g",
                group,
                "-d",
                home,
                "-s",
                shell,
                "-m" if name == "llm-user" and not home.exists() else "-M",
                name,
            )
            user = pwd.getpwnam(name)
        actual = [user.pw_uid, user.pw_gid]
        require(
            user.pw_uid > 0
            and user.pw_gid == team.gr_gid
            and user.pw_dir == str(home)
            and (not ids or actual == ids),
            f"Unexpected identity for {name}",
        )
        state["accounts"][name] = actual
        save_state(state)


def workspace():
    # Create and modify user-owned paths only as the execution account.
    for p in (WORK.parent, WORK):
        require(not p.is_symlink(), f"Unexpected symlink at {p}")
    if not WORK.parent.exists():
        run(
            "install", "-d", "-m", "0750", "-o", "llm-user", "-g", "claude", WORK.parent
        )
    run("runuser", "-u", "llm-user", "--", "mkdir", "-p", WORK)
    run(
        "runuser",
        "-u",
        "llm-user",
        "--",
        "setfacl",
        "-m",
        "u:nsx-mcp:rwx,d:u:nsx-mcp:rwx,d:u:llm-user:rwx,d:o::---",
        WORK,
    )
    run(
        "install",
        "-d",
        "-m",
        "0700",
        "-o",
        "nsx-mcp",
        "-g",
        "nsx-mcp",
        QUEUE / "requests-v2",
    )
    run(
        "install",
        "-d",
        "-m",
        "0750",
        "-o",
        "root",
        "-g",
        "nsx-mcp",
        QUEUE / "results-v2",
    )


def unpack(archive, arch, dest):
    require(
        hashlib.sha256(archive.read_bytes()).hexdigest() == DIGEST[arch],
        "Tunnel client checksum mismatch. No executable installed.",
    )
    with zipfile.ZipFile(archive) as z:
        for name in (
            "tunnel-client",
            "LICENSE",
            "NOTICE",
            f"tunnel-client-{VERSION}-linux-{arch}-licenses.txt",
        ):
            write(
                dest / name, z.read(name), 0o755 if name == "tunnel-client" else 0o644
            )


def relay(arch, dest):
    name = f"tunnel-client-{VERSION}-linux-{arch}.zip"
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / name
        run(
            "curl",
            "-q",
            "-fsSL",
            "--proto",
            "=https",
            "--retry",
            "2",
            "--max-time",
            "180",
            "-o",
            archive,
            f"https://github.com/openai/tunnel-client/releases/download/{VERSION}/{name}",
        )
        unpack(archive, arch, dest)


def credentials():
    if ENV.exists():
        require(
            ENV.stat().st_uid == ROOT_UID and ENV.is_file(), "Unsafe relay environment"
        )
        ENV.chmod(0o600)
        return
    require(sys.stdin.isatty(), "Use an interactive root terminal for tunnel setup")
    tunnel = input("Your OpenAI tunnel ID: ").strip()
    require(re.fullmatch(r"tunnel_[A-Za-z0-9_-]+", tunnel), "Invalid tunnel ID")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        key = getpass.getpass("Runtime API key (hidden): ").strip()
    require(re.fullmatch(r"[A-Za-z0-9_.=/-]{16,}", key), "Invalid runtime key format")
    write(
        ENV,
        f"CONTROL_PLANE_TUNNEL_ID={tunnel}\nCONTROL_PLANE_API_KEY={key}\n".encode(),
        0o600,
    )


def managed():
    return [
        *(BASE / n for n in APP),
        *(SBIN / n for n in SCRIPTS),
        *(UNITS / n for n in NAMES),
    ]


def backup():
    directory(BACKUPS, 0o700)
    out = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=BACKUPS))
    for f in [*managed(), STATE, POLICY, ENV, BASE / "tunnel/tunnel-client",
              UNITS / "nsx-view.service.d/80-shared-display.conf"]:
        if f.exists():
            require(f.is_file() and not f.is_symlink(), f"Unsafe backup path: {f}")
            target = out / f.relative_to("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    print(f"Private configuration backup (contains secrets): {out}", flush=True)
    return out


def configure(state):
    for p in (
        BASE,
        BASE / "tunnel",
        BASE / "browser-env",
        BASE / "venv",
        QUEUE,
        SBIN,
        MOUNT,
    ):
        if p == SBIN and p.exists():
            continue
        directory(p)
    account_setup(state)
    workspace()
    if not POLICY.exists():
        write(POLICY, (SRC / "policy.json").read_bytes())
    require(json.loads(POLICY.read_bytes()).get("version") == 1, "Unsupported policy")
    for n in APP:
        write(BASE / n, (SRC / n).read_bytes(), 0o755 if n == "wait" else 0o644)
    for n in SCRIPTS:
        s = (SRC / n).read_text()
        for field, value in zip(
            ("REQUEST_UID", "RESULT_GID"), state["accounts"]["nsx-mcp"]
        ):
            s = re.sub(
                "^" + field + r" = \d+$", f"{field} = {value}", s, flags=re.MULTILINE
            )
        write(SBIN / n, s.encode(), 0o755)
    for n in NAMES:
        write(UNITS / n, (SRC / "units" / n).read_bytes())
    for name, req in [
        ("venv", "requirements.txt"),
        ("browser-env", "browser-requirements.txt"),
    ]:
        env = BASE / name
        run("/usr/bin/python3", "-I", "-m", "venv", env)
        run(env / "bin/python", "-I", "-m", "pip", "install", "-r", SRC / req)


def ready():
    # The file belongs to the relay account. Never follow a supplied remote URL.
    try:
        if not stat.S_ISREG(HEALTH.lstat().st_mode):
            return False
        with HEALTH.open() as f:
            match = re.fullmatch(
                r"http://127\.0\.0\.1:(\d{1,5})/?", f.read(128).strip()
            )
        if not match:
            return False
        conn = http.client.HTTPConnection("127.0.0.1", int(match[1]), timeout=2)
        try:
            conn.request("GET", "/readyz")
            return conn.getresponse().status == 200
        finally:
            conn.close()
    except (OSError, ValueError, http.client.HTTPException):
        return False


def check(state, attempts=1):
    for name in ACCOUNTS:
        u = pwd.getpwnam(name)
        require(
            state["accounts"][name] == [u.pw_uid, u.pw_gid],
            f"Identity mismatch: {name}",
        )
    for path in [*managed(), POLICY, ENV, BASE / "tunnel/tunnel-client"]:
        require(
            path.is_file()
            and path.stat().st_uid == ROOT_UID
            and not path.stat().st_mode & 0o022,
            f"Missing or insecure file: {path}",
        )
    require(not ENV.stat().st_mode & 0o077, "Relay environment must be private")
    uid, gid = state["accounts"]["nsx-mcp"]
    for n in SCRIPTS:
        content = (SBIN / n).read_text().splitlines()
        require(f"REQUEST_UID = {uid}" in content, f"Wrong request UID in {n}")
    require(
        f"RESULT_GID = {gid}" in (SBIN / SCRIPTS[0]).read_text().splitlines(),
        "Wrong approval result group",
    )
    require(
        isinstance(json.loads(POLICY.read_bytes()).get("auto_approve"), dict),
        "Invalid policy",
    )
    for unit in (TARGET, SOCKET):
        ctl("is-enabled", "--quiet", unit)
    for unit in (TARGET, SOCKET, *SERVICES):
        ctl("is-active", "--quiet", unit)
    run(BASE / "wait")
    run(
        "runuser",
        "-u",
        "nsx-mcp",
        "--",
        BASE / "venv/bin/python",
        "-I",
        BASE / "smoke.py",
        cwd="/",
    )
    for i in range(attempts):
        if ready():
            print(
                "PASS: accounts, files, boot units, MCP, PNG capture and relay readiness"
            )
            return
        if i + 1 < attempts:
            time.sleep(2)
    raise RuntimeError(
        "Relay is not ready. Check the tunnel association and local service logs."
    )


def stop():
    for unit in (TARGET, *SERVICES, SOCKET, "nsx-view.service"):
        if (UNITS / unit).exists() or run(
            "systemctl", "show", "-p", "LoadState", "--value", unit, capture=True
        ).strip() != "not-found":
            ctl("stop", unit)


def remove(state, out):
    for n in (TARGET, SOCKET):
        if (UNITS / n).exists():
            ctl("disable", n)
    for f in managed():
        if f.parent != BASE:
            f.unlink(missing_ok=True)
    if BASE.exists():
        shutil.move(str(BASE), str(out / "retired-install"))
    (UNITS / "nsx-view.service.d/80-shared-display.conf").unlink(missing_ok=True)
    ENV.unlink(missing_ok=True)
    ctl("daemon-reload")
    state["status"] = "removed"
    save_state(state)
    print(
        "Services removed. Revoke the tunnel key in Platform. Local backup retains credentials."
    )
    print("Accounts, workspace, queues, policy, OS packages and backups retained.")


def preflight(mode):
    for p in (
        BASE,
        BASE / "tunnel",
        BASE / "browser-env",
        BASE / "venv",
        QUEUE,
        CONF,
        ENV.parent,
        SBIN,
        UNITS,
        WORK.parent,
        WORK,
        QUEUE / "requests-v2",
        QUEUE / "results-v2",
        STATE,
        POLICY,
        ENV,
        *managed(),
    ):
        require(not p.is_symlink(), f"Unexpected symlink: {p}")
    for p in (
        BASE,
        BASE / "tunnel",
        BASE / "browser-env",
        BASE / "venv",
        CONF,
        QUEUE,
        ENV.parent,
        SBIN,
        STATE,
    ):
        if p.exists():
            st = p.stat()
            require(
                st.st_uid == ROOT_UID and not st.st_mode & 0o022, f"Unsafe path: {p}"
            )
    if mode == "install":
        for name, group in ACCOUNTS.items():
            require(
                not lookup(pwd.getpwnam, name) and not lookup(grp.getgrnam, group),
                f"Existing identity: {name} or {group}. Use a clean guest.",
            )
        for p in (
            BASE,
            QUEUE,
            CONF,
            ENV.parent,
            WORK.parent,
            MOUNT,
            UNITS / "dev-mcp.service",
            *managed(),
        ):
            require(
                not p.exists(), f"Existing installation at {p}. Refusing fresh install."
            )
        return {"format": 1, "accounts": {}, "status": "installing"}
    if mode == "check" and not STATE.exists():
        return None
    require(
        STATE.is_file(),
        "No installer record. Do not overwrite a legacy VM. See RESTORE.md.",
    )
    state = json.loads(STATE.read_bytes())
    require(state.get("format") == 1, "Unsupported installer record")
    if mode in ("upgrade", "repair"):
        for name, (uid, gid) in state["accounts"].items():
            u = lookup(pwd.getpwnam, name)
            if u:
                require(
                    (u.pw_uid, u.pw_gid) == (uid, gid), f"Identity changed for {name}"
                )
            else:
                require(not lookup(pwd.getpwuid, uid), f"UID {uid} has been reused")
            group = ACCOUNTS[name]
            g = lookup(grp.getgrnam, group)
            if g:
                require(g.gr_gid == gid, f"Identity changed for {group}")
            else:
                require(not lookup(grp.getgrgid, gid), f"GID {gid} has been reused")
    if mode == "upgrade":
        require(state.get("status") == "installed", "Use --repair first")
    return state


def operate(mode):
    state = preflight(mode)
    if mode == "check":
        if state is None:
            print(
                "Legacy deployment: checking service state and the local screenshot endpoint only."
            )
            for unit in (TARGET, SOCKET, *SERVICES):
                ctl("is-active", "--quiet", unit)
            run(
                "runuser",
                "-u",
                "nsx-mcp",
                "--",
                BASE / "venv/bin/python",
                "-I",
                "-",
                input=(SRC / "smoke.py").read_text(),
                cwd="/",
            )
            print(
                "Legacy checks passed. Account mapping and tunnel readiness remain unverified."
            )
            return
        return check(state)
    if mode == "uninstall" and state["status"] == "removed":
        print("Already uninstalled.")
        return
    if mode != "install":
        require(
            input(
                f"{mode} interrupts the VM desktop and relay. Type {mode.upper()} to continue: "
            )
            == mode.upper(),
            "Cancelled. No changes made.",
        )
        out = backup()
        if mode == "uninstall":
            stop()
            return remove(state, out)
    arch = run("dpkg", "--print-architecture", capture=True).strip()
    require(arch in DIGEST, "Supported architectures: amd64, arm64")
    require(
        not any((QUEUE / "requests-v2").glob("*.json")),
        "Resolve pending requests before starting the automatic worker.",
    )
    directory(CONF)
    directory(ENV.parent, 0o700)
    save_state(state)
    credentials()
    run("apt-get", "update")
    run("apt-get", "install", "-y", "--no-install-recommends", *PACKAGES)
    with tempfile.TemporaryDirectory() as stage:
        relay(arch, Path(stage))
        if mode != "install":
            stop()
        configure(state)
        for f in Path(stage).iterdir():
            write(BASE / "tunnel" / f.name, f.read_bytes(), f.stat().st_mode & 0o777)
    ctl("daemon-reload")
    ctl("enable", "--now", SOCKET, TARGET)
    check(state, 20)
    state["status"] = "installed"
    save_state(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    for mode in ("install", "repair", "upgrade", "uninstall", "check"):
        modes.add_argument("--" + mode, dest="mode", action="store_const", const=mode)
    args = parser.parse_args()
    require(os.geteuid() == 0, "Run from a root console on the VM.")
    require(
        Path("/run/systemd/system").is_dir()
        and Path("/etc/debian_version").read_text().startswith("13"),
        "Requires Debian 13 with systemd.",
    )
    os.chdir("/")
    os.umask(0o022)
    with open("/run/dev-vm-mcp-install.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        operate(args.mode or "install")


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        EOFError,
        subprocess.CalledProcessError,
        zipfile.BadZipFile,
        getpass.GetPassWarning,
        KeyboardInterrupt,
    ) as error:
        sys.exit(f"Stopped: {error}. Inspect service status before retrying.")
