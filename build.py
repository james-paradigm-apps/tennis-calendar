#!/usr/bin/env python3
"""Build tenniscalendar.live.

Reads data/tournaments.json and writes, into public/:
  - one .ics subscription feed per calendar
  - index.html (rendered from src/index.template.html)
  - styles.css and other static files copied from src/

Standard library only. Run:  python3 build.py
"""

from __future__ import annotations

import html
import json
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "tournaments.json"
SRC = ROOT / "src"
OUT = ROOT / "public"


# ---------------------------------------------------------------- ICS ----

def ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Fold a content line at 75 octets (RFC 5545 §3.1)."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, chunk, size = [], "", 0
    limit = 75
    for ch in line:
        b = len(ch.encode("utf-8"))
        if size + b > limit:
            parts.append(chunk)
            chunk, size, limit = "", 0, 74  # continuation lines start with a space
        chunk += ch
        size += b
    parts.append(chunk)
    return "\r\n ".join(parts)


def build_ics(cal: dict, site: dict, stamp: str) -> str:
    domain = site["domain"]
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{domain}//{cal['id']}//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ics_escape(cal['calname'])}",
        f"X-WR-CALDESC:{ics_escape(cal['description'])}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
        "X-PUBLISHED-TTL:PT12H",
    ]
    for ev in sorted(cal["events"], key=lambda e: e["start"]):
        start = date.fromisoformat(ev["start"])
        end_excl = date.fromisoformat(ev["end"]) + timedelta(days=1)  # DTEND is exclusive
        desc = [f"{cal['name']} · {ev['surface']} court · {ev['city']}"]
        if ev.get("status") != "confirmed":
            desc.append("Dates are provisional and may change.")
        if ev.get("url"):
            desc.append(ev["url"])
        desc.append(f"Calendar by {domain}")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{ev['id']}@{domain}",
            f"DTSTAMP:{stamp}",
            f"SEQUENCE:{ev.get('sequence', 0)}",
            f"SUMMARY:{ics_escape(ev['name'] + (' · ' + cal['label'] if cal.get('label') else ''))}",
            f"LOCATION:{ics_escape(ev['venue'])}",
            f"DESCRIPTION:{ics_escape(chr(10).join(desc))}",
            *( [f"URL:{ev['url']}"] if ev.get("url") else [] ),
            f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
            f"DTEND;VALUE=DATE:{end_excl:%Y%m%d}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


# --------------------------------------------------------------- HTML ----

def e(text) -> str:
    return html.escape(str(text), quote=True)


def fmt_range(start: str, end: str) -> str:
    s, t = date.fromisoformat(start), date.fromisoformat(end)
    if s.month == t.month:
        return f"{s.day}–{t.day} {t:%b}"
    return f"{s.day} {s:%b} – {t.day} {t:%b}"


def surface_key(surface: str) -> str:
    s = surface.lower()
    return "clay" if "clay" in s else "grass" if "grass" in s else "hard"


def subscribe_links(cal: dict, domain: str) -> dict:
    https = f"https://{domain}/{cal['id']}.ics"
    webcal = f"webcal://{domain}/{cal['id']}.ics"
    return {
        "https": https,
        "webcal": webcal,
        "google": "https://calendar.google.com/calendar/render?cid=" + quote(webcal, safe=""),
        "outlook": (
            "https://outlook.live.com/calendar/0/addfromweb?url="
            + quote(https, safe="")
            + "&name="
            + quote(cal["calname"], safe="")
        ),
    }


def render_card(cal: dict, domain: str) -> str:
    links = subscribe_links(cal, domain)
    years = sorted({ev["start"][:4] for ev in cal["events"]})
    n = max(sum(ev["start"][:4] == y for ev in cal["events"]) for y in years)
    span = years[0] if len(years) == 1 else f"{years[0]}–{years[-1]}"
    return f"""
      <article class="cal-card" data-accent="{e(cal['accent'])}" id="{e(cal['id'])}">
        <div class="cal-card__head">
          <p class="eyebrow">{e(cal['tagline'])}</p>
          <h3>{e(cal['name'])}</h3>
          <p class="cal-card__meta">{n} tournaments a season · {span}</p>
          <p class="cal-card__desc">{e(cal['description'])}</p>
        </div>
        <div class="cal-card__actions">
          <a class="btn btn--primary" href="{e(links['webcal'])}">Apple Calendar</a>
          <a class="btn" href="{e(links['google'])}" target="_blank" rel="noopener">Google Calendar</a>
          <a class="btn" href="{e(links['outlook'])}" target="_blank" rel="noopener">Outlook</a>
        </div>
        <div class="copy-row">
          <input class="copy-row__input" type="text" readonly value="{e(links['https'])}" aria-label="{e(cal['name'])} calendar URL">
          <button class="copy-row__btn" type="button" data-copy="{e(links['https'])}">Copy URL</button>
        </div>
      </article>"""


def in_year(cal: dict, year: int) -> list:
    return sorted((ev for ev in cal["events"] if ev["start"].startswith(str(year))), key=lambda x: x["start"])


