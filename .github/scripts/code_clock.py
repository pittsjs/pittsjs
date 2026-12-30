"""Check the summary Code Clock sent and draw it as an SVG.

Usage: code_clock.py EVENT_JSON [ASSETS_FOLDER]

Only the numbers and dates allowed by clean() are ever written to the repo.
"""
import json
import math
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

THEMES = {
    "dark": {"bg": "#0d1117", "border": "#30363d", "text": "#f0f6fc",
             "muted": "#8b949e", "grid": "#21262d", "bar": "#58a6ff"},
    "light": {"bg": "#ffffff", "border": "#d0d7de", "text": "#1f2328",
              "muted": "#656d76", "grid": "#d8dee4", "bar": "#0969da"},
}
# Named colors, as (dark, light). A code like #ff5733 is used for both.
COLORS = {
    "blue": ("#58a6ff", "#0969da"),
    "green": ("#3fb950", "#1a7f37"),
    "purple": ("#a371f7", "#8250df"),
    "orange": ("#f0883e", "#bc4c00"),
    "pink": ("#f778ba", "#bf3989"),
}
# How many days each layout shows.
LAYOUTS = {"week": 7, "compact": 7, "month": 30, "calendar": 30, "3months": 92}
SPANS = ("30days", "month")
# The calendar's shades: (up to this many hours, how strong, what the key says).
SHADES = ((1, 0.3, "under 1h"), (2, 0.5, "1 to 2h"), (4, 0.75, "2 to 4h"), (24, 1, "4h or more"))
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"


def number(value, most, whole=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("expected a number")
    if not math.isfinite(value) or not 0 <= value <= most:
        raise ValueError("number out of range")
    if whole and int(value) != value:
        raise ValueError("expected a whole number")
    return int(value) if whole else value


def clean_style(style):
    """Summaries from older versions of Code Clock have no style."""
    style = style if isinstance(style, dict) else {}
    layout, color = style.get("layout", "week"), style.get("color", "blue")
    span = style.get("span", "30days")
    if not isinstance(span, str) or span not in SPANS:
        raise ValueError("unknown span")
    if not isinstance(layout, str) or layout not in LAYOUTS:
        raise ValueError("unknown layout")
    if not isinstance(color, str) or not (
        color in COLORS or re.fullmatch(r"#[0-9a-f]{6}", color)
    ):
        raise ValueError("color must be a known name or a code like #ff5733")
    return {"layout": layout, "color": color, "span": span}


def clean(data):
    """Copy only the expected fields, and refuse anything that looks wrong."""
    style = clean_style(data.get("style"))
    end = date.fromisoformat(data["generated_at"])
    if style["layout"] == "3months":  # from the 1st, two months back
        first = date(end.year - (end.month < 3), (end.month - 3) % 12 + 1, 1)
        period = (end - first).days + 1
    elif style["layout"] == "calendar" and style["span"] == "month":
        period = end.day
    else:
        period = LAYOUTS[style["layout"]]
    exported = datetime.fromisoformat(data["exported_at"])
    if exported.tzinfo is None:
        raise ValueError("exported_at needs a timezone")
    daily = {}
    for row in data["daily"]:
        day = date.fromisoformat(row["date"])
        if day in daily or not end - timedelta(days=period - 1) <= day <= end:
            raise ValueError("days must be unique and within the period")
        daily[day] = number(row["hours"], 24)
    summary = data["summary"]
    return {
        "generated_at": end.isoformat(),
        "exported_at": exported.isoformat(),
        "period_days": period,
        "style": style,
        "summary": {
            "total_hours": number(summary["total_hours"], 24 * period),
            "days_active": number(summary["days_active"], period, whole=True),
            "streak_days": number(summary["streak_days"], 100000, whole=True),
        },
        "daily": [{"date": d.isoformat(), "hours": daily[d]} for d in sorted(daily)],
    }


def duration(hours):
    minutes = round(hours * 60)
    if not minutes:
        return "—"
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"


def colors(stats, theme):
    c = dict(THEMES[theme])
    color = stats["style"]["color"]
    c["bar"] = COLORS[color][theme == "light"] if color in COLORS else color
    return c


def facts(stats):
    """The numbers every layout shows: (total, active, streak text, days, hours by day)."""
    streak = stats["summary"]["streak_days"]
    end = date.fromisoformat(stats["generated_at"])
    days = [end - timedelta(days=n) for n in range(stats["period_days"] - 1, -1, -1)]
    hours = {row["date"]: row["hours"] for row in stats["daily"]}
    return (stats["summary"]["total_hours"], stats["summary"]["days_active"],
            f"{streak} day" if streak == 1 else f"{streak} days",
            days, [hours.get(day.isoformat(), 0) for day in days])


def described(stats):
    total, active, streak_text, days, _ = facts(stats)
    return (f"{total:g} hours coded in the last {len(days)} days, {active} active "
            f"{'day' if active == 1 else 'days'}, current streak {streak_text}.")


def open_svg(height, title, desc, c):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" '
        f'viewBox="0 0 1200 {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{title}</title>',
        f'<desc id="desc">{desc}</desc>',
        f'<rect width="1200" height="{height}" fill="{c["bg"]}"/>',
        f'<g font-family="{FONT}" fill="{c["text"]}">',
    ]


