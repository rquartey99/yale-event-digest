"""Step 5: Format the digest and send it by email through Gmail.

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

# Score bands for grouping the email into sections
SECTIONS = [
    ("Top picks", 8, 10),
    ("Worth a look", 5, 7),
    ("Everything else", 1, 4),
]


def _location(e):
    return e["location"].strip(" -") or "TBD"


def format_text(events, ranked, total, notes=(), skipped=()):
    """Plain-text digest, used for the terminal and as the email fallback."""
    lines = [f"{len(events)} new event(s) out of {total}:", ""]
    for e in events:
        score = f"[{e['score']}/10] " if ranked else ""
        lines.append(f"- {score}{e['title']}")
        lines.append(f"    {e['source']} | {e['date']} {e['time']} | {e['group']} @ {_location(e)}")
        summary = e.get("summary") or e["description"]
        if summary:
            lines.append(f"    {summary}")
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


def _event_html(e, ranked):
    esc = html.escape
    summary = e.get("summary") or e["description"]
    badge = (
        f'<span style="display:inline-block;min-width:38px;padding:2px 6px;margin-right:8px;'
        f'border-radius:10px;background:#00356b;color:#fff;font-size:12px;text-align:center;">'
        f'{e["score"]}/10</span>'
        if ranked else ""
    )
    parts = [
        '<div style="padding:12px 0;border-bottom:1px solid #e5e5e5;">',
        f'<div style="font-size:16px;font-weight:600;">{badge}'
        f'<a href="{esc(e["link"])}" style="color:#00356b;text-decoration:none;">{esc(e["title"])}</a></div>',
        f'<div style="color:#555;font-size:13px;margin-top:4px;">'
        f'<span style="padding:1px 5px;border:1px solid #bbb;border-radius:4px;font-size:11px;">{esc(e["source"])}</span> '
        f'{esc(e["date"])} {esc(e["time"])} &middot; '
        f'{esc(e["group"])} &middot; {esc(_location(e))}</div>',
    ]
    if summary:
        parts.append(f'<div style="font-size:14px;margin-top:6px;">{esc(summary)}</div>')
    if ranked:
        parts.append(f'<div style="color:#666;font-size:13px;font-style:italic;margin-top:4px;">Why: {esc(e["reason"])}</div>')
    if e["food"]:
        parts.append('<div style="color:#2e7d32;font-size:13px;margin-top:4px;">Food provided</div>')
    parts.append(f'<div style="margin-top:6px;"><a href="{esc(e["link"])}" style="font-size:13px;">RSVP &rarr;</a></div>')
    parts.append("</div>")
    return "\n".join(parts)


def _skipped_html(skipped):
    esc = html.escape
    items = "\n".join(
        f'<li style="margin-bottom:4px;"><a href="{esc(e["link"])}" style="color:#555;">{esc(e["title"])}</a>'
        f' &middot; {esc(e["source"])}, {esc(e["group"])}'
        f'<br><span style="font-style:italic;">{esc(e["reason"])}</span></li>'
        for e in skipped
    )
    return (
        '<div style="color:#777;font-size:12px;margin-top:20px;padding-top:8px;border-top:1px solid #e5e5e5;">'
        f'<div style="font-weight:600;margin-bottom:4px;">Left out {len(skipped)} event(s) meant for other audiences</div>'
        f'<ul style="margin:0;padding-left:18px;">{items}</ul></div>'
    )


def format_html(events, ranked, total, notes=(), skipped=()):
    """HTML version of the digest, grouped into score sections when ranked."""
    body = [
        '<div style="font-family:Segoe UI,Arial,sans-serif;max-width:640px;color:#222;">',
        f'<h2 style="color:#00356b;margin-bottom:4px;">Yale Event Digest &middot; {date.today():%b %d, %Y}</h2>',
        f'<div style="color:#555;margin-bottom:12px;">{len(events)} new event(s) out of {total} on the calendar.</div>',
    ]
    if ranked:
        for name, low, high in SECTIONS:
            group = [e for e in events if low <= e["score"] <= high]
            if group:
                body.append(f'<h3 style="margin:20px 0 0;border-bottom:2px solid #00356b;">{name} ({len(group)})</h3>')
                body.extend(_event_html(e, ranked) for e in group)
    else:
        body.append('<div style="color:#a33;">Ranking was unavailable today; events are listed by date.</div>')
        body.extend(_event_html(e, ranked) for e in events)
    if skipped:
        body.append(_skipped_html(skipped))
    for note in notes:
        body.append(f'<div style="color:#777;font-size:12px;margin-top:12px;">{html.escape(note)}</div>')
    body.append("</div>")
    return "\n".join(body)


def subject_line(events, ranked):
    top = events[0]["title"] if events else ""
    if len(top) > 60:
        top = top[:57] + "..."
    lead = f" | Top: {top}" if ranked and top else ""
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
