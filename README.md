# pool-stats

Records how many people are in the [Petržalka swimming pool](https://www.petrzalka.sk/plavaren/)
and its sauna, to learn when it is busy and when it is quiet.

## How it works

1. GitHub Actions starts `collector/collect.py` about every 10 minutes during opening hours.
2. The script reads the two numbers from the public page.
3. The reading is added to a CSV file in `data/`, one file per month, and committed.

GitHub can start scheduled runs late or skip some, so always use the saved time and
do not assume that readings are exactly 10 minutes apart.

## Data

| Column | Meaning |
|---|---|
| `time_utc` | Time of the reading in UTC |
| `time_local` | The same time in Bratislava |
| `pool` | People in the pool (official maximum 160, including wellness) |
| `sauna` | People in the sauna (official maximum 15) |
| `status` | `ok`, `fetch_error` (page not reachable) or `parse_error` (number not found) |

An empty number means "unknown", not zero. The counter may include people in the
changing rooms, so it can go above the maximum.

## Run it yourself

Needs Python 3.9 or newer and no other packages. On Windows, also run `pip install tzdata` once.

```bash
python3 collector/collect.py --force
python3 -m unittest discover -s tests -v
```

## Next steps

- [x] Collect data
- [ ] Add weather and holidays
- [ ] Analysis and dashboard
- [ ] Model that predicts occupancy
