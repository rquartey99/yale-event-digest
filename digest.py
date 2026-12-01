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
from datetime import datetime, timedelta, timezone
from pathlib import Path

from emailer import format_html, format_text, send_email, subject_line
from fetch_events import fetch_feed, load_sources, parse_events
from rank import rank_events
from seen_store import find_new, has_source, load_seen, mark_seen, save_seen

PREVIEW_FILE = Path(__file__).parent / "digest_preview.html"
LAST_RUN_FILE = Path(__file__).parent / "last_run.txt"
TEST_SAMPLE = 8  # upcoming events per calendar in a --test email


SEND_HOURS = (6, 13)  # scheduled runs only send between 6am and 1pm Eastern


def now_eastern():
    """Current time in New Haven (EST offset; close enough for these checks)."""
    return datetime.now(timezone.utc) - timedelta(hours=5)


def today_eastern():
    return now_eastern().date().isoformat()


def too_late_scheduled_run():
    """GitHub sometimes starts scheduled runs many hours late. Don't email at 1am."""
    if os.environ.get("GITHUB_EVENT_NAME") != "schedule":
        return False  # manual and externally triggered runs always go ahead
    return not (SEND_HOURS[0] <= now_eastern().hour < SEND_HOURS[1])


def already_ran_today():
    return LAST_RUN_FILE.exists() and LAST_RUN_FILE.read_text().strip() == today_eastern()


def record_run():
    LAST_RUN_FILE.write_text(today_eastern() + "\n")


def main():
    preview = "--preview" in sys.argv
    test = "--test" in sys.argv
    if not (preview or test) and already_ran_today() and "--force" not in sys.argv:
        # The workflow has backup triggers in case GitHub delays or skips one;
        # only the first run each day sends anything.
        print("Already ran today. Nothing to do (use --force to run anyway).")
        return
    if not (preview or test) and too_late_scheduled_run():
        print(f"Scheduled run started at {now_eastern():%H:%M} Eastern, outside the "
              f"{SEND_HOURS[0]}am-{SEND_HOURS[1] - 12}pm window. Skipping; the next run will catch up.")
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
            upcoming = sorted((e for e in events if e["start"] >= datetime.now()), key=lambda e: e["start"])
            new_events.extend(upcoming[:TEST_SAMPLE])
        elif not has_source(seen, source["key"]) and source.get("first_run") == "silent":
            # First time seeing this calendar: record what's there without emailing it
            print(f"First run for {source['name']}: recorded {len(events)} existing events silently.")
        else:
            new_events.extend(find_new(events, seen))

    if not new_events:
        print(f"No new events (checked {len(all_events)}). No email sent.")
        if not preview:
            save_seen(mark_seen(all_events, seen))
            record_run()
        return

    # Step 4: rank by interest. Highest score first, soonest first among ties.
    # If ranking fails, fall back to date order.
    try:
        rank_events(new_events)
        ranked = True
    except Exception as err:
        print(f"(Ranking unavailable: {err}. Showing events by date instead.)\n")
        ranked = False

    skipped = []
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

    if not new_events:
        # Don't send an email that's only a list of left-out events
        print(f"Only left-out events today ({len(skipped)}): "
              + "; ".join(e["title"] for e in skipped) if skipped else "Nothing to send.")
        print("No email sent.")
        if not preview:
            save_seen(mark_seen(all_events, seen))
            record_run()
        return

    text_body = format_text(new_events, ranked, len(all_events), notes, skipped)
    html_body = format_html(new_events, ranked, len(all_events), notes, skipped)
    subject = subject_line(new_events, ranked)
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
    if not test:
        save_seen(mark_seen(all_events, seen))
        record_run()


if __name__ == "__main__":
    main()
