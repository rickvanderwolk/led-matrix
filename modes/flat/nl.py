"""
The Dutch calendar and sky for the building: public holidays, school holidays (region south),
the height of the sun and the weather of the day.

Nothing here touches the hardware, so report.py and the tests can use it too.
"""

import math
import random
from datetime import date, datetime, timedelta


def easter(year):
    """Easter Sunday (Gregorian computus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def kings_day(year):
    """King's Day (Queen's Day on April 30 before 2014); a Sunday moves it a day earlier."""
    day = date(year, 4, 27) if year >= 2014 else date(year, 4, 30)
    return day - timedelta(days=1) if day.weekday() == 6 else day


_holiday_cache = {}


def holidays(year):
    """Days off for most people: {date: name}."""
    if year not in _holiday_cache:
        e = easter(year)
        days = {
            date(year, 1, 1): "New Year's Day",
            e: "Easter",
            e + timedelta(days=1): "Easter Monday",
            kings_day(year): "King's Day",
            e + timedelta(days=39): "Ascension Day",
            e + timedelta(days=49): "Whitsun",
            e + timedelta(days=50): "Whit Monday",
            date(year, 12, 25): "Christmas",
            date(year, 12, 26): "Boxing Day",
        }
        if year % 5 == 0:
            days[date(year, 5, 5)] = "Liberation Day"
        _holiday_cache[year] = days
    return _holiday_cache[year]


def holiday(day):
    return holidays(day.year).get(day)


def _saturday_before(day):
    return day - timedelta(days=(day.weekday() - 5) % 7)


_school_cache = {}


def school_holidays(year):
    """
    School holidays for region south as (first day, last day, name). The real dates are set
    years ahead by the government; these follow the usual pattern closely enough.
    """
    if year not in _school_cache:
        e = easter(year)
        carnival = e - timedelta(days=49)  # Sunday of carnival: the south has its spring break then
        spring = _saturday_before(carnival - timedelta(days=1))
        may = _saturday_before(kings_day(year))
        # Summer: six weeks, the south's start moves around mid-July
        summer = _saturday_before(date(year, 7, 7) + timedelta(days=7 * (year % 3)))
        autumn = _saturday_before(date(year, 10, 19))
        christmas = _saturday_before(date(year, 12, 24))
        _school_cache[year] = [
            (date(year, 1, 1), date(year, 1, 1) + timedelta(days=(6 - date(year, 1, 1).weekday()) % 7), "Christmas holidays"),
            (spring, spring + timedelta(days=8), "spring break"),
            (may, may + timedelta(days=8), "May holidays"),
            (summer, summer + timedelta(days=43), "summer holidays"),
            (autumn, autumn + timedelta(days=8), "autumn break"),
            (christmas, date(year, 12, 31), "Christmas holidays"),
        ]
    return _school_cache[year]


def school_holiday(day):
    for first, last, name in school_holidays(day.year):
        if first <= day <= last:
            return name
    return None


def is_school_day(day):
    return day.weekday() < 5 and not holiday(day) and not school_holiday(day)


def christmas_season(day):
    """Christmas trees are up from mid-December (after Sinterklaas for most) until Epiphany."""
    return (day.month == 12 and day.day >= 6) or (day.month == 1 and day.day <= 6)


# The sky

def sun_position(moment, latitude, longitude):
    """Height and compass direction of the sun in degrees at a local (naive) moment."""
    offset = moment.astimezone().utcoffset().total_seconds() / 3600  # handles summer time
    day_of_year = moment.timetuple().tm_yday
    declination = math.radians(-23.44) * math.cos(2 * math.pi * (day_of_year + 10) / 365)
    solar_hours = moment.hour + moment.minute / 60 + moment.second / 3600 - offset + longitude / 15
    hour_angle = math.radians(15 * (solar_hours - 12))
    lat = math.radians(latitude)
    sin_height = math.sin(lat) * math.sin(declination) + math.cos(lat) * math.cos(declination) * math.cos(hour_angle)
    height = math.asin(max(-1.0, min(1.0, sin_height)))
    cos_azimuth = (math.sin(declination) - math.sin(height) * math.sin(lat)) / max(1e-6, math.cos(height) * math.cos(lat))
    azimuth = math.degrees(math.acos(max(-1.0, min(1.0, cos_azimuth))))
    if hour_angle > 0:
        azimuth = 360 - azimuth
    return math.degrees(height), azimuth


def cloudiness(seed, day):
    """
    How grey the day is, 0 (clear) to 1 (dark overcast). The same for the whole building and
    for every restart; weather comes in spells of a few days and is greyer in winter.
    """
    n = day.toordinal()

    def noise(k):
        return random.Random(f"{seed}-weather-{k}").random()

    # smooth noise over days: a mix of a slow and a faster wave
    slow = _smooth(noise, n / 5.0)
    fast = _smooth(lambda k: noise(k + 100000), n / 1.7)
    winter = 0.5 + 0.5 * math.cos(2 * math.pi * (day.timetuple().tm_yday - 15) / 365)
    value = 0.15 + 0.45 * slow + 0.25 * fast + 0.2 * winter - 0.1
    return max(0.0, min(1.0, value))


def _smooth(noise, x):
    k = math.floor(x)
    t = x - k
    t = t * t * (3 - 2 * t)
    return noise(k) * (1 - t) + noise(k + 1) * t


def outside_light(height, clouds):
    """Daylight outside, 0 (night) to 1 (a bright day), from the sun's height and the clouds."""
    light = max(0.0, min(1.0, (height + 6) / 18))  # dark below -6 degrees, full well above the horizon
    return light * (1 - 0.55 * clouds)
