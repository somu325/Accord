# Accord Product Video (`accord-video`)

Automated Playwright capture + Remotion video assembly for the **2½-minute Accord product demo** (`1920×1080`, `30 fps`, H.264).

## Quick start (two commands, local Node)

```bash
npm install
npx playwright install chromium   # first time only
```

Then re-create everything from scratch:

```bash
npm run capture   # resets the live demo app and records S01..S08 into clips/*.webm + clips/manifest.json
npm run render    # assembles clips, title cards, lower-thirds, zooms, 4x speed-ups & captions into out/accord-demo.mp4
```

## Docker (zero local dependencies)

The container bundles Node 22, FFmpeg, Noto/emoji fonts, Playwright Chromium, and Remotion's headless browser, and writes directly to `./clips` and `./out`:

```bash
docker compose build
docker compose run --rm capture   # records S01..S08 into clips/*.webm + clips/manifest.json
docker compose run --rm render    # renders out/accord-demo.mp4
```

Or run both in one step:

```bash
docker compose run --rm all
```

To open interactive Remotion Studio on `http://localhost:3000`:

```bash
docker compose up studio
```

## Outputs

- `clips/s01-welcome.webm` … `clips/s08-ops-proof.webm` — raw 1440×900 (`2×` DPR) recordings of the live app at `https://accord-web-s26dta2zia-el.a.run.app`.
- `clips/manifest.json` — measured timestamps for segment trims, live-voice wait speed-ups (> 3 s → 4× with ⏩ badge), and 1.0→1.35× zoom moments.
- `out/accord-demo.mp4` — final 1920×1080, 30 fps H.264 video (~150 s).
- `out/voiceover.md` — timed narration script matching the on-screen captions.

## Optional overrides

- Local studio preview: `npm run studio`
- Custom deployment URL: `ACCORD_DEMO_URL=https://... npm run capture` (or `ACCORD_DEMO_URL=https://... docker compose run --rm capture`).
