# wrappear

Turn an activity export into a shareable, **Spotify-Wrapped-style** static page — computed from your real data.

- **Privacy-first:** runs 100% locally. Nothing is uploaded.
- **Honest by design:** if a metric is missing (heart rate, swim distance, GPS), the output says so. No invented numbers.
- **Static output:** a single folder you can open on your phone or host on GitHub Pages.

> MVP in progress. Current focus: **Strava export ZIP → dataset + report** (HTML bundler next).

## What it generates

```text
dist/
  dataset.json    # computed metrics (source of truth)
  report.json     # coverage & warnings (what was missing)
  index.html      # self-contained vertical wrapped (WIP)
  story-card.jpg  # 1080x1920 share card (WIP)
```

## Quick start (local)

```bash
# 1) Python deps (core analysis)
python3 -m venv .venv
. .venv/bin/activate
pip install -e "packages/core[dev]"

# 2) Build from a Strava export
node apps/cli/src/index.js build --in ~/Downloads/export_XXXX.zip --year 2026 --out dist --lang es

# or, after npm install/link:
# wrappear build --in export.zip --year 2026 --out dist
```

## CLI

```bash
wrappear build --in <export.zip|folder> [--year 2026] [--out dist] [--name "Tu año"] [--lang es|en] [--units metric|imperial] [--private] [--no-geo]
wrappear doctor
```

- `--in` Strava export ZIP or extracted folder (must contain `activities.csv`).
- `--year` year to summarize (default: latest year found). `--year all` supported by core.
- `--private` forces a neutral name.
- `--no-geo` skips country map detection.

## How it works (and what it refuses to guess)

1. Reads `activities.csv` (Spanish/English headers, duplicate columns handled).
2. Matches and parses `.fit/.fit.gz` files by filename to extract GPS tracks and heart-rate samples.
3. Normalizes into a common activity model and computes totals, per-sport, monthly, daily, records, streaks and comparisons (only against years present in the same export).
4. Detects countries from GPS points (Natural Earth). Activities without GPS are reported, not guessed.
5. Emits `dataset.json` + `report.json` with coverage flags.

**Honesty rules:**
- No heart-rate samples in the export → HR shown as unavailable (never estimated).
- Sport distance not recorded (e.g. pool swim with 0 distance) → shown as time/sessions, not km.
- Partial-year export → real date range is shown.

## Project layout (hybrid)

```text
apps/cli/            # Node/TS CLI (orchestration, bundling)
packages/core/       # Python analysis engine (Strava ingest, FIT/CSV, metrics, geo)
packages/web/        # Static template (HTML/CSS/JS) + assets
examples/demo/       # synthetic demo (no personal data)
```

## Privacy

- Everything runs locally on your machine.
- The tool does not upload your export or your data anywhere.
- Use `--private` to keep the name neutral. The demo in this repo uses **synthetic data only**.

## Roadmap

- [x] Strava ZIP ingest (CSV + FIT/GPS)
- [x] Metrics + coverage/report + country detection
- [ ] Self-contained HTML bundler (template + dataset inline)
- [ ] Share card render
- [ ] Optional video render (`--video`, ffmpeg + playwright)
- [ ] More inputs (GPX/FIT folder, Garmin) — see also the planned `wrap-everything` project
- [ ] More languages/themes

## Credits / licenses

- Code: MIT.
- Map data: [Natural Earth](https://www.naturalearthdata.com/) (public domain).
- Fonts (planned bundle): Space Grotesk & Inter (SIL Open Font License).
- Not affiliated with Strava.

## Status

Early MVP. The core analysis works; the web bundler is being wired next. Contributions welcome once the MVP lands.
