"""Step 3: Remember which events we've already reported, so each run only shows new ones.

The "memory" is a small JSON file next to this script, keyed by "<calendar>:<eventId>":
    { "som:2260682": {"title": "...", "first_seen": "2026-10-11", "score": 9}, ... }
("score" is only stored for events that were shown in a digest.)
"""

import json
import os
from datetime import date, timedelta
from pathlib import Path

SEEN_FILE = Path(__file__).parent / "seen_events.json"

# Forget IDs after this many days so the file doesn't grow forever.
# (Long enough that an event won't be forgotten and re-reported while it's still upcoming.)
KEEP_DAYS = 365


def load_seen(path=SEEN_FILE):
    """Return the dict of already-seen events, or {} on the very first run
    (in which case every event is treated as new)."""
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        seen = json.load(f)
    # Older versions stored bare SOM IDs ("2260682"); give them the "som:" prefix
    return {(f"som:{k}" if k.isdigit() else k): v for k, v in seen.items()}


def has_source(seen, source_key):
    """True if we've recorded any events from this calendar before."""
    prefix = f"{source_key}:"
    return any(k.startswith(prefix) for k in seen)


def save_seen(seen, path=SEEN_FILE):
    """Write the seen dict back to disk.

    Writes to a temporary file first, then swaps it in. If the script crashes
    mid-write (or OneDrive grabs the file), the old copy stays intact.
    """
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(seen, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def find_new(events, seen):
    """Return only the events whose ID isn't in `seen`."""
    return [e for e in events if e["id"] not in seen]


def mark_seen(events, seen):
    """Add events to `seen`, and drop entries older than KEEP_DAYS."""
    today = date.today().isoformat()
    for e in events:
        entry = seen.setdefault(e["id"], {"title": e["title"], "first_seen": today})
        entry.setdefault("series", e["series"])

    cutoff = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    return {k: v for k, v in seen.items() if v["first_seen"] >= cutoff}


def known_series(seen, events):
    """Series we've already reported: from the memory file, plus any series with
    an already-seen event still on the calendar (covers entries saved before
    series were recorded)."""
    known = {v["series"] for v in seen.values() if "series" in v}
    return known | {e["series"] for e in events if e["id"] in seen}


def remember_scores(events, seen):
    """Store each shown event's score, so top picks can get a reminder when they're coming up."""
    for e in events:
        if e["id"] in seen:
            seen[e["id"]]["score"] = e["score"]
    return seen
