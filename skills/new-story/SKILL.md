---
name: new-story
description: Make a hand-inked 2D animated story short for a faceless channel. Claude writes the story, titles, character sheets, scene image prompts, Seedance animation prompts and voiceover, makes Voice.mp3, then edits the finished video once the clips exist. Use for "/new-story <person or topic>", "make a story video about X", or to continue/finish a story folder under Stories/.
---

# New story video

Everything text-based happens here in Claude. The user only leaves for images (Google Flow) and
animation (Seedance). Work inside `Stories/<NameInPascalCase>/` in this project.

## 0. Resume check

If `Stories/<Name>/` already exists, look at what is there and continue from the first missing stage:
no `01_story.md` → stage 1 · no `Voice.mp3` or `03_scenes.md`/`04_seedance.md` → stage 2 ·
no `Clip*.mp4` → stage 4 (tell the user what to generate next) · clips present → stage 5.

## 1. Story and titles → `01_story.md` — then STOP for approval

If the user gave only a vague topic, pitch five story ideas in one line each and let them pick
(or suggest `/find-topics`, which ranks 10 timely ideas from anniversaries and trends).

Write **130–150 words** of narration (a **40–55 s** video at ~3–3.5 words/s; shorter videos are
watched to the end more often, which is what the platforms reward — first stats showed people
swiping away within ~6 s of 80–90 s videos):
- First line: one present-tense sentence that drops us into the strangest or worst moment.
- Every noun in the script must be drawable — each line becomes a picture.
- Then the arc: **spark** (origin or defining moment) → **vision** (the dream or mission) →
  **struggle** (betrayal, failure, poverty, opposition) → **end and legacy** (final days, what lives on).
- Short sentences, concrete actions and objects, no clichés like "little did he know".
- Last line: one short sentence that lands the point.
- For a real person or event, check every factual claim (use web search when unsure). List any
  detail you could not confirm under "Unverified" so the user can cut or keep it. Never present
  invented scenes as historical fact.

Give five titles, using mainly these patterns: "He [did X] for [Y]" and "How [someone] [outcome]".

`01_story.md` layout: `# Titles` (numbered) · `# Narration` · `# Unverified` · `# Sources` (if searched).
Show the user the titles and narration in chat, then wait for a yes or for changes.

## 2. Voice, then prompts (after approval) — write all prompts in one go, never stop midway

First write **`voiceover.txt`** — the approved narration, tuned for speech: spell out numbers and years
("eighteen fifty-six"), break long sentences, blank line between story beats (that becomes a pause),
"..." for a dramatic beat. No headings, scene numbers or timestamps. Make the voice in Google AI
Studio (voice Charon, see `voiceover_aistudio.txt`; Style = **brisk, punchy, propulsive pace, short
pauses, never slow** — the old "slow, measured" style made videos drag), download it, then
`python tools/import_voice.py Stories/<Name> <file>`: it caps pauses at 0.28 s and speeds the voice
up **1.12×** without changing pitch (`--speed 1` = as recorded) and prints the real length.
Aim for 40–60 s; over 60 s, trim the script.

**Scene count and narration chunks:** run `python tools/narration_chunks.py Stories/<Name> --scenes N`
with **N ≈ seconds ÷ 2** (a new picture every ~2 s, one per clause; 60 s → 30). It transcribes the
voice, splits the narration into N chunks at sentence and comma boundaries, and writes `anchors.txt`.
**Write exactly one scene per chunk, in order, showing what that chunk says** — the editor then cuts
each scene exactly on its line. If you change a scene's place in the story, edit `anchors.txt` to match
(`NN | first words of its line`, numbers as digits the way Whisper writes them). Each Seedance clip
covers 5 scenes in 15 s, so 25 scenes = 5 clips; the editor stretches or trims each shot to its line
(0.8×–1.15×, then a slow push-in if a line is much longer than its shot).

