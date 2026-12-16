"""Research public Dallas founder bios and interviews for internship outreach."""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from interview_monitor.config import Config, Executive, Settings
from interview_monitor.monitor import crawl
from interview_monitor.sources import _clean, _fetch, build_sources, resolve_links
from outreach import pick, render

SCHOOLS = {
    "Stanford": ("Stanford University", "Stanford Graduate School of Business", "Stanford GSB"),
    "Jesuit Dallas": ("Jesuit Dallas", "Jesuit College Preparatory School of Dallas",
                      "Dallas Jesuit", "Jesuit College Prep of Dallas"),
}
ROLE = r"(?:co[- ]?)?founder|CEO|chief executive officer"
CITY = r"\b(?:Dallas|DFW|Plano|Frisco|Irving|Richardson|Fort Worth|McKinney)\b"
PERSON = r"[A-Z][\w’'.-]+(?: [A-Z][\w’'.-]+){1,3}"
EMPLOYER = r"[A-Z0-9][\w&'.-]*(?: [A-Z0-9][\w&'.-]*){0,4}"
BIO = re.compile(
    rf"(?P<name>{PERSON})(?:[, |–—:-]+| is (?:the |a )?)"
    rf"(?i:(?:{ROLE})(?: (?:and|&) (?:{ROLE}))?(?: at| of)?)[ ,:–—-]+"
    rf"(?P<company>{EMPLOYER})"
)


def public_results(query, key):
    url = "https://api.search.brave.com/res/v1/web/search?" + urlencode(
        {"q": query, "count": 20, "extra_snippets": "true"})
    data = json.loads(_fetch(url, headers={"X-Subscription-Token": key,
                                          "Accept": "application/json"}))
    return data.get("web", {}).get("results", [])


def discover(key):
    for school, aliases in SCHOOLS.items():
        for alias in aliases[:2]:
            query = f'"{alias}" "Dallas" (founder OR CEO) startup -site:alumni.stanford.edu -site:alumnidirectory.stanford.edu'
            try:
                rows = public_results(query, key)
            except (OSError, RuntimeError, ValueError) as exc:
                print(f"{alias} search incomplete ({type(exc).__name__})", file=sys.stderr)
                rows = []
            for row in rows:
                url = row.get("url", "")
                host = urlsplit(url).hostname or ""
                if not url.startswith("https://") or host.endswith("alumni.stanford.edu") or host.endswith("alumnidirectory.stanford.edu"):
                    continue
                parts = [_clean(s) for s in [row.get("title"), row.get("description"),
                                             *(row.get("extra_snippets") or [])]]
                evidence = " | ".join(parts)
                if not re.search(CITY, evidence, re.I):
                    continue
                if not any(a.casefold() in evidence.casefold() for a in aliases):
                    continue
                match = BIO.search(evidence)
                if match:
                    yield {**match.groupdict(), "school": school, "url": url,
                           "evidence": evidence}
            time.sleep(1.1)


def highlights(person, item, transcript=""):
    # Only take complete sentences on a line explicitly labeled with the full name.
    answers = []
    for number, line in enumerate(transcript.splitlines(), 1):
        speaker, _, body = line.partition(":")
        if speaker.strip().casefold() != person.name.casefold():
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", body.strip()):
            if 35 <= len(sentence) <= 220 and sentence.endswith((".", "!", "?")):
                answers.append((sentence, number))
    if not answers:
        answers = [(s, None) for s in re.split(r"(?<=[.!?])\s+", _clean(item.summary))
                   if 35 <= len(s) <= 230 and not re.search(
                       r"subscribe|https?://|sponsor|follow us|buy now", s, re.I)]
    def score(pair):
        return len(re.findall(r"\b(?:learned|because|customers?|mistake|decided|built|changed|grew|pivoted|challenge)\b|\d+%?", pair[0], re.I))

    seen = set()
    for sentence, line in sorted(answers, key=score, reverse=True):
        if sentence.casefold() in seen:
            continue
        seen.add(sentence.casefold())
        if line:
            yield f'Transcript line {line} (check attribution): “{sentence}”'
        else:
            yield f"Description excerpt (check context): {sentence}"
        if len(seen) == 3:
            break
    if not seen:
        yield "No substantive excerpt available. Review the linked interview."


def report(records, transcripts, limit, preview=False):
    groups = {}
    for row in records:
        key = tuple(row[field].strip().casefold() for field in ("name", "company"))
        if all(key) and row["school"] in SCHOOLS:
            group = groups.setdefault(key, [])
            if not any((r["url"], r["school"]) == (row["url"], row["school"]) for r in group):
                group.append(row)
    if not groups:
        print("No matching public bios. Check search warnings or supply public leads.")
        return
    sources = [] if preview else build_sources()
    for index, rows in enumerate(list(groups.values())[:limit]):
        row = rows[0]
        person = Executive(str(index), row["name"].strip(), company=row["company"].strip(),
                           company_match="require")
        print(f"\n## {person.label} — possible match, verify school and employer")
        for bio in rows:
            print(bio["school"], bio["url"], bio.get("evidence", ""), sep="\n")
        if preview:
            continue
        items, _, errors, _ = crawl(Config([person], Settings()), sources, days=365)
        if errors:
            print(f"Incomplete interview search ({len(errors)} source errors)", file=sys.stderr)
        best = pick(items, datetime.now(timezone.utc))
        if not best:
            print("No qualifying interview in the past year.")
            continue
        resolve_links([best])
        print(best.title)
        for point in highlights(person, best, transcripts.get(best.url, "")):
            print("-", point)
        print(render(person, best, "[Your name]", "[Your project and proposed contribution]"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leads", type=Path, help="Public bio JSON instead of Brave Search")
    parser.add_argument("--transcripts", type=Path, help="JSON keyed by interview URL")
    parser.add_argument("--preview", action="store_true", help="Show candidates only")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("Use a positive limit")
    key = os.getenv("BRAVE_SEARCH_API_KEY")
    if not args.leads and not key:
        parser.error("Set BRAVE_SEARCH_API_KEY or supply --leads with public bios")
    records = json.loads(args.leads.read_text(encoding="utf8")) if args.leads else discover(key)
    transcripts = json.loads(args.transcripts.read_text(encoding="utf8")) if args.transcripts else {}
    report(records, transcripts, args.limit, args.preview)


if __name__ == "__main__":
    main()
