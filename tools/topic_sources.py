"""Raw topic candidates for /find-topics: upcoming anniversaries + what is trending on Wikipedia.

    python tools/topic_sources.py              (next 10 days)
    python tools/topic_sources.py --days 14

Writes topics/sources_<YYYY-MM-DD>.md (one line per candidate) and prints its path.
Uses only Wikimedia's public APIs (no key). Reddit/YouTube are checked by Claude with web search.
"""
import argparse
import datetime as dt
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "StoryEditor-topic-finder/1.0"}
SKIP = re.compile(r"^(Main_Page|Special:|Wikipedia:|Portal:|File:|Help:|List_of|Deaths_in|\d{4}_in_|"
                  r".*_filmography|.*_discography|.*_\(TV_series\)|.*_season)", re.I)


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def short(text, n=130):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def anniversaries(days):
    lines = []
    today = dt.date.today()
    for i in range(days):
        d = today + dt.timedelta(days=i)
        try:
            feed = get(f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/all/{d:%m}/{d:%d}")
        except Exception as e:                                      # one bad day shouldn't stop the run
            lines.append(f"{d:%b %d} | ERROR {e}")
            continue
        picks = []
        seen = set()
        for kind, items, max_year, cap in (("event", feed.get("selected", []), 1990, 8),
                                           ("died", feed.get("deaths", []), 1965, 8),
                                           ("born", feed.get("births", []), 1930, 5)):
            n = 0
            for it in items:
                year = it.get("year", 9999)
                if year > max_year or not it.get("pages"):
                    continue
                page = it["pages"][0]
                title = page.get("normalizedtitle") or page.get("title", "")
                if title in seen:                                   # the feed repeats some events
                    continue
                seen.add(title)
                text = short(it.get("text", ""), 110)
                # people already self-describe in `text`; events need the page summary for context
                extra = "" if kind != "event" else " | " + short(page.get("extract", ""), 80)
                picks.append(f"{d:%b %d} | {kind} {year} | {title} | {text}{extra}")
                n += 1
                if n >= cap:
                    break
        lines += picks
    return lines


def trending():
    y = dt.date.today() - dt.timedelta(days=1)
    try:
        data = get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/"
                   f"{y:%Y}/{y:%m}/{y:%d}")
    except Exception as e:
        return [f"ERROR {e}"]
    out = []
    for a in data["items"][0]["articles"]:
        if SKIP.match(a["article"]):
            continue
        out.append(f"{a['article'].replace('_', ' ')} | {a['views']:,} views")
        if len(out) >= 60:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=10)
    args = ap.parse_args()
    out_dir = ROOT / "topics"
    out_dir.mkdir(exist_ok=True)
    done = sorted(p.name for p in (ROOT / "Stories").iterdir() if p.is_dir()) if (ROOT / "Stories").exists() else []
    ann, trend = anniversaries(args.days), trending()
    path = out_dir / f"sources_{dt.date.today():%Y-%m-%d}.md"
    path.write_text(
        f"# Topic sources {dt.date.today()}\n\n"
        f"Stories already made (skip unless a new angle): {', '.join(done) or 'none'}\n\n"
        f"## Trending on Wikipedia yesterday (top {len(trend)})\n" + "\n".join(trend) + "\n\n"
        f"## Anniversaries, next {args.days} days ({len(ann)})\n"
        "date | kind year | page | what happened | summary\n" + "\n".join(ann) + "\n",
        encoding="utf-8")
    print(f"{path}  ({len(trend)} trending, {len(ann)} anniversaries)")


if __name__ == "__main__":
    main()
