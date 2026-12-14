"""Steps 1-2: Fetch events from each calendar's RSS feed and turn them into dicts.

Calendars are listed in config.toml. Uses only the Python standard library.
Run with:  python fetch_events.py   (prints a sample from each calendar)
"""

import html
import re
import tomllib
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "config.toml"
SHORT_DESC_CHARS = 200


def load_sources(path=CONFIG_FILE):
    """Return the enabled calendars from config.toml."""
    with open(path, "rb") as f:
        sources = tomllib.load(f)["sources"]
    return [s for s in sources if s.get("enabled", True)]


def short_description(text, limit=SHORT_DESC_CHARS):
    """Collapse whitespace and cut to `limit` characters at a word boundary."""
    text = re.sub(r"\s+", " ", html.unescape(text)).strip().rstrip(".")
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "..."


def parse_start(date_str, time_str):
    """Turn '10/11/2026' + '12:00pm' into a datetime, for sorting."""
    try:
        return datetime.strptime(f"{date_str} {time_str}", "%m/%d/%Y %I:%M%p")
    except ValueError:
        return datetime.max  # unparseable dates sort last


def fetch_feed(url):
    """Download the raw XML text of the feed."""
    req = urllib.request.Request(url, headers={"User-Agent": "personal-event-digest/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def series_key(source_key, group, title):
    """Events with the same calendar, host and title are one recurring series
    (e.g. a club's weekly meeting posted for the whole semester)."""
    norm = lambda s: " ".join(s.lower().split())
    return f"{source_key}|{norm(group)}|{norm(title)}"


def parse_events(xml_bytes, source):
    """Turn the XML into a list of plain dicts, one per event.

    IDs are prefixed with the calendar's key (e.g. "yc:1234567") because two
    calendars can use the same number for different events.
    """
    root = ET.fromstring(xml_bytes)
    events = []
    for item in root.iter("item"):
        # Helper: get a child tag's text, or "" if it's missing
        def get(tag):
            return (item.findtext(tag) or "").strip()

        events.append({
            "id": f"{source['key']}:{get('eventId')}",
            "source": source["name"],
            "source_key": source["key"],
            "title": get("title"),
            "group": get("group"),
            "date": get("eventDate"),
            "time": get("eventTime"),
            "location": get("eventLocation"),
            "type": get("eventType"),
            "link": get("link"),
            "description": short_description(get("description")),
            "description_full": short_description(get("description"), limit=1000),
            "food": get("foodProvided") == "1",
            "start": parse_start(get("eventDate"), get("eventTime")),
            "series": series_key(source["key"], get("group"), get("title")),
        })
    return events


if __name__ == "__main__":
    for source in load_sources():
        events = parse_events(fetch_feed(source["url"]), source)
        print(f"== {source['name']}: {len(events)} events ==\n")
        for e in events[:5]:
            print(f"- {e['date']} {e['time']} | {e['title']}")
            print(f"    {e['group']} @ {e['location'] or 'TBD'}")
            print(f"    {e['link']}\n")
