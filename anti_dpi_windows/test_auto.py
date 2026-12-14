import unittest
import tempfile
import os
from unittest.mock import patch, Mock
from pathlib import Path
import app
from engine import BASE_PROFILES, DISCORD, YOUTUBE, PROFILES, EngineError, engine_command


def result(delay, code=200):
    return {"youtube": {"code": code, "ms": delay}, "discord": {"code": 200, "ms": delay}}


class AutoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.client = app.App(Path("."))
        self.client._saved = "Standard"
        self.engine = self.client._engine = Mock(running=True)
        self.client._expected_running = True
        self.client._schedule = Mock()
        self.engine.stop.side_effect = lambda: setattr(self.engine, "running", False)
        self.engine.start.side_effect = lambda name: setattr(self.engine, "running", True)
        self.addCleanup(self.client._close)

    def scan(self, reports):
        with patch.object(app.time, "sleep"), patch.object(app, "measure", side_effect=reports) as probe:
            self.client._scan(0)
            return probe.call_count

    def test_first_scan_and_reopen(self):
        self.client._saved = None
        self.assertEqual(self.scan([{}, result(110), result(30), result(60)]), 4)
        self.assertEqual(self.client._profile, "Split")
        reopened = app.App(Path("."))
        self.assertEqual(reopened._saved, "Split")
        reopened._engine = self.engine
        reopened._schedule = Mock()
        self.engine.running = False
        self.engine.start.reset_mock()
        reopened.toggle()
        self.engine.start.assert_called_once_with("Split")
        self.engine.stop.reset_mock()
        with patch.object(app, "measure", return_value=result(220)) as probe:
            reopened._scan(reopened._epoch)
        probe.assert_called_once()
        self.engine.stop.assert_not_called()
        reopened._close()

    def test_no_working_profile(self):
        self.client._saved = None
        self.assertEqual(self.scan([{}] * 4), 4)
        self.assertFalse(self.client._settings.exists())

    def test_invalid_saved_profile(self):
        self.client._settings.parent.mkdir()
        self.client._settings.write_text("invalid")
        self.assertIsNone(app.App(Path("."))._saved)

    def test_pick(self):
        self.assertEqual(self.scan([result(15, 403), result(15, 403), result(70), result(10)]), 3)
        self.engine.start.assert_called_once_with("Split")
        self.assertEqual(self.client._profile, "Split")
        self.assertEqual(self.client._report, result(70))
        self.assertEqual(app.App(Path("."))._saved, "Split")
        self.assertTrue(895 < self.client._schedule.call_args.args[0] <= 900)

    def test_healthy_no_restart(self):
        self.client._profile = "Disorder"
        for _ in range(3):
            self.assertEqual(self.scan([result(1200), result(5)]), 1)
        self.engine.start.assert_not_called()
        self.engine.stop.assert_not_called()
        self.assertEqual(self.client._profile, "Disorder")

    def test_transient_failure(self):
        self.assertEqual(self.scan([{}, result(110)]), 2)
        self.engine.stop.assert_not_called()
        self.engine.start.assert_not_called()

    def test_all_failed(self):
        self.assertEqual(self.scan([{}] * 5), 5)
        self.assertEqual(self.client._profile, "Standard")
        self.assertTrue(self.client._message)

    def test_cancel(self):
        def stop():
            self.client.toggle()
            return result(40)
        self.assertEqual(self.scan(stop), 1)
        self.client._schedule.assert_not_called()
        self.assertFalse(self.engine.running)

    def test_manual(self):
        self.client._mode = "Standard"
        self.assertEqual(self.scan([result(44)]), 1)
        self.client._schedule.assert_not_called()
        self.engine.stop.assert_not_called()

    def test_skip(self):
        def start(name):
            if name == "Split":
                raise EngineError("test")
            self.engine.running = True
        self.engine.start.side_effect = start
        self.assertEqual(self.scan([{}, {}, result(90)]), 3)
        self.assertEqual(self.client._profile, "Split+")

    def test_restore(self):
        self.scan([{}, {}, RuntimeError()])
        self.assertEqual(self.client._profile, "Standard")
        self.assertTrue(self.engine.running)

    def test_distinct(self):
        self.assertEqual(len({tuple(engine_command(Path("."), name)) for name in PROFILES}), 16)

    def test_pairs_keep_services_separate(self):
        for name, (yt, dc) in PROFILES.items():
            if yt == dc:
                continue
            command = engine_command(Path("."), name)
            for domains, mode in ((YOUTUBE, yt), (DISCORD, dc)):
                start = command.index("--hostlist-domains=" + ",".join(domains))
                self.assertIn("--lua-desync=" + BASE_PROFILES[mode], command[start:command.index("--new", start)])
            self.assertEqual(command[command.index("--filter-udp=443"):],
                             engine_command(Path("."))[engine_command(Path(".")).index("--filter-udp=443"):])

    def test_pair_fallback_and_reopen(self):
        self.client._saved = None
        discord_only = result(90, 403)
        youtube_only = {"youtube": {"code": 200}, "discord": {"code": 403}}
        self.assertEqual(self.scan([discord_only, youtube_only, {}, {}, result(40)]), 5)
        self.assertEqual(self.client._profile, "Split / Standard")
        self.assertEqual(app.App(Path("."))._saved, "Split / Standard")
        self.engine.start.reset_mock()
        self.assertEqual(self.scan([result(80)]), 1)
        self.engine.start.assert_not_called()

    def test_failed_pair_falls_back_to_original(self):
        self.client._saved = None
        self.assertEqual(self.scan([result(90, 403), {"youtube": {"code": 204}}, {}, {}, {}]), 5)
        self.assertEqual(self.client._profile, "Standard")
        self.assertFalse(self.client._settings.exists())

    def test_shutdown(self):
        self.client._close()
        self.assertEqual(self.scan([]), 0)
        self.client._schedule.assert_not_called()


if __name__ == "__main__":
    unittest.main()