def draw_compact(stats, theme):
    c = colors(stats, theme)
    total, active, streak_text, days, spent = facts(stats)
    most = max(spent) or 1
    out = open_svg(132, "This week in code", described(stats), c)
    out.append(f'<path d="M262 36V100M572 36V100" stroke="{c["border"]}"/>')
    for x, size, value, label in (
        (48, 34, f"{total:g}h", "coded this week"),
        (294, 26, f"{active}/7", "active days"),
        (424, 26, streak_text, "current streak"),
    ):
        out.append(f'<text x="{x}" y="62" font-size="{size}" font-weight="700">{value}</text>')
        out.append(f'<text x="{x}" y="92" font-size="15" fill="{c["muted"]}">{label}</text>')
    for i, (day, hours) in enumerate(zip(days, spent)):
        height = max(3, hours / most * 56)
        x = 612 + i * 78
        out.append(f'<rect x="{x}" y="{92 - height:.1f}" width="50" height="{height:.1f}" '
                   f'rx="3" fill="{c["bar"] if hours else c["border"]}"/>')
        out.append(f'<text x="{x + 25}" y="112" text-anchor="middle" font-size="12" '
                   f'fill="{c["muted"]}">{day:%a}</text>')
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def draw_month(stats, theme):
    c = colors(stats, theme)
    total, active, streak_text, days, spent = facts(stats)
    most = max(spent) or 1
    out = open_svg(360, "Last 30 days in code", described(stats), c)
    out.append('<text x="48" y="54" font-size="26" font-weight="700">Last 30 days in code</text>')
    out.append(f'<text x="1152" y="54" text-anchor="end" font-size="22" font-weight="700">'
               f'{total:g}h<tspan font-size="14" font-weight="400" fill="{c["muted"]}">'
               f'  ·  {active}/30 days  ·  current streak {streak_text}</tspan></text>')
    out.append(f'<path d="M48 78H1152M48 310H1152" stroke="{c["border"]}"/>')
    for i, (day, hours) in enumerate(zip(days, spent)):
        height = max(3, hours / most * 200)
        x = 52 + i * 36.8
        out.append(f'<rect x="{x:.1f}" y="{306 - height:.1f}" width="26" height="{height:.1f}" '
                   f'rx="3" fill="{c["bar"] if hours else c["border"]}"/>')
        if i % 7 == 1:
            out.append(f'<text x="{x + 13:.1f}" y="334" text-anchor="middle" font-size="12" '
                       f'fill="{c["muted"]}">{day:%b} {day.day}</text>')
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def strength(hours):
    return next(s for limit, s, _ in SHADES if hours < limit or limit == 24) if hours else 0


def blend(top, under, amount):
    """The color you see when `top` is laid over `under` at this strength."""
    mix = [round(int(under[i:i + 2], 16) * (1 - amount) + int(top[i:i + 2], 16) * amount)
           for i in (1, 3, 5)]
    return "#" + "".join(f"{v:02x}" for v in mix)


def readable_on(color):
    """Black or white, whichever is easier to read on this color."""
    red, green, blue = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#0d1117" if red * 0.299 + green * 0.587 + blue * 0.114 > 140 else "#ffffff"


