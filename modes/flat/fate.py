"""
Fate: what has not happened yet is not decided yet.

Until the building is first switched on, its history follows from the seed alone (the same for
everyone). From then on, every day gets a fresh random number the first time it's needed,
and that number is written down. Days already lived replay the same way after a restart or
when the mode comes back in a playlist; days still to come are open. Every building goes its
own way from the day it was installed.

The file has one line per day; losing it only changes the days that weren't lived yet.
"""

import os
import random
from datetime import date

_current = None


def salt(day):
    """The random number of a day, as text to mix into a seed. Empty before the building's first day."""
    return _current.salt(day) if _current else ""


def use(fate):
    global _current
    _current = fate


class Fate:
    def __init__(self, path=None, first_day=None, write=True):
        self.path = path
        self.write = write and path is not None
        self.first = first_day
        self.days = {}
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    for line in f:
                        parts = line.split()
                        if len(parts) == 2 and parts[0] == "first":
                            self.first = date.fromisoformat(parts[1])
                        elif len(parts) == 2:
                            self.days[date.fromisoformat(parts[0])] = parts[1]
            except (OSError, ValueError) as e:
                print(f"Could not read {path}: {e}; starting a new fate")
                self.days = {}
        if self.first is None:
            self.first = date.today()
        if self.write and not os.path.exists(path):
            self._append(f"first {self.first.isoformat()}")

    def salt(self, day):
        if day < self.first:
            return ""
        value = self.days.get(day)
        if value is None:
            value = f"{random.SystemRandom().getrandbits(48):x}"
            self.days[day] = value
            if self.write:
                self._append(f"{day.isoformat()} {value}")
        return value

    def _append(self, line):
        try:
            with open(self.path, "a") as f:
                f.write(line + "\n")
        except OSError as e:
            print(f"Could not write {self.path}: {e}")
            self.write = False
