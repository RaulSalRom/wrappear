# Demo (synthetic)

This folder holds a **synthetic** example (no real personal data).  
The demo `dist/` will be published to GitHub Pages once the HTML bundler lands.

To regenerate the demo dataset from a synthetic fixture (coming next):
```bash
node ../../apps/cli/src/index.js build --in ./synthetic-export --year 2026 --out ./dist --name "Alex" --lang en
```