def draw_calendar(stats, theme):
    c = colors(stats, theme)
    total, active, streak_text, days, spent = facts(stats)
    end, hours = days[-1], dict(zip(days, spent))
    this_month = stats["style"]["span"] == "month"
    title = f"{end:%B} in code" if this_month else "Last 30 days in code"
    first = days[0] - timedelta(days=days[0].weekday())  # the Monday on or before
    until = (end.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1) \
        if this_month else end
    rows = (until - first).days // 7 + 1
    out = open_svg(184 + rows * 62, title, described(stats), c)
    out.append(f'<text x="48" y="54" font-size="26" font-weight="700">{title}</text>')
    out.append(f'<text x="1152" y="54" text-anchor="end" font-size="14" fill="{c["muted"]}">'
               f'{days[0]:%b} {days[0].day} to {end:%b} {end.day}</text>')
    out.append(f'<path d="M48 78H1152" stroke="{c["border"]}"/>')
    for i, name in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
        out.append(f'<text x="{97 + i * 108}" y="110" text-anchor="middle" font-size="13" '
                   f'font-weight="600" fill="{c["muted"]}">{name}</text>')
    for n in range(rows * 7):
        day = first + timedelta(days=n)
        x, y = 48 + n % 7 * 108, 124 + n // 7 * 62
        if day not in hours:
            out.append(f'<rect x="{x}" y="{y}" width="98" height="52" rx="6" fill="none" '
                       f'stroke="{c["grid"]}"/>')
            if this_month and day.month == end.month:  # a day still to come
                out.append(f'<text x="{x + 10}" y="{y + 20}" font-size="13" '
                           f'fill="{c["muted"]}">{day.day}</text>')
            continue
        fill = blend(c["bar"], c["grid"], strength(hours[day]))
        ink = readable_on(fill) if hours[day] else c["muted"]
        label = f"{day:%b} {day.day}" if day.day == 1 or day == days[0] else day.day
        out.append(f'<rect x="{x}" y="{y}" width="98" height="52" rx="6" fill="{fill}"/>')
        out.append(f'<text x="{x + 10}" y="{y + 20}" font-size="13" fill="{ink}">{label}</text>')
        if hours[day]:
            out.append(f'<text x="{x + 88}" y="{y + 41}" text-anchor="end" font-size="15" '
                       f'font-weight="700" fill="{ink}">{duration(hours[day])}</text>')
    for i, (label, value) in enumerate((
        ("HOURS", f"{total:g}h"), ("ACTIVE DAYS", f"{active}/{len(days)}"),
        ("BEST DAY", duration(max(spent))), ("CURRENT STREAK", streak_text),
    )):
        y = 128 + i * 62
        out.append(f'<text x="850" y="{y}" font-size="12" font-weight="600" letter-spacing="1" '
                   f'fill="{c["muted"]}">{label}</text>')
        out.append(f'<text x="850" y="{y + 30}" font-size="26" font-weight="700">{value}</text>')
    out += key(c, 48, 138 + rows * 62)
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def short(hours):
    """A time that fits a small box: 2:42 is two hours and 42 minutes."""
    minutes = round(hours * 60)
    return f"{minutes // 60}:{minutes % 60:02d}" if minutes >= 60 else f"{minutes}m"


def key(c, x, y):
    out = []
    for i, (shade, label) in enumerate(((0, "none"), *((s, text) for _, s, text in SHADES))):
        out.append(f'<rect x="{x + i * 124}" y="{y}" width="18" height="18" rx="4" '
                   f'fill="{blend(c["bar"], c["grid"], shade)}"/>')
        out.append(f'<text x="{x + i * 124 + 26}" y="{y + 14}" font-size="13" '
                   f'fill="{c["muted"]}">{label}</text>')
    return out


def draw_3months(stats, theme):
    c = colors(stats, theme)
    total, active, streak_text, days, spent = facts(stats)
    hours = dict(zip(days, spent))
    out = open_svg(470, "Last 3 months in code", described(stats), c)
    out.append('<text x="48" y="54" font-size="26" font-weight="700">Last 3 months in code</text>')
    out.append(f'<text x="1152" y="54" text-anchor="end" font-size="14" fill="{c["muted"]}">'
               f'{total:g}h  ·  {active}/{len(days)} days  ·  best {short(max(spent))}  ·  '
               f'current streak {streak_text}</text>')
    out.append(f'<path d="M48 78H1152" stroke="{c["border"]}"/>')
    first = days[0]
    for column in range(3):
        left = 48 + column * 372
        out.append(f'<text x="{left}" y="108" font-size="15" font-weight="700">'
                   f'{first:%B}</text>')
        for i, letter in enumerate("MTWTFSS"):
            out.append(f'<text x="{left + i * 50 + 23}" y="130" text-anchor="middle" '
                       f'font-size="11" font-weight="600" fill="{c["muted"]}">{letter}</text>')
        following = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
        day = first
        while day < following:
            slot = first.weekday() + day.day - 1
            x, y = left + slot % 7 * 50, 138 + slot // 7 * 44
            spent_today = hours.get(day)
            if spent_today is None:  # a day still to come
                out.append(f'<rect x="{x}" y="{y}" width="46" height="40" rx="5" fill="none" '
                           f'stroke="{c["grid"]}"/>')
                ink = c["muted"]
            else:
                fill = blend(c["bar"], c["grid"], strength(spent_today))
                ink = readable_on(fill) if spent_today else c["muted"]
                out.append(f'<rect x="{x}" y="{y}" width="46" height="40" rx="5" '
                           f'fill="{fill}"/>')
            out.append(f'<text x="{x + 6}" y="{y + 14}" font-size="10" fill="{ink}">'
                       f'{day.day}</text>')
            if spent_today:
                out.append(f'<text x="{x + 40}" y="{y + 33}" text-anchor="end" font-size="11" '
                           f'font-weight="700" fill="{ink}">{short(spent_today)}</text>')
            day += timedelta(days=1)
        first = following
    out += key(c, 48, 420)
    out.append(f'<text x="1152" y="434" text-anchor="end" font-size="13" fill="{c["muted"]}">'
               '2:42 means 2 hours 42 minutes</text>')
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def draw(stats, theme):
    layout = stats["style"]["layout"]
    if layout == "3months":
        return draw_3months(stats, theme)
    if layout == "calendar":
        return draw_calendar(stats, theme)
    if layout == "compact":
        return draw_compact(stats, theme)
    if layout == "month":
        return draw_month(stats, theme)
    return draw_week(stats, theme)


