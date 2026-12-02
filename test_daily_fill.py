import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from daily_fill import india_date, reserve_attempt, submit, validate_entry, wait_until_target_time


class JournalGuardsTest(unittest.TestCase):
    def test_wait_until_target_time_no_wait_when_passed(self):
        # Target in past should not sleep
        wait_until_target_time(target_hour=0, target_minute=0, max_wait_seconds=60)

    def test_missing_entry_without_auto_raises(self):
        proc = subprocess.run(
            [sys.executable, "daily_fill.py", "--entry", "nonexistent_entry_file.json"],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not found", proc.stderr + proc.stdout)

    def test_invalid_auth_state_json_env_raises(self):
        env = dict(os.environ)
        env["AUTH_STATE_JSON"] = "{invalid-json"
        proc = subprocess.run(
            [sys.executable, "daily_fill.py", "--auto"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not valid JSON", proc.stderr + proc.stdout)

    def test_confirmed_state_skips_duplicate_submission(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            auth = tmp / "auth.json"
            auth.write_text("{}", encoding="utf-8")
            state_dir = tmp / "state"
            state_dir.mkdir()
            today = india_date()
            (state_dir / f"{today}.json").write_text(
                json.dumps({"date": today, "status": "confirmed"}),
                encoding="utf-8",
            )
            entry = {**self.entry(), "date": today}
            # Should skip cleanly without launching Playwright or raising
            submit(entry, "student@kalvium.community", auth, state_dir)

    def test_attempting_state_blocks_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            auth = tmp / "auth.json"
            auth.write_text("{}", encoding="utf-8")
            state_dir = tmp / "state"
            today = india_date()
            reserve_attempt(state_dir, today)
            entry = {**self.entry(), "date": today}
            with self.assertRaises(ValueError):
                submit(entry, "student@kalvium.community", auth, state_dir)
    def entry(self):
        return {"date": "2026-09-14", "attendance": "present", "tasks": "Implemented the project search filter.", "solved": "Fixed search state resetting on navigation.", "pending": "Keyboard navigation remains unfinished.", "plan": "Finish keyboard navigation and test it."}

    def test_india_date_crosses_utc_midnight(self):
        self.assertEqual(india_date(datetime(2026, 9, 13, 20, 0, tzinfo=timezone.utc)), "2026-09-14")

    def test_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            india_date(datetime(2026, 9, 14))

    def test_dated_complete_entry_keeps_exact_answers(self):
        entry = self.entry()
        self.assertEqual(validate_entry(entry, "2026-09-14"), entry)

    def test_stale_and_future_entries_rejected(self):
        for date in ["2026-09-13", "2026-09-15"]:
            with self.subTest(date=date), self.assertRaises(ValueError):
                validate_entry({**self.entry(), "date": date}, "2026-09-14")

    def test_every_missing_answer_rejected(self):
        for key in ["tasks", "solved", "pending", "plan"]:
            for value in [None, "", "   ", 123]:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    validate_entry({**self.entry(), key: value}, "2026-09-14")

    def test_attendance_is_not_assumed(self):
        for attendance in [None, "unknown"]:
            with self.subTest(attendance=attendance), self.assertRaises(ValueError):
                validate_entry({**self.entry(), "attendance": attendance}, "2026-09-14")

    def test_days_without_work_need_no_fictional_answers(self):
        for attendance in ["holiday", "not_scheduled", "absent"]:
            entry = {"date": "2026-09-14", "attendance": attendance}
            self.assertEqual(validate_entry(entry, "2026-09-14"), entry)

    def test_duplicate_or_uncertain_attempt_blocks_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            self.assertTrue(reserve_attempt(state, "2026-09-14").is_file())
            with self.assertRaises(ValueError):
                reserve_attempt(state, "2026-09-14")
            self.assertTrue(reserve_attempt(state, "2026-09-15").is_file())


if __name__ == "__main__":
    unittest.main()
