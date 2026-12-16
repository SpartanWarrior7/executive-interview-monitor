"""Generate local internship drafts from a separate Dallas prospect list."""

import argparse
import re
import sys
from datetime import datetime, timedelta, timezone

from interview_monitor.config import load_config
from interview_monitor.monitor import crawl
from interview_monitor.sources import build_sources, resolve_links


FEATURED = (
    "How I Built This", "Masters of Scale", "The Tim Ferriss Show",
    "The Diary of a CEO", "Lenny's Podcast", "The Twenty Minute VC",
    "20VC", "My First Million", "All-In Podcast", "Acquired",
    "Lex Fridman", "Y Combinator", "a16z Podcast", "TechCrunch",
    "Bloomberg", "CNBC", "Forbes", "Fortune", "The Wall Street Journal",
    "The New York Times", "Harvard Business Review", "NPR", "60 Minutes",
)
HIGH_VIEWS = 100_000


def prominent(item, extra=()):
    publisher = item.publisher.casefold().replace("’", "'")
    return any(re.search(r"(?<!\w)" + re.escape(name.casefold().replace("’", "'")) + r"(?!\w)",
                         publisher) for name in (*FEATURED, *extra) if name.strip())


def pick(items, now, extra=()):
    cutoff = now - timedelta(days=365)
    eligible = (i for i in items if i.published and cutoff <= i.published <= now
                and not i.slop and i.title and i.url.startswith(("https://", "http://")))
    return max(eligible, default=None, key=lambda i: (
        prominent(i, extra) or (i.view_count or 0) >= HIGH_VIEWS,
        i.score, i.view_count if i.view_count is not None else -1, i.published
    ))


def research(item):
    text = " ".join(item.text.split())
    quote = re.search(r'["“]([^"“”]{25,200})["”]', text)
    if quote:
        return f"Possible quote (verify speaker and wording): “{quote[1]}”"
    sentences = re.split(r"(?<=[.!?]) +", " ".join(item.summary.split()))
    details = [s for s in sentences if 35 <= len(s) <= 250
               and not re.search(r"subscribe|https?://|sponsored|follow us", s, re.I)]
    detail = max(details, key=lambda s: (bool(re.search(r"\d", s)), len(s)), default=item.title)
    return f"Discussion lead (check against source): {detail}"


def render(person, item, sender, pitch, extra=()):
    company = person.company or "your team"
    if not item:
        return f"{person.name} — {company}\nNo qualifying interview found. Draft skipped."
    reasons = []
    if prominent(item, extra):
        reasons.append(f"Featured outlet: {item.publisher}")
    if item.view_count is not None:
        reasons.append(f"{item.view_count:,} YouTube views")
    reasons.append(f"Interview score: {item.score}")
    reason = " | ".join(reasons)
    title = " ".join(item.title.split())
    outlet = f" with {item.publisher}" if item.publisher else ""
    return f"""{person.name} — {company}
{reason} | {item.published.date()}
{item.url}
{research(item)}

Subject: Internship at {company}

Hi {person.name.split()[0]},

I came across your interview{outlet}, “{title}”. [Mention one verified detail and why it connects to your work.]

I'm looking for a Dallas-area internship. {pitch}

Would you be open to a 15-minute call next week about a project I could take on at {company}?

Thanks,
{sender}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prospects", help="Monitor JSON with Dallas startup contacts")
    parser.add_argument("--sender", default="[Your name]")
    parser.add_argument("--pitch", default="[Describe something you built and how you could help.]")
    parser.add_argument("--prefer", action="append", default=[], type=str.strip,
                        help="Additional priority show or publisher (repeatable)")
    args = parser.parse_args()
    config = load_config(args.prospects)
    settings = config.settings
    sources = build_sources(min_video_seconds=settings.min_video_minutes * 60,
                            youtube_channels=settings.youtube_channels)
    items, _, errors, _ = crawl(config, sources, days=365)
    for error in errors:
        print("Incomplete search:", error, file=sys.stderr)
    now = datetime.now(timezone.utc)
    for person in config.executives:
        best = pick((i for i in items if i.exec_id == person.id), now, args.prefer)
        if best:
            resolve_links([best])
        print(render(person, best, args.sender, args.pitch, args.prefer), end="\n\n---\n\n")


if __name__ == "__main__":
    main()
