"""
Config loading and resolving values that change over time.

No hardware imports here, so main.py can use this without touching the LEDs.
"""

import json
import os
import random
import re
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODES_DIR = os.path.join(BASE_DIR, "modes")
DEFAULT_BRIGHTNESS = 0.2
DEFAULT_PLAYLIST_MINUTES = 60

# Keys that were renamed, still accepted: old name -> new name
RENAMED_KEYS = {
    "selected_mode": "mode",
    "modes": "mode_settings",
}

# Settings a mode can't do without. "all" skips these modes until the setting is there.
REQUIRED_SETTINGS = {
    "ntfy-sh": "topic",
}

_warned = set()


def warn_once(message):
    # The config is re-read every few seconds; don't repeat the same warning in the log
    if message not in _warned:
        _warned.add(message)
        print(message)


def path():
    return os.environ.get("LEDMATRIX_CONFIG") or os.path.join(BASE_DIR, "config.json")


def load(config_path=None):
    config_path = config_path or path()
    if not os.path.exists(config_path):
        return {}
    with open(config_path) as f:
        return json.load(f)


def upgrade(config):
    """Rename old keys to their current names."""
    # Rename in place to keep the key order; a key that already uses the new name wins
    renamed = {}
    for key, value in config.items():
        new = RENAMED_KEYS.get(key, key)
        if new != key and new in config:
            continue
        renamed[new] = value
    return renamed


def current(config_path=None, now=None):
    """The config file as it applies right now, including choices made with the remote."""
    config_path = config_path or path()
    return active(load(config_path), now, load_override(config_path))


TIMED_KEYS = ("mode", "skip_modes", "brightness", "switch_every", "shuffle")

# Keys the remote can set. Its choices are kept apart from config.json, in override.json:
# {"brightness": {"value": 0, "since": "2026-01-01T23:10:00"}}
OVERRIDE_KEYS = ("mode", "brightness")


def override_path(config_path=None):
    return os.environ.get("LEDMATRIX_OVERRIDE") or os.path.join(
        os.path.dirname(os.path.abspath(config_path or path())), "override.json")


def load_override(config_path=None):
    """The remote's choices. Missing or unreadable means there are none."""
    try:
        with open(override_path(config_path)) as f:
            override = json.load(f)
    except (OSError, ValueError):
        return {}
    return override if isinstance(override, dict) else {}


def save_override(changes, config_path=None, now=None):
    """Set the remote's choice for the keys in changes; None clears all of them."""
    target = override_path(config_path)
    if changes is None:
        override = {}
    else:
        since = (now or datetime.now()).isoformat(timespec="seconds")
        override = load_override(config_path)
        for key, value in changes.items():
            override[key] = {"value": value, "since": since}
    _write_json(target, override)


def drop_override(keys, config_path=None):
    """Forget the remote's choice for these keys, so the config applies to them again."""
    override = load_override(config_path)
    if any(key in override for key in keys):
        _write_json(override_path(config_path), {k: v for k, v in override.items() if k not in keys})


def _write_json(target, data, **options):
    # Write to a temporary file first, so a reader never sees half a file
    temporary = f"{target}.tmp"
    with open(temporary, "w") as f:
        json.dump(data, f, **options)
    os.replace(temporary, target)


def save(config, config_path=None):
    """Write config.json. Raises ValueError with what is wrong if the config is not valid."""
    found = problems(config)
    if found:
        raise ValueError("; ".join(found))
    _write_json(config_path or path(), config, indent=2)


