"""Main script: ties the pipeline steps together.

    Fetch -> Extract -> Deduplicate -> Rank -> Email

Calendars are listed in config.toml; interests are in profile.md.

Run with:
    python digest.py            normal run: print, email, and remember what was sent
    python digest.py --preview  write digest_preview.html instead of emailing;
                                doesn't mark anything as seen
    python digest.py --test     email a [TEST] digest of each calendar's next few events;
                                doesn't mark anything as seen
    python digest.py --force    normal run even if one already ran today
"""

import os
import sys
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from emailer import format_html, format_text, send_email, subject_line
from fetch_events import fetch_feed, load_sources, parse_events
from rank import rank_events
from seen_store import (find_new, has_source, known_series, load_seen, mark_seen,
                        remember_scores, save_seen)

PREVIEW_FILE = Path(__file__).parent / "digest_preview.html"
LAST_RUN_FILE = Path(__file__).parent / "last_run.txt"
TEST_SAMPLE = 8         # upcoming events per calendar in a --test email
EASTERN = ZoneInfo("America/New_York")
SEND_HOURS = (6, 13)    # GitHub's scheduled runs only send between 6am and 1pm Eastern
COMING_UP_SCORE = 8     # past top picks get a reminder...
COMING_UP_DAYS = 3      # ...when they're today, tomorrow or the day after


# ---------- once a day, at a sensible hour ----------

def now_eastern():
    """Current New Haven time, without a time zone attached (event times don't have one)."""
    return datetime.now(EASTERN).replace(tzinfo=None)


def already_ran_today():
    today = now_eastern().date().isoformat()
    return LAST_RUN_FILE.exists() and LAST_RUN_FILE.read_text().strip() == today


def record_run():
    LAST_RUN_FILE.write_text(now_eastern().date().isoformat() + "\n")


def late_scheduled_run():
    """GitHub sometimes starts scheduled runs many hours late. Don't email at 1am.
    Runs started by cron-job.org or by hand always go ahead."""
    if os.environ.get("GITHUB_EVENT_NAME") != "schedule":
        return False
    return not (SEND_HOURS[0] <= now_eastern().hour < SEND_HOURS[1])


# ---------- coming-up reminders ----------

def happening_soon(e, now):
    """True if the event hasn't started yet and is within the next COMING_UP_DAYS days.
    All-day events (listed at midnight) count for their whole day."""
    last_day = now.date() + timedelta(days=COMING_UP_DAYS - 1)
    all_day = e["start"].hour == 0 and e["start"].minute == 0
    return (now.date() <= e["start"].date() <= last_day) and (all_day or e["start"] >= now)


def coming_up(all_events, seen, exclude_ids):
    """Top picks from earlier digests that are happening soon. Details come from
    today's calendar, so time changes show up and cancelled events drop out."""
    now = now_eastern()
    soon = []
    for e in all_events:
        score = seen.get(e["id"], {}).get("score", 0)
        if score >= COMING_UP_SCORE and e["id"] not in exclude_ids and happening_soon(e, now):
            soon.append({**e, "score": score})
    return sorted(soon, key=lambda e: e["start"])


# ---------- recurring series ----------

def collapse_series(events):
    """One entry per series: its soonest date, with every date in e["repeats"]."""
    by_series = {}
    for e in sorted(events, key=lambda e: e["start"]):
        by_series.setdefault(e["series"], []).append(e)
    collapsed = []
    for dates in by_series.values():
        first = dates[0]
        first["repeats"] = [d["start"] for d in dates]
        collapsed.append(first)
    return collapsed


def more_dates_note(extra):
    """'More dates for series you've already seen: Garage Hours (+3), ...'"""
    counts = {}
    for e in extra:
        counts.setdefault(e["series"], [e["title"], 0])[1] += 1
    items = sorted(counts.values(), key=lambda x: -x[1])
    shown = ", ".join(f"{t} (+{n})" for t, n in items[:8])
    more = f", and {len(items) - 8} more" if len(items) > 8 else ""
    return f"Left out {len(extra)} new date(s) for series you've already seen: {shown}{more}."


# ---------- main ----------

