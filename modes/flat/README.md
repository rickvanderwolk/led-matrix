# Flat

An apartment building seen from across the street. Every LED is a window: eight floors of flats with one to three windows each, and the entrance hall on the ground floor.

The building runs on the real clock and has a history. People moved in when it was finished in 1974; since then they have found partners, had children, grown old, moved away and died, and new people moved in. At startup that history is played month by month up to today, so the building is always the same for the same seed.

Every household has its own rhythm, and every person their own work, commute, bedtime, hobbies, holidays and habits. What you see are the lights that follow from that:

- Kitchens in the morning, empty windows during the day, curtains closing at dusk, TVs in the evening (news, football, films and children's TV each have their own light), the last lamp going out late at night.
- In the night: someone getting up for the toilet (the hall light through the bedroom door), a glass of water, a baby that needs feeding, a phone in bed.
- Lights only go on when it's dark enough, so the seasons and the weather show: lamps at 16:30 on a grey December afternoon, none at 18:00 in June.
- The calendar: weekends, Dutch public holidays and school holidays, two weeks of darkness when a family is on holiday, Sinterklaas, Christmas trees, New Year's Eve with fireworks reflected in the windows.
- Life over the years: moving day with bare bulbs, a flat being renovated, a viewing, a newborn, a child's night light.

Most of it happens out of sight. The log tells what goes on: who leaves for work, whose train is late, who moves in.

## Settings

In `config.json`, under `"mode_settings": {"flat": {...}}`:

- `seed`: another number gives another building with other people (default 8)
- `journal`: `all` (every coming and going), `life` (only moves, births, deaths) or `off` (default `all`)
- `latitude` and `longitude`: where the building stands, for sunrise and sunset (default 51.8, 5.6)
- `speed`: `1` is real time (default); `60` makes an hour pass in a minute, to watch a day in the visualizer
- `start`: a time like `"18:30"` to start at, together with `speed`

## Looking inside

`report.py` shows the residents, recent life events and a day per flat as a timeline, without LEDs:

```bash
python3 modes/flat/report.py                  # today
python3 modes/flat/report.py --flat 3.02      # one flat: everyone's day
python3 modes/flat/report.py --date 2026-12-31 --all
python3 modes/flat/report.py --history        # every life event since 1974
```
