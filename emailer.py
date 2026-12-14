"""Step 5: Format the digest and send it by email through Gmail.

The HTML email is laid out as an agenda:
    Coming up      earlier top picks happening in the next 3 days (a reminder)
    Don't miss     new top picks (score 8+) at a glance
    Day by day     events scoring 5+, grouped by date, with times down the side
    Everything else  lower scores (1-4), one line each with a short blurb
    Left out       events meant for other audiences (titles only)

Settings come from environment variables (never stored in this folder):
    DIGEST_FROM          the Gmail address that sends the digest
    DIGEST_TO            where the digest goes (e.g. your school email)
    GMAIL_APP_PASSWORD   a Gmail app password for DIGEST_FROM
"""

import html
import os
import smtplib
from datetime import date
from email.message import EmailMessage

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465  # SSL

TOP_SCORE = 8     # "Don't miss" box
AGENDA_SCORE = 5  # day-by-day agenda; below this goes to "Everything else"

FONT = "font-family:Segoe UI,Helvetica,Arial,sans-serif;"
NAVY = "#00356b"
GREEN = "#1b7f3b"
GRAY = "#8a8a8a"
AMBER = "#a85d00"

esc = html.escape


# ---------- small formatting helpers ----------

def _has_date(e):
    return e["start"].year < 9999  # unparseable dates are stored as datetime.max


def _nice_day(e, long=False):
    """'Tue, Dec 1' (or 'Tuesday, December 1' when long)."""
    if not _has_date(e):
        return "Date TBD"
    fmt = "%A, %B " if long else "%a, %b "
    return e["start"].strftime(fmt) + str(e["start"].day)


def _nice_time(e):
    t = e["time"].lower()
    return "All day" if t in ("", "12:00am") else t


def _short_location(e):
    """Trim full street addresses down to the useful part."""
    loc = e["location"].strip(" -")
    if not loc:
        return "Location TBD"
    if loc.lower().startswith("private location"):
        return "Location on RSVP page"
    loc = loc.split(", New Haven")[0]
    loc = loc.replace("165 Whitney Avenue", "Evans Hall").replace("165 Whitney Ave.", "Evans Hall")
    return loc if len(loc) <= 42 else loc[:40].rsplit(" ", 1)[0] + "..."


def _calendar_label(e):
    return "SOM" if e["source_key"] == "som" else e["source"]


def _summary(e):
    return e.get("summary") or e["description"]


def _score_pill(score):
    color = GREEN if score >= TOP_SCORE else NAVY if score >= AGENDA_SCORE else GRAY
    return (f'<span style="display:inline-block;padding:1px 7px;border-radius:9px;background:{color};'
            f'color:#fff;font-size:12px;font-weight:600;">{score}</span>')


def _calendar_badge(e):
    bg, fg = ("#e6eef7", NAVY) if e["source_key"] == "som" else ("#e3f4f1", "#11695c")
    return (f'<span style="display:inline-block;padding:0 6px;border-radius:4px;background:{bg};color:{fg};'
            f'font-size:11px;font-weight:600;">{esc(_calendar_label(e))}</span>')


def _repeats(e):
    """'Repeats · 12 dates through Feb 22' for a recurring series, else ''."""
    dates = [d for d in e.get("repeats", []) if d.year < 9999]
    if len(dates) < 2:
        return ""
    return f"Repeats · {len(dates)} dates through {dates[-1]:%b} {dates[-1].day}"


def _repeats_html(e):
    r = _repeats(e)
    return f' &nbsp;<span style="color:#7a5ea8;font-size:12px;">&#128257; {esc(r)}</span>' if r else ""


def _food(e):
    return ' &nbsp;<span style="color:#2e7d32;font-size:12px;">&#127869; Food</span>' if e["food"] else ""


def _section_title(name, count=None):
    suffix = f" ({count})" if count is not None else ""
    return (f'<div style="margin:22px 0 6px;font-size:13px;font-weight:700;letter-spacing:.06em;'
            f'text-transform:uppercase;color:{NAVY};border-bottom:2px solid {NAVY};padding-bottom:3px;">'
            f'{esc(name)}{suffix}</div>')


# ---------- plain text (terminal + email fallback) ----------

