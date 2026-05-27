# Smart To-Do List & Task Categorizer

A Streamlit-based NLP-powered productivity app that turns **natural-language text** — whether typed, captured from images (OCR), or extracted from PDFs — into structured, categorized, and time-bound tasks.  

The system integrates **Tesseract OCR**, **date parsing**, **entity recognition**, and **task classification** to automate task management while remaining lightweight, local, and privacy-friendly.

---

## Features

- **Natural-language input**  
  Type phrases like:  
  > "Email Priya before 5pm Friday"  
  The app automatically extracts the *deadline*, *people*, and *category*.

- **OCR from images**  
  Upload handwritten or screenshot notes — the app uses **Tesseract OCR** via `pytesseract` to extract text.

- **PDF ingestion**  
  Upload PDF documents; it identifies task-like lines and suggests structured entries.

- **Bulk task analysis**  
  Paste multiple lines of text — the app analyses and imports them as tasks simultaneously.

- **Task Board**  
  - Filter by category  
  - View deadlines and metadata  
  - Edit or delete tasks inline

- **Deadline management**  
  Automatically removes expired tasks from the board.

- **Lightweight reminder system**  
  - In-app toast notifications  
  - Optional synthesized audio chime  
  - Browser push notifications (requires user permission)

- **Settings panel**  
  - Desktop & email notification toggles  
  - Default reminder offset (includes "10 minutes")  
  - Daily digest hour (for scheduled notifications)  
  - Sound options (Chime, Bell, Ping)  
  - Theme and display preferences  

---

## Project Structure

```
smart_todo_beautiful_ui/
├── app/
│   └── app.py                  # Streamlit UI — tabs, forms, task board, analytics, settings
├── core/
│   ├── __init__.py             # Package marker
│   ├── preprocess.py           # Text normalisation (fuzzy spelling, typo fixes)
│   ├── extract_dates.py        # Deadline parsing (relative dates, times, anchors)
│   ├── ner.py                  # Named Entity Recognition (emails, people, locations)
│   ├── classify.py             # Rule-based task categorisation (keyword voting)
│   ├── postprocess.py          # Output formatting (deadline display)
│   ├── ingest.py               # PDF-to-text, OCR image-to-text, task candidate extraction
│   └── storage.py              # SQLite CRUD layer
├── data/
│   ├── samples.csv             # Example task sentences
│   └── tasks.db                # SQLite database (auto-created)
├── requirements.txt            # Python dependencies
├── test_ocr.py                 # Quick OCR smoke test
├── smart_todo.db               # Main SQLite database (auto-created)
└── README.md                   # This file
```

---

## Installation

### Prerequisites

- **Python 3.9+**
- **Tesseract OCR** (for image text extraction)  
  - Windows: download installer from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki)  
  - macOS: `brew install tesseract`  
  - Ubuntu/Debian: `sudo apt install tesseract-ocr`

### Setup

```bash
# 1. Clone or download the project
cd smart_todo_beautiful_ui

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Download the spaCy model (not required but useful for future NER enhancements)
# python -m spacy download en_core_web_sm
```

---

## Usage

```bash
# Run the Streamlit app
streamlit run app/app.py
```

The app opens in your browser at `http://localhost:8501`.

### Quick Tour

| Tab | What it does |
|-----|-------------|
| **➕ Add Tasks** | Type or paste tasks, upload images (OCR) or PDFs, review NLP analysis, save tasks |
| **📋 Task Board** | View, filter, edit, and delete saved tasks |
| **📈 Analytics** | Category distribution charts, source breakdown, quick metrics |
| **⚙️ Settings** | Notification preferences, sound options, appearance toggles |

---

## NLP Pipeline

```
Raw Input → Normalise (typo fix + fuzzy match) → Extract Deadline → Extract Entities → Classify Category → Save
```

1. **Preprocessing** (`preprocess.py`): Regex-based typo correction, then fuzzy matching tokens against canonical day/month names using `rapidfuzz`.
2. **Date Extraction** (`extract_dates.py`): Parses relative dates (today, tomorrow, next Friday), explicit dates (dd/mm/yyyy), and time expressions (3pm, noon, morning). Uses anchor words (deadline, meeting) to resolve ambiguity.
3. **NER** (`ner.py`): Regex-based extraction of emails, times, people (Dr/Prof titles, "with Name"), projects, and locations.
4. **Classification** (`classify.py`): Keyword-voting across 8 categories (Work, Study, Personal, Project, Errands, Health, Finance, Shopping).
5. **Postprocessing** (`postprocess.py`): Formats deadlines for display.

---

## Configuration

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `SMART_TODO_DB` | `./smart_todo.db` | Path to the SQLite database file |

The default timezone is `Australia/Sydney` (configurable in `core/extract_dates.py`).

---

## License

This project was developed as part of the **Applied Natural Language Processing (AT2)** assessment.
