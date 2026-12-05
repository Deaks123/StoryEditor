# StoryEditor

Turn a script, a voiceover and a folder of still images into a finished, narrated, animated
history video: vertical Shorts (1080x1920) or long-form YouTube (1920x1080).

Built for the faceless history channel **Dreadful History**, where one person writes, voices and
publishes a researched short documentary every day. Making that kind of video normally needs an
animator, an editor and a sound mixer; StoryEditor does that part in one command.

## What it does

- **Cuts to the narration.** Transcribes the voice with Whisper and cuts each scene exactly on its
  line (`anchors.txt`), snapping cuts to natural pauses.
- **Animates still images for free.** 2.5D depth-parallax camera moves (Depth Anything V2, CPU-only
  ONNX) plus drifting dust, and optional motion layers per scene: fire, smoke, embers, sky, water,
  glow, stars, snow, rain, bubbles, flash, breathing.
- **Captions.** Word-timed, 1-3 words at a time, with a dim-to-bright pop; a `captions_fix.txt`
  corrects Whisper's spelling of names.
- **Opening hook.** Big title for the first 3 seconds from `hook.txt`.
- **Sound.** Generated music bed (`tools/make_music.py`, moods: heist, mystery, sad, war, wonder,
  comedy), word-triggered sound effects from `sfx.txt`, voice ducking, two-pass loudness to -14 LUFS.
- **Film finish.** Optional old-cel look: soft ink, bloom, warm blacks, vignette, grain.
- **Checks itself.** Verifies the export (resolution, frame rate, loudness, black frames) and writes
  a contact strip of frames to look at.
- **Claude Code workflow.** `skills/` holds the Claude Code skills that research and write each
  story (with an "unverified facts" list), the image prompts and the voiceover, then run the edit.

## Quick start

Python 3.11, Windows/macOS/Linux. FFmpeg comes from the `imageio-ffmpeg` package.

```bash
pip install -r requirements.txt
```

A story folder looks like this:

```
Stories/MyStory/
  Voice.mp3            narration
  images/Scene01.png   one image per scene, in story order
  images/Scene02.png ...
  anchors.txt          optional: "02 | first words of scene 2's line" (tools/narration_chunks.py writes it)
  hook.txt             optional: opening title lines, *word* = yellow
  sfx.txt              optional: "trigger words | whoosh|hit|sting|stamp | gain dB"
  motion.txt           optional: "07 | fire smoke embers"
  captions_fix.txt     optional: "Kexburg => Kecksburg"
  music.wav            optional: python tools/make_music.py Stories/MyStory mystery
```

Then:

```bash
python tools/narration_chunks.py Stories/MyStory --scenes 25   # split the voice into one line per scene
python tools/finish_story.py Stories/MyStory --captions --look film
```

The result is `Stories/MyStory/Output/Final_Video.mp4`.

**Long-form 16:9:** set two environment variables first.

```bash
STORY_ASPECT=16:9 STILL_SECONDS=8 python tools/finish_story.py Stories/MyEpisode --captions --look film
```

(PowerShell: `$env:STORY_ASPECT='16:9'; $env:STILL_SECONDS='8'` on the line before.)

**Depth model (optional):** download Depth Anything V2 Small as ONNX (Apache-2.0, e.g. from the
`onnx-community/depth-anything-v2-small` repository on Hugging Face) and save it as
`tools/models/depth_anything_v2_small.onnx`. Without it, stills get a plain slow zoom instead of the
parallax move.

**Voice:** `make_voice.py` makes a voiceover with edge-tts, or bring your own recording and run
`python tools/import_voice.py Stories/MyStory path/to/voice.wav` (trims silence, caps long pauses,
optional `--speed 1.12` for Shorts pacing).

## Tools

| Script | What it does |
|---|---|
| `tools/finish_story.py` | Images + optional video clips -> finished video in one go (stills, edit, check) |
| `tools/still_clips.py` | Camera-move clip for every still (depth parallax or flat zoom) |
| `tools/depth_move.py` / `motion_layers.py` | The 2.5D move and the animated effect layers |
| `tools/narration_chunks.py` | Transcribes the voice and splits it into one chunk per scene |
| `tools/import_voice.py` | Imports a recorded voiceover (trim, pause cap, speed) |
| `tools/make_music.py` | Generates a royalty-free music bed in a chosen mood |
| `tools/expand_prompts.py` | Expands `{STYLE}`/`{C1}` tokens in prompt files from `cast.json`, so every repeat is identical |
| `tools/make_animatic.py` | Free storyboard preview cut to the voice, before making any images |
| `tools/topic_sources.py` | Gathers this week's anniversaries and Wikipedia trends for topic ideas |
| `tools/check_output.py` / `check_frames.py` | Verify an export |
| `tools/image_grid.py` / `clip_grid.py` | Contact sheets for checking images and clips |
| `story_editor.py` | The editor underneath (also works with real video clips; see below) |

## The editor (`story_editor.py`)

```bash
python story_editor.py path/to/MyStory [options]
```

1. Finds every hard cut inside each clip, merges flash frames, and trims blended transition frames.
2. Transcribes the voice and scores every gap between words (sentence ends highest, then commas, then pauses).
3. Spreads the shots across the narration in story order and snaps each cut to the best nearby pause.
4. Fits each shot to its slot with a gentle speed change (0.8x to 1.15x), a trim, or a short hold.
5. Keeps the clips' own sound under the voice, ducked while the narrator speaks; normalises loudness in two passes.

Output in `MyStory/Output/`: `Final_Video.mp4` (H.264 CRF 18, AAC 320k, ~-14 LUFS, true peak under
-1 dBTP), `timeline.json` (every shot and the words over it), `transcript.txt`, `edit_log.txt`.

| Option | What it adds |
|---|---|
| `--style ink` | all of the below at once |
| `--whips all` / `clips` | zoom-punch and blur whip instead of a hard cut |
| `--look film` | old-cel finish |
| `--captions` | word-timed captions (needs faster-whisper) |
| `--caption-color white\|yellow` | caption colour |
| `--music file` / `--music-gain -13` / `--no-music` | music bed, ducked by the voice |
| `--hook-secs 3.0` / `--no-hook` | `hook.txt` title length |
| `--fx-pack DIR` | your own sound effects, matched by file name (`whoosh*`, `hit*`, `sting*`, `chime*`) |
| `--from-timeline` | re-render after editing `Output/timeline.json` by hand |
| `--scene-threshold 0.15` | lower it if similar-looking shots aren't being split |
| `--shots-per-clip N` | split every clip evenly into N shots instead of detecting cuts |
| `--whisper-model base.en` | `small.en` is more accurate but slower |
| `--preset slow` | `veryfast` for quick drafts |

`examples/sfx/` has four small sound effects to try `--fx-pack` with.

## Limits

- Scenes are matched to the narration in order; the editor doesn't look at what's in each picture.
- Sound effects are placed by cue words or cut type, not by what happens on screen.

## License

MIT, see `LICENSE`. The optional depth model has its own license (Apache-2.0).