def problems(config):
    """What is wrong with a config, as a list of messages. Empty means it can be saved."""
    if not isinstance(config, dict):
        return ["the config must be an object"]
    modes = available_modes()

    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    def mode_names(value):
        return isinstance(value, list) and all(isinstance(name, str) for name in value)

    def mode(value):
        if value == "all":
            return True
        if isinstance(value, str):
            return value in modes
        return mode_names(value) and value and all(name in modes for name in value)

    checks = {
        "mode": (mode, 'a mode name, a list of mode names or "all"'),
        "skip_modes": (mode_names, "a list of mode names"),
        "brightness": (lambda value: number(value) and 0 <= value <= 1, "a number from 0 to 1"),
        "switch_every": (lambda value: isinstance(value, str) and re.fullmatch(r"[1-9]\d*[smh]", value),
                         'a value like "30s", "30m" or "2h"'),
        "shuffle": (lambda value: isinstance(value, bool), "true or false"),
    }
    found = []
    for key, (valid, expected) in checks.items():
        if key not in config:
            continue
        value = config[key]
        if isinstance(value, dict):
            if not value:
                found.append(f"{key} has no times")
            for time, timed in value.items():
                if _minutes(time) is None:
                    found.append(f"{key} has an invalid time {time!r} (use HH:MM)")
                elif not valid(timed):
                    found.append(f"{key} at {time} must be {expected}")
        elif not valid(value):
            found.append(f"{key} must be {expected}")

    display = config.get("display", {})
    if not isinstance(display, dict):
        found.append("display must be an object")
    else:
        if display.get("rotate", 0) not in (0, 90, 180, 270) or isinstance(display.get("rotate"), bool):
            found.append("display.rotate must be 0, 90, 180 or 270")
        for key in ("flip_x", "flip_y"):
            if not isinstance(display.get(key, False), bool):
                found.append(f"display.{key} must be true or false")

    settings = config.get("mode_settings", {})
    if not isinstance(settings, dict) or not all(isinstance(value, dict) for value in settings.values()):
        found.append("mode_settings must be an object with an object per mode")
    return found


def _last_change(times, now):
    """When {"HH:MM": value, ...} last moved on to one of its times. None without valid times."""
    minutes = [m for m in map(_minutes, times) if m is not None]
    if not minutes:
        return None
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    passed = [m for m in minutes if m <= now.hour * 60 + now.minute]
    if passed:
        return midnight + timedelta(minutes=max(passed))
    return midnight - timedelta(days=1) + timedelta(minutes=max(minutes))


def overridden(config, override, now=None):
    """
    The remote's choices that apply right now, as {key: value}.

    A choice lasts until the key's next set time in the config ({"07:00": ..., "23:00": ...}),
    so the matrix goes back to its schedule by itself. Without set times it lasts until cleared.
    """
    now = now or datetime.now()
    config = upgrade(config)
    values = {}
    for key in OVERRIDE_KEYS:
        entry = override.get(key)
        if not isinstance(entry, dict):
            continue
        value = entry.get("value")
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not (isinstance(value, str) if key == "mode" else number):
            continue
        try:
            since = datetime.fromisoformat(entry.get("since"))
        except (TypeError, ValueError):
            continue
        if isinstance(config.get(key), dict):
            changed = _last_change(config[key], now)
            if changed and changed > since:
                continue
        values[key] = value
    return values


def _minutes(time):
    try:
        hours, minutes = time.split(":")
        hours, minutes = int(hours), int(minutes)
    except ValueError:
        return None
    if not (0 <= hours < 24 and 0 <= minutes < 60):
        return None
    return hours * 60 + minutes


def _at_time(key, times, now):
    """
    The value for right now from {"HH:MM": value, ...}: the value of the latest time that
    has passed, wrapping around midnight. None if there are no valid times.
    """
    entries = []
    for time, value in times.items():
        minutes = _minutes(time)
        if minutes is None:
            warn_once(f'Ignoring invalid time {time!r} in {key} (use HH:MM, like "07:00")')
            continue
        entries.append((minutes, value))
    if not entries:
        return None
    current = now.hour * 60 + now.minute
    passed = [entry for entry in entries if entry[0] <= current]
    return max(passed or entries, key=lambda entry: entry[0])[1]


