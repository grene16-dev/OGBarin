from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools.launcher import launcher


class TestLauncherPidfile(unittest.TestCase):
    def test_pid_file_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "server.pid"
            original = launcher._pid_file_path
            launcher._pid_file_path = lambda: p  # type: ignore[assignment]
            try:
                launcher._write_pid_file(1234, 8011)
                self.assertTrue(p.exists())
                data = launcher._read_pid_file()
                self.assertEqual(data, {"pid": 1234, "port": 8011})
                launcher._remove_pid_file()
                self.assertFalse(p.exists())
            finally:
                launcher._pid_file_path = original  # type: ignore[assignment]

    def test_reuse_state_machine_unhealthy_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "server.pid"
            p.write_text(json.dumps({"pid": 2222, "port": 8012}), encoding="utf-8")

            original_pid_path = launcher._pid_file_path
            original_alive = launcher._is_pid_alive
            original_ours = launcher._is_our_server_process
            original_health = launcher._health_ok
            original_terminate = launcher._terminate_pid_tree
            terminated: list[int] = []
            launcher._pid_file_path = lambda: p  # type: ignore[assignment]
            launcher._is_pid_alive = lambda pid: True  # type: ignore[assignment]
            launcher._is_our_server_process = lambda pid: True  # type: ignore[assignment]
            launcher._health_ok = lambda port: False  # type: ignore[assignment]
            launcher._terminate_pid_tree = lambda pid: terminated.append(pid)  # type: ignore[assignment]
            try:
                reused, port = launcher._maybe_reuse_or_cleanup_recorded_server()
                self.assertFalse(reused)
                self.assertIsNone(port)
                self.assertEqual(terminated, [2222])
                self.assertFalse(p.exists())
            finally:
                launcher._pid_file_path = original_pid_path  # type: ignore[assignment]
                launcher._is_pid_alive = original_alive  # type: ignore[assignment]
                launcher._is_our_server_process = original_ours  # type: ignore[assignment]
                launcher._health_ok = original_health  # type: ignore[assignment]
                launcher._terminate_pid_tree = original_terminate  # type: ignore[assignment]


if __name__ == "__main__":
    unittest.main(verbosity=2)
