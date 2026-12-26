"""Filesystem lifecycle tests. Never call host package, account or service tools."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import manage as m


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        paths = {
            n: self.root / str(getattr(m, n)).lstrip("/")
            for n in [
                "BASE",
                "QUEUE",
                "CONF",
                "STATE",
                "POLICY",
                "ENV",
                "UNITS",
                "SBIN",
                "WORK",
                "BACKUPS",
                "HEALTH",
            ]
        }
        self.users = {}
        self.groups = {}
        self.calls = []
        self.replace(
            patch.multiple(
                m,
                **paths,
                ROOT_UID=os.getuid(),
                run=self.fake_run,
                relay=self.fake_relay,
                workspace=self.fake_workspace,
                ready=lambda: True,
            )
        )
        self.replace(
            patch.object(m.pwd, "getpwnam", side_effect=lambda n: self.users[n])
        )
        self.replace(
            patch.object(m.grp, "getgrnam", side_effect=lambda n: self.groups[n])
        )
        self.replace(patch.object(m.pwd, "getpwuid", side_effect=KeyError))
        self.replace(patch.object(m.grp, "getgrgid", side_effect=KeyError))
        self.replace(patch.object(m.sys.stdin, "isatty", return_value=True))
        self.replace(
            patch.object(m.getpass, "getpass", return_value="example-placeholder-value")
        )
        self.replace(
            patch(
                "builtins.input",
                side_effect=lambda msg: (
                    "tunnel_example"
                    if "tunnel ID" in msg
                    else msg.split("Type ")[1].split()[0]
                ),
            )
        )
        self.replace(patch("sys.stdout", new=io.StringIO()))
        m.UNITS.mkdir(parents=True)
        self.replace(patch.object(m, "MOUNT", self.root / "srv/nsx-workspace"))

    def replace(self, p):
        p.start()
        self.addCleanup(p.stop)

    def fake_workspace(self):
        m.WORK.mkdir(exist_ok=True, parents=True)

    def fake_relay(self, arch, dest):
        (dest / "tunnel-client").write_text("simulated")

    def fake_run(self, *args, **kwargs):
        self.calls.append(args)
        if args[0] == "dpkg":
            return "amd64"
        if args[0] == "groupadd":
            self.groups[args[-1]] = SimpleNamespace(
                gr_gid=int(args[2]) if "-g" in args else 2100 + len(self.groups)
            )
        if args[0] == "useradd":
            self.users[args[-1]] = SimpleNamespace(
                pw_uid=int(args[2]) if "-u" in args else 1800 + len(self.users),
                pw_gid=self.groups[args[args.index("-g") + 1]].gr_gid,
                pw_dir=str(args[args.index("-d") + 1]),
            )
        if args[:2] == ("systemctl", "show"):
            return "not-found"

    def test_all_modes(self):
        m.operate("install")
        m.operate("check")
        self.assertEqual(m.ENV.stat().st_mode & 0o777, 0o600)
        token = m.ENV.read_bytes()
        original = self.users.pop("nsx-mcp")
        del self.groups["nsx-mcp"]
        (m.UNITS / m.SOCKET).unlink()
        (m.WORK / "keep").write_text("work")
        m.operate("repair")
        self.assertEqual(self.users["nsx-mcp"], original)
        self.assertTrue((m.UNITS / m.SOCKET).exists())
        m.POLICY.write_text(json.dumps({"version": 1, "auto_approve": {}}))
        policy = m.POLICY.read_bytes()
        m.operate("upgrade")
        self.assertEqual(m.POLICY.read_bytes(), policy)
        self.assertEqual(m.ENV.read_bytes(), token)
        self.assertTrue(
            any(f.read_bytes() == token for f in m.BACKUPS.rglob("runtime.env"))
        )
        m.operate("uninstall")
        self.assertFalse(m.ENV.exists())
        self.assertFalse(m.BASE.exists())
        self.assertFalse((m.UNITS / m.TARGET).exists())
        self.assertEqual((m.WORK / "keep").read_text(), "work")
        m.operate("uninstall")

    def test_refuse_collision(self):
        self.groups["claude"] = SimpleNamespace(gr_gid=122)
        with self.assertRaises(RuntimeError):
            m.operate("install")
        self.assertFalse(m.STATE.exists())

    def test_pending_queue(self):
        m.operate("install")
        q = m.QUEUE / "requests-v2"
        q.mkdir(parents=True)
        (q / "pending.json").touch()
        with self.assertRaisesRegex(RuntimeError, "pending"):
            m.operate("repair")

    def test_reject_bad_zip(self):
        f = self.root / "relay.zip"
        f.write_bytes(b"wrong")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            m.unpack(f, "amd64", self.root)
        self.assertFalse((self.root / "tunnel-client").exists())

    def test_unmanaged_and_cancel(self):
        with self.assertRaisesRegex(RuntimeError, "legacy"):
            m.operate("repair")
        m.operate("install")
        with (
            patch("builtins.input", return_value="no"),
            self.assertRaisesRegex(RuntimeError, "Cancelled"),
        ):
            m.operate("uninstall")
        self.assertTrue(m.ENV.exists())
        self.assertFalse(m.BACKUPS.exists())

    def test_uid_reuse(self):
        m.operate("install")
        del self.users["nsx-mcp"]
        with (
            patch.object(m.pwd, "getpwuid", return_value=object()),
            self.assertRaisesRegex(RuntimeError, "reused"),
        ):
            m.operate("repair")

    def test_legacy_check(self):
        m.operate("check")
        self.assertTrue(all(call[0] in ("systemctl", "runuser") for call in self.calls))
        self.assertFalse(m.STATE.exists())
