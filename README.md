# Smart To-Do List & Task Categorizer

> An NLP-powered productivity app that turns plain-English sentences into structured, categorised, deadline-aware tasks — with support for typed input, OCR from images, and PDF ingestion.

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.36%2B-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![NLP](https://img.shields.io/badge/NLP-Rule--Based%20Pipeline-green)](https://github.com/VastavBhagat/Smart-To-Do-List-Task-Categorizer-NLP-App)
[![License](https://img.shields.io/badge/License-Academic-lightgrey)](LICENSE)

---

## What It Does

You type (or paste, or upload) any natural-language task description:

```
"Email Priya the updated report by Friday 5pm"
```

The app automatically extracts:

| Field | Extracted Value |
|-------|----------------|
| **Deadline** | 2026-05-30 17:00 |
| **Category** | Work |
| **Entities** | Person: Priya |
| **Source** | typed |

No tags. No dropdowns. Just plain English.

---

## Features

### Input Methods
| Method | Description |
|--------|-------------|
| **Type / Paste** | Single-line or bulk multi-line task entry |
| **Image OCR** | Upload a photo or screenshot — Tesseract extracts the text |
| **PDF Ingestion** | Upload a PDF — the app filters task-like sentences and suggests entries |

### NLP Pipeline
- **Preprocessing** — fuzzy-matches typos against canonical day/month names (`rapidfuzz`)
- **Deadline Extraction** — parses relative dates (*tomorrow*, *next Monday*), explicit dates (*15/06*), and time anchors (*3pm*, *noon*, *morning*)
- **Named Entity Recognition** — extracts emails, people (titles like Dr/Prof, "with Name"), projects, locations, and times via regex
- **Classification** — keyword-voting across **8 categories**: Work, Study, Personal, Project, Errands, Health, Finance, Shopping

### Task Management
- **Task Board** — view, filter by category, toggle deadline-only view, mark tasks Done / Undo
- **Inline editor** — edit text, category, and deadline directly on the board
- **Auto-cleanup** — incomplete tasks past their deadline are automatically removed
- **Completion tracking** — mark tasks done; analytics show real completion rate

### Analytics
- Category distribution bar chart
- Completed vs Pending breakdown
- Input source breakdown (typed / OCR / PDF)
- Live metrics: Total, Completed, With Deadlines, Completion Rate

### Reminders & Notifications
- In-app toast notifications
- Synthesised audio chimes (Chime / Bell / Ping, adjustable volume)
- Browser push notifications (with user permission)
- Configurable pre-alert offset (10 min → 2 days)

### Appearance
- **Light / Dark theme** — persisted across sessions
- Responsive card-based layout

---

## Project Structure

```
smart_todo_beautiful_ui/
│
├── app/
│   └── app.py                  # Streamlit UI — all tabs, forms, board, analytics, settings
│
├── core/
│   ├── __init__.py
│   ├── preprocess.py           # Text normalisation (typo fix + fuzzy token matching)
│   ├── extract_dates.py        # Deadline parsing (relative, explicit, anchor-based)
│   ├── ner.py                  # Named Entity Recognition (regex-based)
│   ├── classify.py             # Keyword-voting classifier (8 categories)
│   ├── postprocess.py          # Deadline formatting for display
│   ├── ingest.py               # PDF text extraction + OCR via Tesseract
│   └── storage.py              # SQLite CRUD + schema migrations
│
├── data/
│   └── samples.csv             # Example task sentences for demo/testing
│
├── test_ocr.py                 # Standalone Tesseract smoke test
├── requirements.txt            # Python dependencies
└── README.md
```

---

## NLP Pipeline

```
Raw Input
    │
    ▼
┌──────────────────────────────┐
│  Preprocessing (preprocess)  │  Typo correction, fuzzy token canonicalisation
└──────────────────────────────┘
    │
    ▼
┌──────────────────────────────┐
│  Deadline Extraction         │  Relative dates · explicit dates · time anchors
│  (extract_dates)             │  e.g. "by Friday 5pm" → 2026-05-30 17:00
└──────────────────────────────┘
    │
    ▼
┌──────────────────────────────┐
│  Named Entity Recognition    │  Emails · People · Projects · Locations · Times
│  (ner)                       │
└──────────────────────────────┘
    │
    ▼
┌──────────────────────────────┐
│  Classification (classify)   │  Keyword voting → one of 8 categories
└──────────────────────────────┘
    │
    ▼
┌──────────────────────────────┐
│  Storage (storage)           │  SQLite · auto-migration · CRUD
└──────────────────────────────┘
```

---

## Installation

### Prerequisites

- **Python 3.9+**
- **Tesseract OCR** *(only required for the image OCR feature)*
  - **Windows:** Download from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki)
  - **macOS:** `brew install tesseract`
  - **Ubuntu/Debian:** `sudo apt install tesseract-ocr`

### Setup

```bash
# 1. Clone the repository
git clone https://github.com/VastavBhagat/Smart-To-Do-List-Task-Categorizer-NLP-App.git
cd Smart-To-Do-List-Task-Categorizer-NLP-App

# 2. Create and activate a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

### Run

```bash
streamlit run app/app.py
```

Opens at **http://localhost:8501**

---

## Usage Guide

### Adding a Task

1. Go to the **➕ Add Tasks** tab
2. Type a natural-language description, e.g.:
   - `"Submit assignment by Monday 11pm"`
   - `"Call dentist tomorrow morning"`
   - `"Buy groceries this weekend"`
3. Click **✨ Analyze Task** — the NLP pipeline extracts the deadline, category, and entities
4. Review or adjust the results, then click **💾 Save Task**

### Bulk Import

Paste multiple lines into the text area and click **🧠 Analyze All Lines**. Select which lines to import and click **📥 Import selected**.

### OCR from Image

Upload a PNG/JPG in the **🖼️ Upload Image** panel → **🔍 Extract Text from Image** → **🧠 Analyze OCR lines** → select and import.

### PDF Ingestion

Upload a PDF in the **📄 Upload Document** panel → **🔍 Analyze PDF** → review suggested tasks → import selected.

### Task Board

- Use **✅ Done** to mark a task complete (strikethrough + green border)
- Use **↩️ Undo** to revert a completion
- Toggle **Show completed tasks** to see or hide done items
- Click **Edit** to open the inline editor

---

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `SMART_TODO_DB` | `./smart_todo.db` | Path to the SQLite database |

**Timezone** is set in `core/extract_dates.py` (default: `Australia/Sydney`). Change `USER_TZ` to your local timezone string, e.g. `"America/New_York"`.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| UI | [Streamlit](https://streamlit.io/) |
| NLP — Fuzzy Matching | [rapidfuzz](https://github.com/maxbachmann/RapidFuzz) |
| NLP — Date Parsing | [python-dateutil](https://dateutil.readthedocs.io/) + custom regex |
| OCR | [Tesseract](https://github.com/tesseract-ocr/tesseract) via [pytesseract](https://github.com/madmaze/pytesseract) |
| PDF Extraction | [PyMuPDF](https://pymupdf.readthedocs.io/) + [pdfminer.six](https://pdfminersix.readthedocs.io/) |
| Storage | SQLite (via Python `sqlite3`) |
| Data | [pandas](https://pandas.pydata.org/) |

---

## Academic Context

This project was developed as part of the **Applied Natural Language Processing (AT2)** assessment. The NLP pipeline is intentionally rule-based to demonstrate foundational NLP concepts — tokenisation, pattern matching, entity extraction, and classification — without reliance on large pre-trained models.

---

## Author

**Vastav Bhagat**  
[github.com/VastavBhagat](https://github.com/VastavBhagat)