**Master style block** (paste the same block at the end of every image prompt):
> Premium hand-inked 2D cinematic animation still. Vintage editorial caricature meets graphic-novel
> illustration. Expressive, slightly asymmetrical faces with prominent noses, strong jaws, expressive
> brows and detailed eyes; natural body proportions with subtle exaggeration. Thin, irregular, organic
> black ink outlines. Flat colour with textured cel shading. Visible skin texture, wrinkles, stubble and
> cloth folds. Hand-drawn hair with solid ink masses and subtle coloured highlights. Muted, earthy,
> desaturated palette; warm amber highlights against deep navy-blue shadows. Subtle paper grain.
> Cinematic directional light, atmospheric depth, detailed hand-drawn environment with clear
> foreground, midground and background. Vertical 9:16. No 3D render, no Pixar style, no photorealism,
> no anime or manga, no vector minimalism, no glossy skin, no neon, no text, captions, logos or watermarks.

**Consistency tip:** put the master style block, one compact full description per character (and
per age variant), plus the Seedance rule and spec blocks into `cast.json`, write `03_scenes.src.md` and
`04_seedance.src.md` with `{STYLE}`, `{C1}`, `{RULES}`, `{SPEC}` tokens, then run
`python tools/expand_prompts.py Stories/<Name>`. Every repeat is then word-for-word identical.
See `Stories/NikolaTesla/` for a worked example.

