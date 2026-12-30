import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import collect

PAGE = """<div class="szp-occupancy">
<h4><strong>MOMENTÁLNA OBSADENOSŤ</strong></h4>
<ul>
<li>Plaváreň: <strong>126 osôb</strong><sup>*</sup></li>
<li>Saunový svet: <strong>7 osôb</strong><sup>**</sup></li>
</ul></div>"""


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class ParseTest(unittest.TestCase):
    def test_reads_both_numbers(self):
        self.assertEqual(collect.parse(PAGE), (126, 7))

    def test_zero_is_a_real_reading(self):
        self.assertEqual(collect.parse(PAGE.replace("126", "0")), (0, 7))

    def test_singular_word(self):
        self.assertEqual(collect.parse(PAGE.replace("7 osôb", "1 osoba")), (126, 1))

    def test_missing_number_is_none(self):
        self.assertEqual(collect.parse("<p>Údržba</p>"), (None, None))


class OpeningHoursTest(unittest.TestCase):
    def test_winter_time(self):  # UTC+1
        self.assertFalse(collect.is_open(utc(2026, 12, 30, 4, 59)))
        self.assertTrue(collect.is_open(utc(2026, 12, 30, 5, 0)))
        self.assertTrue(collect.is_open(utc(2026, 12, 30, 21, 15)))
        self.assertFalse(collect.is_open(utc(2026, 12, 30, 21, 16)))

    def test_summer_time(self):  # UTC+2
        self.assertTrue(collect.is_open(utc(2026, 7, 1, 4, 0)))
        self.assertFalse(collect.is_open(utc(2026, 7, 1, 20, 16)))


class ReadTest(unittest.TestCase):
    def test_failed_download_is_retried_then_reported(self):
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError) as opened, \
                mock.patch("collect.clock.sleep"):
            self.assertEqual(collect.read_occupancy(), (None, None, "fetch_error"))
        self.assertEqual(opened.call_count, collect.ATTEMPTS)

    def test_changed_page_keeps_the_number_it_finds(self):
        with mock.patch("collect.fetch", return_value=PAGE.replace("Saunový", "Nový")):
            self.assertEqual(collect.read_occupancy(), (126, None, "parse_error"))


class SaveTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / "data"

    def test_one_file_per_local_month_with_one_header(self):
        collect.save(utc(2026, 12, 30, 17, 50), 126, 7, "ok", self.data)
        path = collect.save(utc(2026, 12, 30, 18, 0), None, None, "fetch_error", self.data)
        self.assertEqual(path.name, "2026-12.csv")
        self.assertEqual(path.read_text().splitlines(), [
            "time_utc,time_local,pool,sauna,status",
            "2026-12-30T17:50:00+00:00,2026-12-30T18:50:00+01:00,126,7,ok",
            "2026-12-30T18:00:00+00:00,2026-12-30T19:00:00+01:00,,,fetch_error",
        ])

    def test_failures_are_counted_across_months(self):
        collect.save(utc(2026, 12, 31, 20, 0), 5, 1, "ok", self.data)
        collect.save(utc(2026, 12, 31, 20, 10), None, None, "fetch_error", self.data)
        collect.save(utc(2027, 1, 1, 5, 0), None, None, "parse_error", self.data)
        self.assertEqual(collect.failures_in_a_row(self.data), 2)

    def test_alert_schedule(self):
        alerts = [n for n in range(101) if collect.should_alert(n)]
        self.assertEqual(alerts, [3, 50, 100])


if __name__ == "__main__":
    unittest.main()
