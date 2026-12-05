---
name: find-topics
description: Find catchy, timely story topics for the faceless story-shorts channel and pitch 10 ranked ideas with titles and opening lines, ready for /new-story. Use for "/find-topics", "find me topics", "what should my next video be", "give me video ideas", optionally with a theme ("/find-topics inventors", "/find-topics true crime").
---

# Find topics

Goal: in a few minutes, 10 story ideas that already have proof people care (a date coming up,
a spike in attention, or a proven viral fact), each one a real person or event that fits a 40–80 s
hand-inked story short. The user picks one and runs `/new-story <topic>`.

## 1. Gather (in parallel where you can)

1. Run `python tools/topic_sources.py` (add `--days 14` if the user wants to plan further ahead).
   It writes `topics/sources_<date>.md`: yesterday's most-viewed Wikipedia pages (trend signal) and
   historical events, births and deaths for the next 10 days (anniversary signal). Read it.
2. Web search for proven formats, 3–4 searches, e.g. `history story shorts million views <this month>`,
   `"forgotten" inventor viral short`, `<theme> story youtube shorts viral`. Look for topics and angles
   that small channels turned into big views (views far above subscriber count = the topic did the work).
3. Viral facts: Reddit blocks direct fetching, so web search instead, e.g.
   `site:reddit.com/r/todayilearned <theme or "inventor"> this week`, `TIL forgotten <theme>`.
   Upvote counts usually aren't visible this way, so treat these as hook ideas, not proof.
4. If the user gave a theme, keep only candidates that fit it.

## 2. Filter

Keep only stories that work in this format:
- a real person or event with a clear arc: strange or worst moment → spark → struggle → ending/legacy
- at most 4 key characters, drawable in period settings (no story that needs crowds of named people,
  sports footage, or copyrighted characters)
- well documented, so the facts can be checked in /new-story
- skip anyone who died recently or is alive and controversial, mass-casualty tragedies told for
  shock, and anything already in `Stories/` (listed at the top of the sources file) unless the
  angle is clearly new

## 3. Score each survivor (1–5 each, total /25)

| Score | 5 means |
|---|---|
| **Hook** | the first line makes you stop: a strange death, betrayal, absurd irony, huge stakes |
| **Arc** | clear rise and fall or reversal in under 200 words |
| **Visuals** | strong, varied scenes: lightning, labs, ships, courtrooms, storms, crowds |
| **Timing** | anniversary within 10 days, or trending now |
| **Freshness** | most people haven't heard it; or a famous name with an unknown side |

## 4. Pitch

Save to `topics/<date>.md` and show it in chat, best first:

```
1. <Person / event> — 23/25 (Hook 5 · Arc 5 · Visuals 4 · Timing 5 · Fresh 4)
   Title: He [did X] for [Y]          (also give one "How [someone] [outcome]" title)
   First line: <present-tense sentence dropping us into the strangest moment>
   Why now: <anniversary date or trend number>
   Cast: C1 …, C2 …   Check: <the one fact to verify first>
```

Then one line under the list: the 3 you'd make first and why (e.g. one is on an anniversary in
3 days, so make it first). Ask which number to make; when they pick, run the new-story skill with
that topic and its chosen title/first line as the starting point (fact-check as usual there).

Say plainly when a source failed (e.g. Reddit blocked) so the user knows what the ranking is based on.
Never present an unverified claim as fact in the pitch; put doubtful details under "Check".
