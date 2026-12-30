"""Read the current occupancy of the Petržalka swimming pool and save it to a CSV file.

Uses only the Python standard library, so there is nothing to install.

    python3 collector/collect.py            # skips when the pool is closed
    python3 collector/collect.py --force    # reads the page at any time
"""

import argparse
import csv
import re
import sys
import time as clock
import urllib.request
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://www.petrzalka.sk/plavaren/"
USER_AGENT = "pool-occupancy-collector/1.0"
LOCAL_TZ = ZoneInfo("Europe/Bratislava")
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# The pool is open 6:00-22:00. We go on a little longer to see it empty out.
FIRST_READING = time(6, 0)
LAST_READING = time(22, 15)

FIELDS = ["time_utc", "time_local", "pool", "sauna", "status"]
ATTEMPTS = 3
RETRY_WAIT_SECONDS = 15

# Alert after 3 failures in a row, then only every 50th, to avoid flooding the inbox.
ALERT_AFTER = 3
ALERT_REPEAT = 50


def is_open(now):
    return FIRST_READING <= now.astimezone(LOCAL_TZ).time() <= LAST_READING


def fetch():
    """Download the page, trying again if the connection fails."""
    request = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8", errors="replace")
        except OSError as error:  # includes HTTP errors and timeouts
            print(f"Attempt {attempt} failed: {error}", file=sys.stderr)
            if attempt == ATTEMPTS:
                raise
            clock.sleep(RETRY_WAIT_SECONDS)


def parse(html):
    """Return (pool, sauna). A number that is not on the page is None, never 0."""

    def number_after(label):
        match = re.search(label + r":\s*<strong>\s*(\d+)\s*os", html)
        return int(match.group(1)) if match else None

    return number_after("Plaváreň"), number_after("Saunový svet")


def read_occupancy():
    """Return (pool, sauna, status)."""
    try:
        html = fetch()
    except OSError:
        return None, None, "fetch_error"
    pool, sauna = parse(html)
    status = "parse_error" if pool is None or sauna is None else "ok"
    return pool, sauna, status


def save(now, pool, sauna, status, data_dir=DATA_DIR):
    """Add one row to the file of the current month, for example data/2026-12.csv."""
    local = now.astimezone(LOCAL_TZ)
    path = data_dir / f"{local:%Y-%m}.csv"
    data_dir.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        if is_new:
            writer.writerow(FIELDS)
        writer.writerow([
            now.astimezone(timezone.utc).isoformat(timespec="seconds"),
            local.isoformat(timespec="seconds"),
            pool,  # None is written as an empty cell
            sauna,
            status,
        ])
    return path


def failures_in_a_row(data_dir=DATA_DIR):
    """Count the failed readings since the last good one."""
    count = 0
    for path in sorted(data_dir.glob("*.csv"), reverse=True):
        with path.open(encoding="utf-8") as file:
            for row in reversed(list(csv.DictReader(file))):
                if row["status"] == "ok":
                    return count
                count += 1
    return count


def should_alert(failures):
    return failures == ALERT_AFTER or (failures > 0 and failures % ALERT_REPEAT == 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="read even when closed")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    if not args.force and not is_open(now):
        print("The pool is closed, nothing to do.")
        return 0

    pool, sauna, status = read_occupancy()
    # Take the time again: retries may have delayed the reading.
    path = save(datetime.now(timezone.utc), pool, sauna, status)
    print(f"pool={pool} sauna={sauna} status={status} -> {path.name}")

    failures = failures_in_a_row()
    if should_alert(failures):
        print(f"{failures} readings in a row failed. Did the page change?", file=sys.stderr)
        return 1  # the workflow run fails, and GitHub notifies the owner
    return 0


if __name__ == "__main__":
    sys.exit(main())