def active(config, now=None, override=None):
    """
    Return the config as it applies right now.

    The keys in TIMED_KEYS can be a value, or a value per time like {"07:00": 0.2, "23:00": 0}.
    A list in "mode" (or "all") switches between those modes and is resolved to the mode for
    the current time slot. The remote's choices in override go on top of the config.
    """
    now = now or datetime.now()
    active = upgrade(config)
    if override:
        active.update(overridden(active, override, now))

    for key in TIMED_KEYS:
        if isinstance(active.get(key), dict):
            value = _at_time(key, active[key], now)
            if value is None:
                del active[key]
            else:
                active[key] = value

    # Keys that must be objects; drop anything else so modes can rely on .get()
    for key in ("display", "mode_settings"):
        if key in active and not isinstance(active[key], dict):
            warn_once(f"Ignoring invalid {key} {active[key]!r} (use an object, like {{...}})")
            del active[key]
    if "mode_settings" in active:
        settings = {}
        for name, value in active["mode_settings"].items():
            if isinstance(value, dict):
                settings[name] = value
            else:
                warn_once(f"Ignoring invalid mode_settings for {name}: {value!r} (use an object, like {{...}})")
        active["mode_settings"] = settings

    mode = active.get("mode")
    if mode == "all":
        mode = _all_modes(active)
    if isinstance(mode, list):
        active["mode"] = _switched_mode(mode, active.get("switch_every"), active.get("shuffle"), now)
    elif mode is not None and not isinstance(mode, str):
        warn_once(f"Ignoring invalid mode {mode!r} (use a mode name, a list of mode names or times)")
        active["mode"] = None
    return active


def available_modes():
    """Names of all modes: directories in modes/ with a main.py. "all" is reserved."""
    if not os.path.isdir(MODES_DIR):
        return []
    return sorted(
        name for name in os.listdir(MODES_DIR)
        if name != "all" and os.path.exists(os.path.join(MODES_DIR, name, "main.py"))
    )


def missing_setting(name, active):
    """The setting a mode can't do without and that isn't in the config, or None."""
    required = REQUIRED_SETTINGS.get(name)
    if required and not active.get("mode_settings", {}).get(name, {}).get(required):
        return required
    return None


def _all_modes(active):
    """The modes "all" plays: every mode, minus skip_modes and modes missing a required setting."""
    skip = active.get("skip_modes", [])
    if not (isinstance(skip, list) and all(isinstance(name, str) for name in skip)):
        warn_once(f"Ignoring invalid skip_modes {skip!r} (use a list of mode names)")
        skip = []
    modes = []
    for name in available_modes():
        if name in skip:
            continue
        required = missing_setting(name, active)
        if required:
            warn_once(f'Skipping {name} in "all": it needs mode_settings.{name}.{required}')
            continue
        modes.append(name)
    return modes


def brightness(config):
    """The configured brightness as a number from 0 to 1."""
    value = config.get("brightness", DEFAULT_BRIGHTNESS)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        warn_once(f"Ignoring invalid brightness {value!r} (use a number from 0 to 1)")
        return DEFAULT_BRIGHTNESS
    return max(0.0, min(1.0, float(value)))


def _switch_seconds(every):
    """A switch_every interval like "30s", "30m" or "2h" in seconds."""
    if every is None:
        return DEFAULT_PLAYLIST_MINUTES * 60
    match = re.fullmatch(r"(\d+)([smh])", every) if isinstance(every, str) else None
    seconds = int(match[1]) * {"s": 1, "m": 60, "h": 3600}[match[2]] if match else 0
    if seconds <= 0:
        warn_once(f'Ignoring invalid switch_every {every!r} (use a value like "30s", "30m" or "2h"), '
                  f"using {DEFAULT_PLAYLIST_MINUTES} minutes")
        return DEFAULT_PLAYLIST_MINUTES * 60
    return seconds


def _switched_mode(modes, every, shuffle, now):
    """
    The mode from a list of modes that plays right now. Slots line up with the clock
    ("1h" switches on the hour), and the result only depends on the time, so a restart keeps
    playing the same mode.
    """
    if not (modes and all(isinstance(m, str) for m in modes)):
        warn_once(f"Ignoring invalid mode list {modes!r} (needs a list of mode names)")
        return None

    seconds = now.toordinal() * 86400 + now.hour * 3600 + now.minute * 60 + now.second
    slot = seconds // _switch_seconds(every)
    if not shuffle or len(modes) <= 2:  # shuffling two modes would only cause repeats
        return modes[slot % len(modes)]

    # Shuffle each round through the list with a fixed seed, so every mode plays once per round
    def round_order(number):
        order = list(modes)
        random.Random(number).shuffle(order)
        return order

    number, position = divmod(slot, len(modes))
    order = round_order(number)
    if order[0] == round_order(number - 1)[-1]:
        order[0], order[1] = order[1], order[0]  # don't play the same mode twice in a row
    return order[position]