def format_text(events, ranked, total, notes=(), skipped=(), upcoming=()):
    """Plain-text digest, used for the terminal and as the email fallback."""
    lines = []
    if upcoming:
        lines.append("Coming up (top picks from earlier digests):")
        for e in upcoming:
            lines.append(f"  - {_nice_day(e)} {_nice_time(e)}: {e['title']} @ {_short_location(e)}")
            lines.append(f"    {e['link']}")
        lines.append("")
    lines += [f"{len(events)} new event(s) out of {total}:" if events else "No new events today.", ""]
    for e in events:
        score = f"[{e['score']}/10] " if ranked else ""
        lines.append(f"- {score}{e['title']}")
        lines.append(f"    {_calendar_label(e)} | {_nice_day(e)} {_nice_time(e)} | {e['group']} @ {_short_location(e)}")
        if _repeats(e):
            lines.append(f"    {_repeats(e)}")
        if _summary(e):
            lines.append(f"    {_summary(e)}")
        if ranked:
            lines.append(f"    Why: {e['reason']}")
        if e["food"]:
            lines.append("    Food provided")
        lines.append(f"    {e['link']}")
        lines.append("")
    if skipped:
        lines.append(f"Left out {len(skipped)} event(s) meant for other audiences:")
        for e in skipped:
            lines.append(f"  - {e['title']} ({e['source']}, {e['group']}): {e['reason']}")
            lines.append(f"    {e['link']}")
        lines.append("")
    lines.extend(notes)
    return "\n".join(lines)


# ---------- HTML sections ----------

def _dont_miss_box(top):
    rows = "".join(
        f'<tr><td style="padding:3px 10px 3px 0;color:#555;font-size:13px;white-space:nowrap;vertical-align:top;">{_nice_day(e)}</td>'
        f'<td style="padding:3px 0;font-size:13px;"><a href="{esc(e["link"])}" style="color:{NAVY};font-weight:600;'
        f'text-decoration:none;">{esc(e["title"])}</a></td></tr>'
        for e in sorted(top, key=lambda e: e["start"]))
    return (f'<div style="background:#f3f7fb;border-left:4px solid {GREEN};padding:10px 14px;margin-bottom:6px;">'
            f'<div style="font-weight:700;font-size:13px;margin-bottom:4px;color:{GREEN};">DON\'T MISS</div>'
            f'<table cellpadding="0" cellspacing="0">{rows}</table></div>')


def _coming_up_box(upcoming):
    rows = "".join(
        f'<tr><td style="padding:3px 10px 3px 0;color:#555;font-size:13px;white-space:nowrap;vertical-align:top;">'
        f'{_nice_day(e)}, {_nice_time(e)}</td>'
        f'<td style="padding:3px 0;font-size:13px;"><a href="{esc(e["link"])}" style="color:{NAVY};font-weight:600;'
        f'text-decoration:none;">{esc(e["title"])}</a>'
        f'<span style="color:#888;"> &middot; {esc(_short_location(e))}</span>{_food(e)}</td></tr>'
        for e in upcoming)
    return (f'<div style="background:#fdf6ec;border-left:4px solid {AMBER};padding:10px 14px;margin-bottom:10px;">'
            f'<div style="font-weight:700;font-size:13px;margin-bottom:4px;color:{AMBER};">COMING UP '
            f'<span style="font-weight:400;color:#8a6a40;">&middot; top picks from earlier digests</span></div>'
            f'<table cellpadding="0" cellspacing="0">{rows}</table></div>')


def _agenda_row(e, ranked):
    pill = _score_pill(e["score"]) + " &nbsp;" if ranked else ""
    why = (f'<div style="color:#888;font-size:12px;margin-top:3px;">&#8627; {esc(e["reason"])}</div>'
           if ranked else "")
    summary = (f'<div style="font-size:13px;margin-top:5px;line-height:1.4;">{esc(_summary(e))}</div>'
               if _summary(e) else "")
    return (
        f'<table cellpadding="0" cellspacing="0" style="width:100%;border-bottom:1px solid #eee;"><tr>'
        f'<td style="width:70px;vertical-align:top;padding:10px 8px 10px 0;color:#555;font-size:13px;'
        f'font-weight:600;">{_nice_time(e)}</td>'
        f'<td style="vertical-align:top;padding:10px 0;">'
        f'<div style="font-size:15px;font-weight:600;line-height:1.3;">{pill}'
        f'<a href="{esc(e["link"])}" style="color:{NAVY};text-decoration:none;">{esc(e["title"])}</a></div>'
        f'<div style="color:#666;font-size:12px;margin-top:3px;">{_calendar_badge(e)} &nbsp;'
        f'{esc(e["group"])} &middot; {esc(_short_location(e))}{_food(e)}{_repeats_html(e)}</div>'
        f'{summary}{why}'
        f'</td></tr></table>')


def _agenda(events, ranked):
    """Events grouped under day headings, soonest first."""
    out, day = [], None
    events = sorted(events, key=lambda e: e["start"])
    for e in events:
        d = _nice_day(e, long=True)
        if d != day:
            out.append(_section_title(d, sum(_nice_day(x, long=True) == d for x in events)))
            day = d
        out.append(_agenda_row(e, ranked))
    return out


