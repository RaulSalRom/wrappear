# wrappear

Turn an activity export into a shareable, **Spotify-Wrapped-style** static page — computed from your real data.

- **Privacy-first:** runs 100% locally. Nothing is uploaded.
- **Honest by design:** if a metric is missing (heart rate, swim distance, GPS), the output says so. No invented numbers.
- **Static output:** a single folder you can open on your phone or host on GitHub Pages.

> MVP in progress. Accepts a **Strava export ZIP/folder** or **any folder/ZIP/file with FIT, GPX or TCX** activities.

## What it generates

```text
dist/
  dataset.json       # computed metrics (source of truth)
  dataset.web.json   # dataset adapted to the web template
  report.json        # detected source, manifest, coverage & warnings
  index.html         # self-contained vertical wrapped
  story-card.jpg     # 1080x1920 share card (WIP)
```

## Quick start (local)

```bash
# 1) Python deps (core analysis)
python3 -m venv .venv
. .venv/bin/activate
pip install -e "packages/core[dev]"

# 2) Build from a Strava export...
node apps/cli/src/index.js build --in ~/Downloads/export_XXXX.zip --year 2026 --out dist --lang es
# ...or from any folder/ZIP/file with FIT, GPX or TCX
node apps/cli/src/index.js build --in ~/Downloads/mis-actividades --out dist

# or, after npm install/link:
# wrappear build --in export.zip --year 2026 --out dist
```

## CLI

```bash
wrappear build --in <zip|folder|file> [--year 2026] [--out dist] [--name "Tu año"] [--lang es|en] [--units metric|imperial] [--private] [--no-geo] [--source auto|strava|files|garmin] [--strict]
wrappear build --in <zip|folder|file> --list
wrappear doctor
```

- `--in` Strava export ZIP/folder, or any folder/ZIP/single file with FIT, GPX or TCX.
- `--year` year to summarize (default: latest year found). Multi-year `--year all` is not fully wired yet.
- `--source` forces the adapter instead of auto-detection (`garmin`/Apple are detected but not implemented yet).
- `--list` prints the manifest and detected source without generating anything.
- `--strict` fails if any activity file cannot be parsed.
- `--private` forces a neutral name and hides activity names.
- `--no-geo` skips country map detection.

## How it works (and what it refuses to guess)

1. **Detects** the input by signatures: `activities.csv` (Strava), `DI_CONNECT/` (Garmin), `export.xml` (Apple Health) or loose activity files.
2. **Indexes and extracts safely** from ZIPs (anti zip-slip, only useful files, local temp).
3. **Parses** Strava CSV + FIT, or generic GPX/TCX/FIT with the standard library (`xml.etree` for GPX/TCX).
4. **Normalizes** into a common activity model, merges duplicates (same source id, or same start/sport/duration/distance) and keeps provenance (`source`, `raw_refs`).
5. Computes totals, per-sport, monthly, daily, records, streaks and comparisons (only against years present in the same export).
6. Detects countries from GPS points (Natural Earth). Activities without GPS are reported, not guessed.
7. Emits `dataset.json`, `dataset.web.json` and `report.json` (detected source, manifest, parsed-by-type, unparsed samples, coverage flags).

**Honesty rules:**
- No heart-rate samples in the export → HR shown as unavailable (never estimated).
- Sport distance not recorded (e.g. pool swim with 0 distance) → shown as time/sessions, not km.
- Partial-year export → real date range is shown.

## Project layout (hybrid)

```text
apps/cli/            # Node/TS CLI (orchestration, bundling)
packages/core/       # Python engine (ingest/detect, FIT/GPX/TCX/CSV, dedupe, metrics, geo)
packages/web/        # Static template (HTML/CSS/JS) + assets
examples/demo/       # synthetic demo (no personal data)
```

## Privacy

- Everything runs locally on your machine.
- The tool does not upload your export or your data anywhere.
- Use `--private` to keep the name neutral. The demo in this repo uses **synthetic data only**.

## Roadmap

- [x] Strava ZIP/folder ingest (CSV + FIT/GPS)
- [x] Generic GPX/TCX/FIT ingest with dedupe
- [x] Metrics + coverage/report + country detection
- [x] Self-contained HTML bundler (`dataset.web.json` + `index.html`)
- [ ] Share card render
- [ ] Optional video render (`--video`, ffmpeg + playwright)
- [ ] Garmin Connect export adapter
- [ ] More languages/themes

## Credits / licenses

- Code: MIT.
- Map data: [Natural Earth](https://www.naturalearthdata.com/) (public domain).
- Fonts (planned bundle): Space Grotesk & Inter (SIL Open Font License).
- Not affiliated with Strava, Garmin or other source platforms.

## Status

Early MVP. Core analysis and the static web bundler work; share card and video are still WIP. Contributions welcome once the MVP lands.