**`02_characters.md`** — four character reference sheets, C1–C4, each in its own ```text block:
name and age; facial anatomy; hair style and colour; eye colour; skin tone; build; era- and
culture-accurate clothing; distinguishing features — give each lead a strong silhouette and **one
feature you can spot across the room** (a huge walrus moustache, a white barber's jacket, a top hat,
a pipe) and vary their builds so nobody can be confused; front, three-quarter, side profile and full-body
views on a neutral background; the master style block. If the story has fewer than four key people,
use age variants of the lead instead of inventing characters. Note at the top: generate these in
16:9 first and use them as references for every scene.

**`03_scenes.md`** — ALL scenes inside ONE ```text block (Google Flow's agent takes them together),
formatted `SCENE 01 — Title`, prompt, `---`, and so on. Every scene prompt must stand alone:
- reference IDs **and the full physical description** of each character in it, repeated every time —
  never "same as before"
- action, body language and facial emotion
- environment, era-accurate objects and architecture
- shot type and camera angle; vary close-up, medium, wide, over-the-shoulder, prop insert and reaction
  shots, never the same framing twice in a row; **at least a quarter of the scenes show a second
  person reacting** (shock, laughter, fear) — faces reacting hold attention
- every noun in the scene's narration line is visible in the picture
- lighting and atmosphere; foreground, midground, background
- the master style block and "Vertical 9:16"
Later scenes get exactly the same detail as early ones. Above the block, list file names to save
images as: `images/Scene01.png`, `images/Scene02.png` …, and a table of which scenes go in which clip.

**`motion.txt`** — one line per scene, `NN | tags`, picking what moves inside that still (free, used
by tools/motion_layers.py): fire, smoke, sky, water, glow, stars, breathe, embers, snow, rain, bubbles,
flash, or `none`. Only tag what is clearly in the picture (e.g. `13 | fire smoke embers`,
`05 | stars glow breathe`); see Stories/Flopnik/motion.txt.

**`hook.txt`** — the on-screen hook shown big in the top third for the first 3 s (early viewers
swipe within ~6 s, so this matters). 2–3 lines of at most 12 characters each, CAPS, the shocking
fact or contradiction, one key word in `*stars*` (yellow), e.g. `THE ARMY` / `LOST A WAR` / `TO *EMUS*`.
It should add to the first narration line, not repeat it.

**Music bed** — every video gets one: `python tools/make_music.py Stories/<Name> <mood>` writes an
original instrumental `music.wav` (free, synthesised locally) the length of the voice. Moods: heist
(ticking clock, pulsing bass), mystery, sad, war, wonder, comedy — pick the one that fits the era and
tone. The editor ducks it under the voice (`--music-gain`, default -13 dB; `--no-music`).

**`sfx.txt`** — 0–3 sound effects on the biggest beats only, `trigger words | sound | gain dB`, e.g.
`blows a tire | hit | -2`, `gone | sting | -4`. The sound's peak lands on the first trigger word
(cues are matched in order through the narration). Sounds: hit, sting, stamp, whoosh in `sfx/`
(`python tools/make_music.py --sfx` remakes them) or a file in `Stories/<Name>/sfx/`.

**`04_seedance.md`** — one section per clip (Clip1 = scenes 01–05, Clip2 = 06–10, …). For each:
"Upload in this order: Scene06, Scene07, …" and then the prompt in its own ```text block.
Each prompt is standalone and starts:
"Create a 15-second cinematic animated film using @image1, @image2, @image3, @image4 and @image5 in
their exact numerical order. Treat each reference image as a separate full-screen cinematic shot, not
as a collage." Image references restart at @image1 in every clip.
Then one entry per shot, 3 s each (`SHOT 01 — 00:00–00:03 | @image1`): character animation drawn from
that scene's prompt (breathing, blinks, eye movement, hands, hair and cloth physics, emotion), environment
motion (wind, dust, smoke, candle flicker, water, parallax), `Camera:` one purposeful move (slow push-in,
pull-back, lateral track, gentle arc, tilt, or a static close-up for emotion), `SFX:` natural sounds
for what is visible. If the last clip has fewer than 5 scenes, split the 15 s by importance; never pad
with repeats. End every prompt with these rules: exact order and timestamps; every image is its own
full-screen shot; clean cuts, never morph one image into another; keep identities, style, lighting and
backgrounds exactly; slow, deliberate, believable motion; hand-inked 2D only, no 3D or photoreal; no
shaky cam or rapid zoom; no dialogue, narration or music; natural sound effects only; no text, captions,
logos or watermarks. Duration exactly 15 s, vertical 9:16.

Check before handing over: scene count, one style block per scene, and every clip's timestamps run
00:00–00:15 in 3 s steps with no gaps or repeats.

## 3. Voice check and animatic

Tell the user the voice length and that they can swap `Voice.mp3` for their own recording or another
voice (`python tools/voice_samples.py Stories/<Name>` makes `voice_samples/ALL_VOICES.mp3` to compare,
then `python make_voice.py Stories/<Name> --voice <name>`; re-run narration_chunks.py afterwards). The editor uses whatever Voice.mp3 is there.
If they re-record, check the new length — the scene count may need adjusting.

Offer a free preview before they spend money on images and Seedance:
`python tools/make_animatic.py Stories/<Name>` builds `Stories/<Name>/_animatic/Output/Final_Video.mp4`,
one storyboard card per scene, cut to the voice with captions, to check pacing and story.

## 4. Hand-off for images and animation

Tell the user, briefly:
1. Google Flow: character sheets from `02_characters.md` (16:9), then all scenes from `03_scenes.md`
   in 9:16 with the sheets as references (Flow does about 24 per run; do the rest in a second run).
   Retry failed ones or use another model.
2. Save as `images/Scene01.png` … If the order is lost, they can paste a screenshot of the Flow grid
   here — read it against `03_scenes.md`, say which image is which scene and which are missing.
3. Seedance 2.5 (or similar), 9:16, 15 s: one generation per section of `04_seedance.md`, uploading the
   listed images in order. Save as `Clip1.mp4`, `Clip2.mp4` … in the story folder.
4. Come back and say "finish <Name>".

## 5. Edit

**Per-scene workflow (Flow images + some Veo clips in `scene_clips/SceneNN.mp4`):** one command does
it all — `python tools/finish_story.py Stories/<Name>` (extra args such as `--style ink` go to the
editor). It fills missing scenes with free still-image camera moves, builds `_build/`, edits, runs
`check_output.py`, writes `_build/Output/_strip.jpg` (look at it) and copies the result to
`Stories/<Name>/Output/Final_Video.mp4`. Run it in the background. The steps below are for the older
5-scenes-per-clip Seedance workflow.

Run `python story_editor.py Stories/<Name>` (add `--style ink` if the user wants whips, film look and
captions (white by default; `--caption-color yellow` for the old look); add `--fx-pack <folder>` if they have sound effects). Run it in the background — it
takes a few minutes. Afterwards: report shots found per clip (expect 5 each — if fewer, rerun with
`--scene-threshold 0.08` or `--shots-per-clip 5`), any warnings, and the final length; extract 3–4
frames with ffmpeg and look at them; point the user to `Output/Final_Video.mp4` and to
`Output/timeline.json` for tweaks (`--from-timeline` re-renders).