def _everything_else(events):
    """Lower scores: one line each plus a short blurb."""
    rows = []
    for e in sorted(events, key=lambda e: (-e["score"], e["start"])):
        blurb = (f'<div style="color:#777;font-size:12px;margin:2px 0 0 30px;line-height:1.35;">{esc(_summary(e))}</div>'
                 if _summary(e) else "")
        rows.append(
            f'<div style="padding:6px 0;border-bottom:1px solid #f0f0f0;font-size:13px;">'
            f'{_score_pill(e["score"])} &nbsp;<a href="{esc(e["link"])}" style="color:#333;text-decoration:none;'
            f'font-weight:600;">{esc(e["title"])}</a>'
            f' <span style="color:#888;">&middot; {_nice_day(e)} &middot; {esc(_calendar_label(e))}</span>{_food(e)}{_repeats_html(e)}'
            f'{blurb}</div>')
    return [_section_title("Everything else", len(events))] + rows


def _left_out(skipped):
    items = "".join(
        f'<li style="margin-bottom:3px;"><a href="{esc(e["link"])}" style="color:#777;">{esc(e["title"])}</a>'
        f' &middot; {esc(e["source"])}, {esc(e["group"])} &mdash; <i>{esc(e["reason"])}</i></li>'
        for e in sorted(skipped, key=lambda e: e["start"]))
    return (f'<div style="margin-top:22px;padding-top:8px;border-top:1px solid #e5e5e5;color:#888;font-size:12px;">'
            f'<b>Left out {len(skipped)} event(s) meant for other audiences</b>'
            f'<ul style="margin:4px 0 0;padding-left:18px;">{items}</ul></div>')


def format_html(events, ranked, total, notes=(), skipped=(), upcoming=()):
    """HTML version of the digest, laid out as an agenda."""
    if not events:
        top, agenda, rest = [], [], []
        counts = "No new events today"
    elif ranked:
        top = [e for e in events if e["score"] >= TOP_SCORE]
        agenda = [e for e in events if e["score"] >= AGENDA_SCORE]
        rest = [e for e in events if e["score"] < AGENDA_SCORE]
        counts = (f"{len(top)} top pick(s) &middot; {len(agenda) - len(top)} worth a look "
                  f"&middot; {len(rest)} more")
    else:
        top, agenda, rest = [], events, []
        counts = f"{len(events)} new event(s)"

    body = [
        f'<div style="{FONT}max-width:620px;color:#222;">',
        f'<div style="font-size:22px;font-weight:700;color:{NAVY};">Yale Event Digest</div>',
        f'<div style="color:#666;font-size:13px;margin:2px 0 14px;">{date.today():%a, %b} {date.today().day}, '
        f'{date.today():%Y} &middot; {counts} &middot; {total} on the calendars</div>',
    ]
    if events and not ranked:
        body.append('<div style="color:#a33;font-size:13px;">Ranking was unavailable today; events are listed by date.</div>')
    if upcoming:
        body.append(_coming_up_box(upcoming))
    if top:
        body.append(_dont_miss_box(top))
    body.extend(_agenda(agenda, ranked))
    if rest:
        body.extend(_everything_else(rest))
    if skipped:
        body.append(_left_out(skipped))
    for note in notes:
        body.append(f'<div style="color:#777;font-size:12px;margin-top:12px;">{esc(note)}</div>')
    body.append("</div>")
    return "\n".join(body)


# ---------- sending ----------

def _clip(title, n=60):
    return title if len(title) <= n else title[:n - 3] + "..."


def subject_line(events, ranked, upcoming=()):
    if not events:
        return f"Yale Events: no new events | Coming up: {_clip(upcoming[0]['title'])}"
    lead = f" | Top: {_clip(events[0]['title'])}" if ranked else ""
    return f"Yale Events: {len(events)} new{lead}"


def send_email(subject, text_body, html_body):
    """Send through Gmail. Raises if settings are missing or sending fails."""
    missing = [v for v in ("DIGEST_FROM", "DIGEST_TO", "GMAIL_APP_PASSWORD") if not os.environ.get(v)]
    if missing:
        raise RuntimeError(f"Email settings not set: {', '.join(missing)}")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Yale Event Digest <{os.environ['DIGEST_FROM']}>"
    msg["To"] = os.environ["DIGEST_TO"]
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    # App passwords are shown with spaces; Gmail accepts them either way
    password = os.environ["GMAIL_APP_PASSWORD"].replace(" ", "")
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as smtp:
        smtp.login(os.environ["DIGEST_FROM"], password)
        smtp.send_message(msg)
