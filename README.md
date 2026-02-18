## Acknowledgment

This project is a modified version of the original image downloader script created by Kriscyrus Alpuerto one of my (BIGATING CLASSMATE). Modifications were made to adapt the functionality for this specific project.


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

---

## How to Run the Project

Follow the steps below to set up and run this project on your local machine.

### 1. Clone the Repository

```bash
git clone https://github.com/chsrtian/ml_picture_downloader.git
```

This downloads a copy of the project files from GitHub to your computer.

### 2. Navigate into the Project Directory

```bash
cd ml_picture_downloader
```

This moves your terminal's working directory into the cloned project folder.

### 3. Install Required Dependencies

```bash
pip install -r requirements.txt
```

This installs all the Python libraries the project needs (listed in `requirements.txt`), including packages for image downloading, quality filtering, and the web interface.

### 4. Run the Dataset Downloader

```bash
python download_dataset.py
```

This runs the main download script. It will:

- Scan the `dataset/` folder for any images already downloaded.
- Identify which plant classes still need more images.
- Automatically download and validate images until each class meets the minimum requirement of **250 images**.
- Apply image augmentation as a fallback if not enough unique images are found online.

### 5. (Optional) Launch the Web UI

```bash
python -m downloader.webui
```

Then open your browser and go to [http://127.0.0.1:5000](http://127.0.0.1:5000) to use the graphical interface for downloading images.

---

### Customizing the Dataset: Editing `PLANT_CLASSES`

If you want to generate a **new dataset** with different image categories, you only need to modify one variable — `PLANT_CLASSES` — inside the `download_dataset.py` file.

#### What is `PLANT_CLASSES`?

`PLANT_CLASSES` is a Python list that defines the **categories (classes)** of images the script will search for and download. Each entry in the list represents one class label for your dataset. The downloader creates a separate folder for each class and fills it with images matching that label.

#### How to Edit `PLANT_CLASSES`

1. Open `download_dataset.py` in any text editor or IDE.
2. Locate the `PLANT_CLASSES` list near the top of the file (around **line 23**).
3. Replace the existing entries with your desired class names.

**Current default value:**

```python
PLANT_CLASSES = [
    "Juniper Bonsai",
    "Trident Maple Bonsai",
    "Japanese Maple Bonsai",
    # ... and more
]
```

**Example — Custom dataset of fruits:**

```python
PLANT_CLASSES = [
    "Apple Fruit",
    "Banana Fruit",
    "Mango Fruit",
    "Strawberry Fruit",
]
```

> **Note:** Each entry should be a descriptive search-friendly string. The script uses these names as search queries, so choose labels that return relevant image results (e.g., `"Golden Retriever Dog"` rather than just `"Dog"`).

## Notes
- You can pass `--out` each time to choose where images go.
- If you omit `--out`, it uses the default from `config.yaml`.
