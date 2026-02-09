# ML Picture Downloader (Bulk)

Windows-friendly bulk image downloader for ML datasets.

## Providers
- **DuckDuckGo (no API key)** (default)
- **Bing Image Search API (Azure)** (optional)

## Features
- Bulk download by query
- Auto-creates folders per query
- Selectable SafeSearch (Off/Moderate/Strict)
- Filters by image type (jpg/png) and minimum dimensions
- Deduplication by URL and by content hash
- Resumable runs via a small local cache

## Quick start (Windows / Python 3.11)

### Web UI (no CLI)
1) Install deps:
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2) Start UI:
```bat
python -m downloader.webui
```

3) Open in browser:
- http://127.0.0.1:5000

You can start downloads from the page.

1) Create venv and install deps:
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2) (Optional) If using Bing provider, set your Bing key:
```bat
setx BING_API_KEY "YOUR_KEY_HERE"
```
Open a new terminal after `setx`.

3) Run a download (DuckDuckGo, no key):
```bat
python -m downloader.cli download --provider ddg --query "golden retriever" --out "D:\ml\data\images" --limit 250 --type jpg --min-width 512 --min-height 512
```

Or with Bing:
```bat
python -m downloader.cli download --provider bing --query "golden retriever" --out "D:\ml\data\images" --limit 250 --safesearch Moderate --type jpg --min-width 512 --min-height 512
```

This will create:
`D:\ml\data\images\golden_retriever\...jpg`

## Notes
- You can pass `--out` each time to choose where images go.
- If you omit `--out`, it uses the default from `config.yaml`.