def render_schedule(cal: dict, year: int) -> str:
    rows = []
    for ev in in_year(cal, year):
        # Slams are known by name; 1000-level events are better known by city.
        primary, secondary = (ev["city"], ev["name"]) if cal.get("label") else (ev["name"], ev["city"])
        prov = "" if ev.get("status") == "confirmed" else '<span class="tag tag--prov" title="Provisional dates">TBC</span>'
        rows.append(f"""
          <li class="event">
            <span class="event__badge">{e(ev['short'])}</span>
            <span class="event__body">
              <span class="event__name">{e(primary)}</span>
              <span class="event__where">{e(secondary)}</span>
            </span>
            <span class="event__right">
              <span class="event__date">{fmt_range(ev['start'], ev['end'])}</span>
              <span class="tags"><span class="tag tag--{surface_key(ev['surface'])}">{e(ev['surface'])}</span>{prov}</span>
            </span>
          </li>""")
    return f"""
      <section class="schedule" data-accent="{e(cal['accent'])}" aria-labelledby="sch-{e(cal['id'])}-{year}">
        <h3 id="sch-{e(cal['id'])}-{year}">{e(cal['name'])}</h3>
        <ol class="event-list">{''.join(rows)}
        </ol>
      </section>"""


def render_timeline(cals: list, year: int) -> str:
    """A Jan–Dec strip per calendar, with one bar per tournament."""
    y0 = date(year, 1, 1)
    days = (date(year + 1, 1, 1) - y0).days
    pct = lambda d: (d - y0).days / days * 100

    months = "".join(
        f'<span class="tl__month" style="left:{pct(date(year, m, 1)):.3f}%">{date(year, m, 1):%b}</span>'
        for m in range(1, 13)
    )
    rows = []
    for cal in cals:
        bars = []
        for i, ev in enumerate(in_year(cal, year)):
            s, t = date.fromisoformat(ev["start"]), date.fromisoformat(ev["end"])
            left, width = pct(s), max(pct(t + timedelta(days=1)) - pct(s), 0.6)
            label = f"{ev['city'] if cal.get('label') else ev['name']}, {fmt_range(ev['start'], ev['end'])}"
            bars.append(
                f'<span class="tl__bar tl__bar--{"up" if i % 2 == 0 else "down"}" '
                f'style="left:{left:.3f}%;width:{width:.3f}%" title="{e(label)}">'
                f'<span class="tl__code">{e(ev["short"])}</span></span>'
            )
        rows.append(
            f'<div class="tl__row" data-accent="{e(cal["accent"])}">'
            f'<span class="tl__label">{e(cal["name"])}</span>'
            f'<div class="tl__track">{"".join(bars)}</div></div>'
        )
    return f"""
      <div class="tl" role="img" aria-label="Timeline of the {year} season by calendar">
        <div class="tl__inner">
          <div class="tl__months">{months}</div>
          {''.join(rows)}
        </div>
      </div>"""


def render_seasons(cals: list, years: list, current: int) -> tuple[str, str]:
    tabs, panels = [], []
    for y in years:
        on = y == current
        tabs.append(
            f'<button type="button" class="season-tab" role="tab" id="tab-{y}" aria-controls="season-{y}" '
            f'aria-selected="{"true" if on else "false"}" data-year="{y}">{y}</button>'
        )
        provisional = any(ev.get("status") != "confirmed" for c in cals for ev in in_year(c, y))
        note = (
            '<p class="note"><span class="tag tag--prov">TBC</span> These dates come from the tours\' provisional '
            "schedules. If they change, subscribers get the update automatically.</p>"
            if provisional else ""
        )
        panels.append(
            f'<div class="season" role="tabpanel" id="season-{y}" aria-labelledby="tab-{y}"{"" if on else " hidden"}>'
            f'{render_timeline(cals, y)}<div class="schedules">{"".join(render_schedule(c, y) for c in cals)}</div>{note}</div>'
        )
    return "".join(tabs), "".join(panels)


def events_json(cals: list) -> str:
    items = [
        {
            "name": ev["name"] if not cal.get("label") else f"{ev['city']} {cal['label']}",
            "city": ev["city"],
            "start": ev["start"],
            "end": ev["end"],
            "accent": cal["accent"],
        }
        for cal in cals
        for ev in cal["events"]
    ]
    items.sort(key=lambda x: x["start"])
    return json.dumps(items, ensure_ascii=False).replace("</", "<\\/")


def main() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    site, cals = data["site"], data["calendars"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()

    # Static files from src/ (everything except the template)
    for p in SRC.iterdir():
        if p.name != "index.template.html":
            (shutil.copytree if p.is_dir() else shutil.copy2)(p, OUT / p.name)

    for cal in cals:
        (OUT / f"{cal['id']}.ics").write_bytes(build_ics(cal, site, stamp).encode("utf-8"))

    total = sum(len(c["events"]) for c in cals)
    years = sorted({int(ev["start"][:4]) for c in cals for ev in c["events"]})
    today = date.today().isoformat()
    upcoming = [ev["start"] for c in cals for ev in c["events"] if ev["end"] >= today]
    current = int(min(upcoming)[:4]) if upcoming else years[-1]  # season shown first
    tabs, seasons = render_seasons(cals, years, current)
    page = (SRC / "index.template.html").read_text(encoding="utf-8")
    page = (
        page.replace("{{CARDS}}", "".join(render_card(c, site["domain"]) for c in cals))
        .replace("{{SEASON_TABS}}", tabs)
        .replace("{{SEASONS}}", seasons)
        .replace("{{YEARS}}", f"{years[0]} and {years[-1]}" if len(years) > 1 else str(years[0]))
        .replace("{{EVENTS_JSON}}", events_json(cals))
        .replace("{{TOTAL}}", str(total))
        .replace("{{BMC_URL}}", e(site["buy_me_a_coffee_url"]))
        .replace("{{DOMAIN}}", e(site["domain"]))
        .replace("{{UPDATED}}", datetime.now(timezone.utc).strftime("%-d %b %Y"))
    )
    (OUT / "index.html").write_text(page, encoding="utf-8")

    print(f"Built {len(cals)} calendars, {total} events → {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