def main():
    preview = "--preview" in sys.argv
    test = "--test" in sys.argv
    normal = not (preview or test)
    if normal and already_ran_today() and "--force" not in sys.argv:
        print("Already ran today. Nothing to do (use --force to run anyway).")
        return
    if normal and late_scheduled_run():
        print(f"Scheduled run started at {now_eastern():%H:%M} Eastern, outside "
              f"{SEND_HOURS[0]}am-{SEND_HOURS[1] - 12}pm. Skipping; the next run will catch up.")
        return

    sources = {s["key"]: s for s in load_sources()}
    seen = load_seen()

    # Steps 1-3: fetch, extract and deduplicate each calendar
    all_events, new_events, notes = [], [], []
    for source in sources.values():
        try:
            events = parse_events(fetch_feed(source["url"]), source)
        except Exception as err:
            # One calendar being down shouldn't stop the others
            print(f"(Couldn't read {source['name']}: {err})")
            notes.append(f"{source['name']} couldn't be checked today.")
            continue
        all_events.extend(events)

        if test:
            # Sample: this calendar's next few upcoming events
            upcoming = sorted((e for e in events if e["start"] >= now_eastern()), key=lambda e: e["start"])
            new_events.extend(upcoming[:TEST_SAMPLE])
        elif not has_source(seen, source["key"]) and source.get("first_run") == "silent":
            # First time seeing this calendar: record what's there without emailing it
            print(f"First run for {source['name']}: recorded {len(events)} existing events silently.")
        else:
            new_events.extend(find_new(events, seen))

    def finish():
        """Remember what was seen (and the scores of what was shown) for next time."""
        if normal:
            save_seen(remember_scores(new_events if ranked else [], mark_seen(all_events, seen)))
            record_run()

    # Recurring series: new dates for a series you've already been shown are left out;
    # a brand-new series is shown once, on its next date, with its other dates listed.
    if not test:
        known = known_series(seen, all_events)
        extra = [e for e in new_events if e["series"] in known]
        if extra:
            notes.append(more_dates_note(extra))
            new_events = [e for e in new_events if e["series"] not in known]
    new_events = collapse_series(new_events)

    # Step 4: rank by interest. Highest score first, soonest first among ties.
    # If ranking fails, fall back to date order.
    ranked, skipped = False, []
    if new_events:
        try:
            rank_events(new_events)
            ranked = True
        except Exception as err:
            print(f"(Ranking unavailable: {err}. Showing events by date instead.)\n")

    if ranked:
        # Leave out events meant for other audiences, on calendars that allow it.
        # They're still listed (titles only) at the bottom of the email.
        skipped = [e for e in new_events
                   if e["off_audience"] and sources[e["source_key"]].get("skip_off_audience")]
        new_events = [e for e in new_events if e not in skipped]
        new_events.sort(key=lambda e: (-e["score"], e["start"]))
        skipped.sort(key=lambda e: e["start"])
    else:
        new_events.sort(key=lambda e: e["start"])

    if test:
        # Nothing has been remembered in a test, so preview reminders using today's sample
        now = now_eastern()
        soon = sorted((e for e in new_events if ranked and e["score"] >= COMING_UP_SCORE
                       and happening_soon(e, now)), key=lambda e: e["start"])
    else:
        soon = coming_up(all_events, seen, {e["id"] for e in new_events + skipped})

    if not new_events and not soon:
        # Don't send an email that's empty or only a list of left-out events
        print(f"No new events and nothing coming up (checked {len(all_events)}, "
              f"{len(skipped)} left out). No email sent.")
        finish()
        return

    text_body = format_text(new_events, ranked, len(all_events), notes, skipped, soon)
    html_body = format_html(new_events, ranked, len(all_events), notes, skipped, soon)
    subject = subject_line(new_events, ranked, soon)
    print(text_body)

    # Step 5: deliver
    if preview:
        PREVIEW_FILE.write_text(html_body, encoding="utf-8")
        print(f"Preview written to {PREVIEW_FILE.name} (nothing emailed or marked seen).")
        webbrowser.open(PREVIEW_FILE.as_uri())
        return

    send_email(("[TEST] " if test else "") + subject, text_body, html_body)
    print("Email sent.")

    # Only save after the email went out, so a failed send
    # doesn't mark events as "seen" before you've been told about them.
    finish()


if __name__ == "__main__":
    main()
