# __APP__ — showcase film

Made with the `app-showcase-film` skill (~/.claude/skills/app-showcase-film).

`out/__APP__-film.mp4` is the master (1920×1080, 60 fps, H.264 + AAC 320k;
git-ignored); `__APP__-film.mp4` next to this file is the web encode (CRF 22,
AAC 192k, faststart) with `out/contact.jpg` as a contact sheet.

```bash
S=~/.claude/skills/app-showcase-film
$S/pipeline/build.sh --film film doctor     # dependencies, SoundFont or drop-in score
# After approval of PLAN.md, use the selected backend, for example
$S/capture/macos.sh --film film <tag> [--run <name>] [-- extra harness args]   # one take
$S/pipeline/build.sh --film film stills     # out/stills.jpg
$S/pipeline/build.sh --film film preview    # out/preview.mp4, half-size with mixed audio
$S/pipeline/build.sh --film film readcheck  # sampled layout and reading times
$S/pipeline/build.sh --film film            # sync + index + score + mix + render + mux + checks
$S/pipeline/build.sh --film film render     # after an edit-only change
(cd film/video && npx remotion studio)      # preview the edit
```

## Setup and review

Run these commands from the app root. Configure the capture harness, screen size, clip aspect,
BPM, hook, wordmark, optional brandSuffix and endLine in film.json. The build exports the design
fields to video/src/data/settings.json. The fixed master profile is 1920×1080 at 60 fps.
For composed music, install FluidSynth and put MuseScore_General.sf3 in
`~/.cache/app-showcase-film/sf/` (source URL in the skill's music/engine.py), or set
`soundfont` to a local SoundFont path relative to film.json or absolute.

The example needs an approved take named `demo`. Adapt plans.ts, scenes and audio.ts to the actual
shots. Use zero voice gain in silent regions. The active manifests in work/cap/.active point to
versioned attempts in work/cap/.takes. Old takes stay available until the owner approves deletion.

Watch the preview with and without sound. The master, web copy and contact sheet are replaced only
after successful QA. Check out/quality.json and review the reported frames at full resolution.
A failed attempt leaves previous exports in place. Both build and render write out/quality.json.
The other modes write out/MODE.json.

Every cut hangs on harness events (`video/src/plans.ts`); sections round to
bars (`video/src/sections.ts`); the score follows `music/sections.json`.

## Swapping the music

Set `"musicStyle": "dropin"` in film.json and put the track at
`music/score.wav` (48 kHz). It must follow `music/sections.json`.
