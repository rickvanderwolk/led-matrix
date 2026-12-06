# Flat

An apartment building seen from across the street. Every LED is a window: eight floors of flats with one to three windows each, and a stairwell running up the facade above the front door.

The building runs on the real clock and has a history. People moved in when it was finished in 1974; since then they have found partners, had children, grown old, moved away and died, and new people moved in. At startup that history is played month by month up to today, so the building is always the same for the same seed.

Every household has its own rhythm, and every person their own work, commute, bedtime, hobbies, holidays and habits. What you see are the lights that follow from that:

- Kitchens in the morning, empty windows during the day, curtains closing at dusk, TVs in the evening (news, football, films and children's TV each have their own light), the last lamp going out late at night.
- In the night: someone getting up for the toilet (the hall light through the bedroom door), a glass of water, a baby that needs feeding, a phone in bed.
- Lights only go on when it's dark enough, so the seasons and the weather show: lamps at 16:30 on a grey December afternoon, none at 18:00 in June.
- The calendar: weekends, Dutch public holidays and school holidays, two weeks of darkness when a family is on holiday, Sinterklaas, Christmas trees, New Year's Eve with fireworks reflected in the windows.
- Life over the years: moving day with bare bulbs, a flat being renovated, a viewing, a newborn, a child's night light.
- Lights change by the second, not on the whole minute. Walking from one room to the next, the new room's light comes on a few seconds before or after the old one goes out; someone coming home switches on just after the stairwell light reached their floor.
- Walls are thin. Guests or a party after half past ten, or a baby in the night, can wake the neighbours next door, above or below: their bedside lamp or phone comes on, and the lost sleep counts like any short night. Now and then someone gets up to complain and walks over through the stairwell. The log says who woke whom.
- The stairwell works by the second. Every landing has a motion-sensor light, so someone coming home shows as a light climbing from the front door floor by floor, and a moment later their window comes on. Older residents take the stairs more slowly, children run. Neighbours visiting each other walk from landing to landing without using the front door.
- There is one TV broadcast for everyone: a few channels with their own schedule, the news at eight, football on Wednesday and weekend evenings with half time in the studio. Homes tuned to the same channel flicker in step; streaming is their own.

People also carry their days with them. Short nights add up, and someone who is tired goes to bed early or sleeps in at the weekend. Overtime in a busy week builds stress (later to bed, more restless nights), a free day or a holiday lets it go. Someone who hasn't seen anyone for a while goes out sooner or has people over; after an illness come a few quiet days. Neighbours become friends and visit each other, and a grown-up child sometimes moves into an empty flat a few floors up and comes to dinner.

Most of it happens out of sight. The log tells what goes on: who leaves for work, whose train is late, who moves in.

## Fate

Until the building is first switched on, its history follows from the seed: every building with the same seed starts with the same residents. From that first day on, each new day gets a fresh random number the first time it's lived, written to `flat-<seed>.fate` next to `config.json`. Days already lived replay exactly after a restart or when the mode comes back in a playlist; days to come are open, so every installation goes its own way.

`flat-<seed>.cache` next to it keeps the building's history and everyone's state, so a restart is quick (on a Pi Zero the first start after an update takes up to a minute, later ones a few seconds). Deleting it is harmless. While the mode isn't shown, the building lives on: when it comes back, the missed days (up to two weeks) are lived again first.

Watching with `speed` or `start` is a preview: it reads the fate but doesn't write it.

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
python3 modes/flat/report.py --config /path/to/config.json   # use the fate next to that config
```

After each household the report notes who is tired, wants company, is stressed or recovering. Days that haven't been lived yet are a possible future: each run of the report shows another one.
