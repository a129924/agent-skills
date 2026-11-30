"""Controlled regressions for the App-owned handoff and the boundary with the worker."""

from __future__ import annotations

import asyncio
import select
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ssh_connection import Stop  # noqa: E402
from ssh_download import destination_identity, open_destination  # noqa: E402
import ssh_session_client as client  # noqa: E402
from ssh_session_config import Snapshot  # noqa: E402
from ssh_session_protocol import FRAME_LIMIT, Request, decode, encode  # noqa: E402
from ssh_session_supervisor import Session, require_same_python_runtime  # noqa: E402


def intent(**fields):
    return {"task": "0" * 32, "target": "account@localhost", "user": "account",
            "host": "localhost", "port": 22, "operation": "exec",
            "command": "hostname && id -un", **fields}


class ProtocolTests(unittest.TestCase):
    def test_exact_request_and_bounded_output(self):
        request = intent()
        self.assertEqual(Request.parse(request).wire(), request)
        result = {"stdout": "\x00" * 65536, "stderr": "\x00" * 65536}
        self.assertEqual(decode(encode(result)), result)
        for frame in (b'{"kind":"one","kind":"two"}\n', b"x" * (FRAME_LIMIT + 1)):
            with self.assertRaises(Stop):
                decode(frame)
        for invalid in (intent(password="excluded"), intent(port=True), intent(command="id\nwhoami")):
            with self.assertRaises(Stop):
                Request.parse(invalid)

    def test_request_preserves_operation_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = str(Path(tmp).resolve())
            for operation in ("download-file", "download-directory"):
                wire = intent(operation=operation, remote="/exports/report", parent=parent, name="copy")
                del wire["command"]
                self.assertEqual(Request.parse(wire).wire(), wire)
                with self.assertRaises(Stop):
                    Request.parse({**wire, "name": "../../other"})
        login = intent(operation="login-check")
        del login["command"]
        self.assertEqual(Request.parse(login).operation, "login-check")

    @unittest.skipUnless(Path("/usr/bin/ssh").is_file(), "OpenSSH required")
    def test_snapshot_preserves_alias_and_detects_config_include_and_trust_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            conf, include, trust = (base / name for name in ("config", "included", "known_hosts"))
            conf.write_text(f'Include "{include}"\nInclude "{base}/extra*"\n')
            include.write_text(f'Host alias\n  HostName localhost\n  User account\n  UserKnownHostsFile "{trust}"\n')
            trust.write_text("# initially empty\n")
            private = base / "lease"
            private.mkdir(mode=0o700)
            request = Request.parse(intent(target="alias", config=str(conf)))
            snapshot = Snapshot(private, request, time.monotonic() + 10)
            self.assertEqual(snapshot.target.endpoint, request.endpoint)
            self.assertNotEqual(snapshot.target.config, conf)
            snapshot.check()
            trust.write_text("# changed\n")
            with self.assertRaisesRegex(Stop, "changed"):
                snapshot.check()
            self.assertEqual(Path(snapshot.target.effective["userknownhostsfile"]).read_text(), "# initially empty\n")

    @unittest.skipUnless(Path("/usr/bin/ssh").is_file(), "OpenSSH required")
    def test_snapshot_keeps_host_key_updates_off_with_default_known_hosts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            conf, lease = root / "config", root / "lease"
            lease.mkdir(mode=0o700)
            conf.write_text("Host alias\n  HostName localhost\n  User account\n")
            request = Request.parse(intent(target="alias", config=str(conf)))
            snapshot = Snapshot(lease, request, time.monotonic() + 10)
            self.assertEqual(snapshot.target.endpoint, request.endpoint)
            self.assertIn("updatehostkeys false", snapshot.effective(snapshot.target.config, time.monotonic() + 5))
            self.assertIn("UpdateHostKeys no", snapshot.target.config.read_text())

    @unittest.skipUnless(Path("/usr/bin/ssh").is_file(), "OpenSSH required")
    def test_snapshot_rejects_match_exec_without_running_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            conf, sentinel, lease = root / "config", root / "should-not-exist", root / "lease"
            lease.mkdir(mode=0o700)
            conf.write_text(f'Match exec "touch {sentinel}"\n  User other\n')
            with self.assertRaisesRegex(Stop, "Match exec"):
                Snapshot(lease, Request.parse(intent(config=str(conf))), time.monotonic() + 10)
            self.assertFalse(sentinel.exists())

    def test_lease_reaps_before_ssh_starts_on_owner_eof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            script = ("import sys, time; from pathlib import Path; "
                      "from ssh_session_supervisor import reap_on_owner_exit; "
                      "import ssh_session_supervisor as owner; owner.RUNTIME = Path(sys.argv[1]); "
                      "raise SystemExit(reap_on_owner_exit(time.monotonic() + 5))")
            process = subprocess.Popen([sys.executable, "-B", "-c", script, str(root)],
                                       cwd=Path(__file__).resolve().parents[1] / "scripts",
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            with process:
                assert process.stdout is not None
                name = process.stdout.readline().strip()
                self.assertTrue(name.startswith("lease-"))
                (root / name / "owned-snapshot").write_text("disposable")
                self.assertEqual(process.communicate(timeout=5)[1], None)
            self.assertEqual(process.returncode, 0)
            self.assertFalse((root / name).exists())

    def test_worker_identity_compares_kernel_images_not_the_python_shim(self):
        image = "/installed/Python.framework/Resources/Python.app/Contents/MacOS/Python"
        helper = Path("/native/askpass")
        with patch("ssh_session_supervisor.native_identity", side_effect=[{"path": image}, {"path": image}]):
            require_same_python_runtime(helper, 123)
        with patch("ssh_session_supervisor.native_identity", side_effect=[{"path": "/other"}, {"path": image}]):
            with self.assertRaisesRegex(Stop, "pinned Python runtime"):
                require_same_python_runtime(helper, 123)

    def test_changed_parent_fails_before_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            parent = root / "destination"
            parent.mkdir(mode=0o700)
            identity = destination_identity(parent)
            parent.rename(root / "previous")
            parent.mkdir(mode=0o700)
            with self.assertRaisesRegex(Stop, "changed"):
                with open_destination(parent, identity):
                    self.fail("replacement directory received write authority")


class ClientHandoffTests(unittest.TestCase):
    def exchange(self, fragments, *, closure, outcome):
        request = Request.parse(intent())
        app_fd, input_fd = 7, 8
        app = MagicMock()
        app.__enter__.return_value = app
        app.fileno.return_value = app_fd
        app.recv.side_effect = [encode({"kind": "enter-code"}), closure]
        readiness = [([app_fd], [], []), *[([input_fd], [], []) for _ in fragments], ([app_fd], [], [])]
        with (patch.object(client, "connect", return_value=app),
              patch.object(client.sys, "stdin", SimpleNamespace(fileno=lambda: input_fd)),
              patch.object(client.os, "read", side_effect=fragments),
              patch.object(client.select, "select", side_effect=readiness) as select_next,
              patch("builtins.print")):
            if isinstance(outcome, str):
                with self.assertRaisesRegex(Stop, outcome):
                    client.run(request)
            else:
                self.assertEqual(client.run(request), outcome)
            for call in select_next.call_args_list[1:len(fragments)+1]:
                self.assertEqual(call.args[0], [app_fd, input_fd])
                self.assertGreater(call.args[3], 0)
        return [decode(call.args[0]) for call in app.sendall.call_args_list]

    def test_fragmented_code_redeems_only_once(self):
        sent = self.exchange([b"ABCDEF12", b"34567890", b"\n"],
                             closure=encode({"kind": "closed", "outcome": "ok", "state": "closed"}),
                             outcome=0)
        self.assertEqual(sent[-1], {"kind": "redeem", "task": intent()["task"], "code": "ABCDEF1234567890"})
        self.assertEqual([item["kind"] for item in sent], ["start", "redeem"])

    def test_partial_code_does_not_prevent_app_closure(self):
        sent = self.exchange([b"ABCDEF12"], closure=b"", outcome="App closed")
        self.assertEqual([item["kind"] for item in sent], ["start"])

    def test_partial_code_eof_and_oversize_are_rejected(self):
        for fragments in ([b"ABCDEF12", b""], [b"A"*16, b"BB"]):
            with self.subTest(fragments=fragments):
                sent = self.exchange(fragments, closure=b"", outcome="expected the code")
                self.assertEqual([item["kind"] for item in sent], ["start"])


class WorkerExitTests(unittest.TestCase):
    def exercise_worker(self, *, stop):
        fixture = """
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
import ssh_session_worker as worker

def execute(*args):
    worker.send("running")
    try:
        time.sleep(float(sys.argv[1]))
        return {"status": "ok"}
    finally:
        worker.send("operation-cleaned")

master = SimpleNamespace(identity=lambda: (1, 2, 3), require_same=lambda identity: None)
with patch.object(worker, "Target"), patch.object(worker, "Master", return_value=master), patch.object(worker, "execute_operation", execute):
    raise SystemExit(worker.main())
"""
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        process = subprocess.Popen([sys.executable, "-B", "-c", fixture, "30" if stop else "0.2"],
                                   cwd=scripts, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        self.addCleanup(self.close_worker, process)
        assert process.stdin is not None and process.stdout is not None and process.stderr is not None
        setup = {"request": intent(), "config": "/fixture", "socket": "/fixture",
                 "identity": [1, 2, 3], "deadline": time.monotonic() + 30, "destination": None}
        process.stdin.write(encode(setup))
        process.stdin.flush()
        self.assertTrue(select.select([process.stdout], [], [], 5)[0])
        self.assertEqual(decode(process.stdout.readline())["kind"], "prepared")
        process.stdin.write(encode({"kind": "dispatch"}))
        process.stdin.flush()
        self.assertTrue(select.select([process.stdout], [], [], 5)[0])
        self.assertEqual(decode(process.stdout.readline())["kind"], "running")
        if stop:
            process.stdin.close()
        # The successful worker must exit while the supervisor's writer is
        # still open. Closing it here could conceal the finalization crash.
        returncode = process.wait(timeout=5)
        messages = [decode(line) for line in process.stdout]
        errors = process.stderr.read().decode(errors="replace")
        self.assertEqual(returncode, 1 if stop else 0, errors)
        self.assertEqual(messages, [{"kind": "operation-cleaned"}] if stop else
                         [{"kind": "operation-cleaned"}, {"kind": "result", "result": {"status": "ok"}}])
        self.assertEqual(errors, "")

    @staticmethod
    def close_worker(process):
        if process.poll() is None:
            process.kill()
        process.wait()
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()

    def test_worker_exits_while_supervisor_input_stays_open(self):
        self.exercise_worker(stop=False)

    def test_worker_cleans_up_if_supervisor_closes_input_during_operation(self):
        self.exercise_worker(stop=True)


class Writer:
    def __init__(self):
        self.messages = []

    def write(self, frame):
        self.messages.append(decode(frame))

    async def drain(self):
        pass


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runtime = Path(folder.name).resolve()
        override = patch("ssh_session_supervisor.RUNTIME", self.runtime)
        override.start()
        self.addCleanup(override.stop)
        self.app, self.client = Writer(), Writer()
        self.session = Session(self.app, self.client, Path("/unused"), Path("/unused"), Request.parse(intent()))

    async def advance(self, code, *, stop=False, lost=False):
        session = self.session
        reader = asyncio.StreamReader()
        master = SimpleNamespace(path=Path("/unused"))
        async def execute(_master, _snapshot, _destination):
            session.dispatched = True
            if lost:
                raise Stop("operation", "local cancellation")
            self.assertTrue((session.lease / "consumed").exists())
            return {"status": "ok", "ssh_exit_code": 0}
        async def start_lease():
            session.lease = Path(tempfile.mkdtemp(prefix="lease-", dir=self.runtime))
            stat = session.lease.stat()
            session.lease_identity = (stat.st_dev, stat.st_ino)
        with (patch.object(session, "start_lease", AsyncMock(side_effect=start_lease)),
              patch("ssh_session_supervisor.Snapshot"),
              patch.object(session, "launch_master", AsyncMock(return_value=master)),
              patch.object(session, "execute", AsyncMock(side_effect=execute)) as dispatch,
              patch("ssh_session_supervisor.secrets.token_hex", return_value="AB" * 8)):
            task = asyncio.create_task(session.run(reader))
            for _ in range(250):
                if self.app.messages and self.app.messages[-1]["state"] == "approval":
                    session.app_message({"kind": "approve"})
                    break
                await asyncio.sleep(0.002)
            for _ in range(250):
                if self.client.messages and self.client.messages[-1]["kind"] == "enter-code":
                    if stop:
                        session.app_message({"kind": "stop"})
                    reader.feed_data(encode({"kind": "redeem", "task": "0" * 32, "code": code}))
                    break
                await asyncio.sleep(0.002)
            await asyncio.wait_for(task, 3)
            self.assertFalse(session.lease.exists())
            self.assertEqual(self.client.messages[-1]["state"], "closed")
            return dispatch.await_count, self.client.messages[-1]["outcome"]

    async def test_single_redeem_and_confirmed_cleanup(self):
        self.assertEqual(await self.advance("AB" * 8), (1, "ok"))

    async def test_wrong_code_never_dispatches(self):
        self.assertEqual(await self.advance("00" * 8), (0, "stopped"))

    async def test_stop_before_dispatch(self):
        self.assertEqual(await self.advance("AB" * 8, stop=True), (0, "stopped"))

    async def test_stop_is_processed_during_config_validation(self):
        entered, release = threading.Event(), threading.Event()

        def slow_check():
            entered.set()
            self.assertTrue(release.wait(2))

        task = asyncio.create_task(self.session.validate(slow_check, time.monotonic() + 5))
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait, 2))
            self.session.app_message({"kind": "stop"})
        finally:
            release.set()
        with self.assertRaises(Stop):
            await asyncio.wait_for(task, 3)
        self.assertFalse(self.session.dispatched)

    async def test_dispatched_loss_is_unknown(self):
        self.assertEqual(await self.advance("AB" * 8, lost=True), (1, "unknown"))


if __name__ == "__main__":
    unittest.main()