def draw_week(stats, theme):
    c = colors(stats, theme)
    total = stats["summary"]["total_hours"]
    active = stats["summary"]["days_active"]
    streak = stats["summary"]["streak_days"]
    streak_text = f"{streak} day" if streak == 1 else f"{streak} days"
    at = datetime.fromisoformat(stats["exported_at"])
    updated = f"{at:%b} {at.day}, {at.year} at {at.hour % 12 or 12}:{at:%M %p}"
    end = date.fromisoformat(stats["generated_at"])
    hours = {row["date"]: row["hours"] for row in stats["daily"]}
    days = [end - timedelta(days=n) for n in range(6, -1, -1)]
    most = max(hours.values(), default=0) or 1

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="500" '
        'viewBox="0 0 1200 500" role="img" aria-labelledby="title desc">',
        '<title id="title">This week in code</title>',
        f'<desc id="desc">{described(stats)}</desc>',
        f'<rect width="1200" height="500" fill="{c["bg"]}"/>',
        '<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" '
        f'fill="{c["text"]}">',
        '<text x="48" y="54" font-size="26" font-weight="700">This week in code</text>',
        f'<text x="1152" y="54" text-anchor="end" font-size="14" fill="{c["muted"]}">'
        f'Updated {updated}</text>',
        f'<path d="M48 78H1152M392 99V154M760 99V154M48 458H1152" stroke="{c["border"]}"/>',
        f'<path d="M48 230H1152M48 302H1152M48 374H1152" stroke="{c["grid"]}"/>',
        f'<text x="48" y="202" font-size="15" font-weight="600" fill="{c["muted"]}">'
        'DAILY ACTIVITY</text>',
    ]
    for x, label, value in (
        (48, "HOURS", f"{total:g}h"),
        (416, "ACTIVE DAYS", f"{active}/7"),
        (784, "CURRENT STREAK", streak_text),
    ):
        out.append(f'<text x="{x}" y="113" font-size="12" font-weight="600" '
                   f'fill="{c["muted"]}" letter-spacing="1">{label}</text>')
        out.append(f'<text x="{x}" y="151" font-size="29" font-weight="700">{value}</text>')
    for i, day in enumerate(days):
        spent = hours.get(day.isoformat(), 0)
        height = max(3, spent / most * 154)
        x, top = 112 + i * 148, 404 - height
        fill = c["bar"] if spent else c["border"]
        out.append(f'<rect x="{x}" y="{top:.1f}" width="88" height="{height:.1f}" rx="4" '
                   f'fill="{fill}"/>')
        out.append(f'<text x="{x + 44}" y="{top - 9:.1f}" text-anchor="middle" font-size="13" '
                   f'font-weight="600">{duration(spent)}</text>')
        out.append(f'<text x="{x + 44}" y="429" text-anchor="middle" font-size="13" '
                   f'fill="{c["muted"]}">{day:%a}</text>')
    out.append(f'<text x="1152" y="486" text-anchor="end" font-size="13" fill="{c["muted"]}">'
               'Powered by Code Clock</text></g></svg>')
    return "\n".join(out) + "\n"


def main(event_path, assets="assets"):
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    stats = clean(event["client_payload"]["stats"])
    folder = Path(assets)
    folder.mkdir(exist_ok=True)
    saved = folder / "code-clock.json"
    if saved.exists():
        previous = datetime.fromisoformat(json.loads(saved.read_text())["exported_at"])
        if previous > datetime.fromisoformat(stats["exported_at"]):
            print("Skipped: newer data is already here")
            return
    saved.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    for theme in THEMES:
        (folder / f"code-clock-{theme}.svg").write_text(draw(stats, theme), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
