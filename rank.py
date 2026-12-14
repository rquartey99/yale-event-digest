"""Step 4: Rank events by how well they match profile.md, using Claude.

Nothing is filtered out: every event gets a score (1-10), a one-sentence
summary, and a short reason. The digest sorts by score.

Needs the ANTHROPIC_API_KEY environment variable and `pip install anthropic`.
"""

from pathlib import Path

import anthropic
from pydantic import BaseModel

MODEL = "claude-haiku-5-5"
BATCH_SIZE = 40  # events per API request
PROFILE_FILE = Path(__file__).parent / "profile.md"

SYSTEM_PROMPT = """You help a Yale student decide which campus events to sign up for.
You'll get their profile and a list of events. For every event, return:
- score: 1-10 for how much this student would want to know about it (10 = must not miss)
- summary: one plain sentence saying what the event actually is
- reason: a few words on why it scored as it did, written to the student ("Tech Club recruiting event")
- off_audience: true only if the event is clearly restricted to people this student is not
  (see "Not for me" in the profile), e.g. undergraduates only, or members of a school or program
  they're not in. Events open to everyone, or where the audience is unclear, are false.

Return an entry for every event, using its exact id. Follow the ranking guidance in the profile."""


class EventRanking(BaseModel):
    id: str
    score: int
    summary: str
    reason: str
    off_audience: bool


class Rankings(BaseModel):
    rankings: list[EventRanking]


def _format_events(events):
    lines = []
    for e in events:
        lines.append(
            f"id: {e['id']}\n"
            f"calendar: {e['source']}\n"
            f"title: {e['title']}\n"
            f"host: {e['group']} ({e['type']})\n"
            f"when: {e['date']} {e['time']}\n"
            f"food: {'yes' if e['food'] else 'not listed'}\n"
            f"description: {e['description_full']}\n"
        )
    return "\n".join(lines)


def rank_events(events):
    """Add 'score', 'summary', 'reason' and 'off_audience' keys to each event, in place."""
    if not events:
        return events
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    profile = PROFILE_FILE.read_text(encoding="utf-8")

    for start in range(0, len(events), BATCH_SIZE):
        batch = events[start:start + BATCH_SIZE]
        response = client.messages.parse(
            model=MODEL,
            max_tokens=16000,
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": f"<profile>\n{profile}\n</profile>\n\n<events>\n{_format_events(batch)}</events>",
            }],
            output_format=Rankings,
        )
        by_id = {r.id: r for r in response.parsed_output.rankings}
        for e in batch:
            r = by_id.get(e["id"])
            # If Claude skipped an event, keep it with a neutral score rather than dropping it
            e["score"] = max(1, min(10, r.score)) if r else 5
            e["summary"] = r.summary if r else e["description"]
            e["reason"] = r.reason if r else "not ranked"
            e["off_audience"] = r.off_audience if r else False
    return events
