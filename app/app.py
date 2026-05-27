# app/app.py
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import logging
from datetime import datetime, time, date

import streamlit as st
import pandas as pd
from dateutil import tz as _tz

from core.preprocess import normalize
from core.extract_dates import parse_deadline, USER_TZ
from core.ner import extract_entities
from core.classify import classify, ORDER
from core.postprocess import fmt_deadline
from core.ingest import ocr_image_bytes, pdf_to_text, extract_task_candidates_from_pdf_text
from core.storage import insert_task, list_tasks, update_task, delete_task, complete_task
from core.storage import init_db

logger = logging.getLogger(__name__)


#  Helpers 

def _as_grouped_entities(ents):
    """Accept list/dict shapes and return a grouped dict-of-lists."""
    if isinstance(ents, dict):
        return ents
    grouped = {}
    if isinstance(ents, list):
        for e in ents:
            if isinstance(e, dict):
                label = e.get("label") or e.get("type") or "OTHER"
                text = e.get("text") or e.get("value") or ""
            else:
                label, text = "OTHER", str(e)
            if text:
                grouped.setdefault(str(label).title(), []).append(str(text))
    return grouped


def _split_bulk_lines(raw: str):
    """Split a pasted block into individual task lines. Removes bullets/blank; caps at 100."""
    out = []
    for line in (raw or "").splitlines():
        t = line.strip()
        if not t:
            continue
        t = t.lstrip("-•*+> \t")
        if t:
            out.append(t)
    return out[:100]


def _make_suggestions(lines, source_tag="typed"):
    """Analyze multiple lines → suggestions dicts (shared by OCR/PDF/Bulk)."""
    suggestions = []
    for i, line in enumerate(lines):
        t = normalize(line)
        dl, _, _ = parse_deadline(t)
        ents = extract_entities(t)
        cat, _, _ = classify(t)
        suggestions.append({
            "idx": i,
            "text": t,
            "category": cat,
            "deadline": fmt_deadline(dl) if dl else "",
            "entities": ents,
            "source": source_tag
        })
    return suggestions


def _to_dt(deadline_str: str):
    """Parse 'YYYY-MM-DD HH:MM' → datetime or None."""
    if not deadline_str:
        return None
    try:
        return datetime.strptime(deadline_str, "%Y-%m-%d %H:%M")
    except Exception:
        return None


def _beep_wav_bytes(freq=880, ms=350, volume=0.7, sr=44100):
    """Generate a tiny WAV beep (used for reminders)."""
    import io, math, struct, wave
    frames = int(sr * (ms/1000.0))
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        for i in range(frames):
            val = int(volume * 32767 * math.sin(2*math.pi*freq*i/sr))
            wf.writeframesraw(struct.pack('<h', val))
    return buf.getvalue()


def _seconds_for_choice(choice: str) -> int:
    mapping = {
        "10 minutes": 10 * 60,
        "30 minutes": 30 * 60,
        "1 hour": 60 * 60,
        "2 hours": 2 * 60 * 60,
        "1 day": 24 * 60 * 60,
        "2 days": 48 * 60 * 60,
    }
    return mapping.get(choice, 30 * 60) 

# app/app.py
init_db()  # DB and 'tasks' table exist before any reads/writes


def sweep_expired_tasks():
    """Remove incomplete tasks whose deadlines have already passed."""
    now = datetime.now(_tz.gettz(USER_TZ))
    removed = 0
    rows = list_tasks()
    # list_tasks() returns: id,text,category,deadline,entities,source,created_at,completed
    for r in rows:
        task_id, deadline_str, is_completed = int(r[0]), r[3], int(r[7] or 0)
        if is_completed:
            continue
        deadline_dt = _to_dt(deadline_str)
        if deadline_dt is None:
            continue
        # Make the stored deadline timezone-aware for correct comparison
        if deadline_dt.tzinfo is None:
            deadline_dt = deadline_dt.replace(tzinfo=_tz.gettz(USER_TZ))
        if deadline_dt < now:
            try:
                delete_task(task_id)
                removed += 1
            except Exception as exc:
                logger.warning("Failed to delete expired task %s: %s", task_id, exc)
    return removed


def check_and_fire_reminders(settings: dict):
    now = datetime.now()
    pre_offset = _seconds_for_choice(settings.get("reminder_choice", "30 minutes"))

    if "pre_reminded_ids" not in st.session_state:
        st.session_state["pre_reminded_ids"] = set()
    if "reminded_ids" not in st.session_state:
        st.session_state["reminded_ids"] = set()

    rows = list_tasks()

    pre_due = []
    due_now = []

    for r in rows:
        tid, text, deadline_str, is_completed = int(r[0]), r[1], r[3], int(r[7] or 0)
        if is_completed:
            continue
        dt = _to_dt(deadline_str)
        if not dt:
            continue
        delta = (dt - now).total_seconds()

        # pre-alert window
        if settings.get("enable_pre_alert", True):
            pre_delta = delta - pre_offset  # time until (deadline - offset)
            if -30 <= pre_delta <= 60 and tid not in st.session_state["pre_reminded_ids"]:
                pre_due.append((tid, text, dt))

        # due-now window
        if -30 <= delta <= 60 and tid not in st.session_state["reminded_ids"]:
            due_now.append((tid, text, dt))

    def _notify(msg: str):
        st.toast(msg, icon="⏰")
        if settings.get("play_sound", True):
            freq = {"Chime": 880, "Bell": 660, "Ping": 1000}.get(settings.get("sound_kind", "Chime"), 880)
            vol = settings.get("sound_volume", 70) / 100.0
            st.audio(_beep_wav_bytes(freq=freq, volume=vol), format="audio/wav")

    # Fire pre-alerts
    for tid, text, dt in pre_due:
        st.session_state["pre_reminded_ids"].add(tid)
        _notify(f"⏳ Upcoming: {text} at {dt.strftime('%Y-%m-%d %H:%M')}")
        # Browser notification
        st.markdown(
            f"""
<script>
  (function() {{
    try {{
      if (!("Notification" in window)) return;
      if (Notification.permission === "granted") {{
        new Notification("Task reminder", {{ body: {json.dumps(text)} }});
      }} else if (Notification.permission !== "denied") {{
        Notification.requestPermission().then(function(p){{
          if(p==="granted") new Notification("Task reminder", {{ body: {json.dumps(text)} }});
        }});
      }}
    }} catch(e) {{}}
  }})();
</script>
""",
            unsafe_allow_html=True,
        )

    # Fire due-now alerts
    for tid, text, dt in due_now:
        st.session_state["reminded_ids"].add(tid)
        _notify(f"⏰ Due now: {text}")
        st.markdown(
            f"""
<script>
  (function() {{
    try {{
      if (!("Notification" in window)) return;
      if (Notification.permission === "granted") {{
        new Notification("Task due now", {{ body: {json.dumps(text)} }});
      }} else if (Notification.permission !== "denied") {{
        Notification.requestPermission().then(function(p){{
          if(p==="granted") new Notification("Task due now", {{ body: {json.dumps(text)} }});
        }});
      }}
    }} catch(e) {{}}
  }})();
</script>
""",
            unsafe_allow_html=True,
        )


#  Page & CSS
st.set_page_config(page_title="Smart To-Do", layout="wide", page_icon="")

# Read persisted theme before injecting CSS so the right variables are used on re-run
_theme = st.session_state.get("settings", {}).get("theme", "Light")

# Light auto-refresh so reminders can fire while the app is open
st.markdown("<meta http-equiv='refresh' content='60'>", unsafe_allow_html=True)

_dark_vars = """
  --bg:#0F172A; --card:#1E293B; --text:#F1F5F9; --muted:#94A3B8; --border:#334155;
  --upload-bg:#1E293B; --upload-hover-bg:#1e2d45; --upload-hover-border:#60a5fa;
""" if _theme == "Dark" else """
  --bg:#F8FAFC; --card:#FFFFFF; --text:#1E293B; --muted:#64748B; --border:#E2E8F0;
  --upload-bg:#F8FAFC; --upload-hover-bg:#F0F4FF; --upload-hover-border:#7aa2ff;
"""

st.markdown(f"""
<style>
:root {{
  --primary:#6366F1; --success:#10B981; --warning:#F59E0B; --error:#EF4444;
  {_dark_vars}
}}
* {{ font-family:'Inter','SF Pro Display',-apple-system,BlinkMacSystemFont,sans-serif; color:var(--text); }}
.stApp {{ background:var(--bg); }}
.main .block-container {{ padding-top: 1.5rem; max-width:1200px; }}

/* Header band */
.header-band-wrap {{ display:flex; justify-content:center; margin-bottom:14px; }}
.header-band {{
  background:linear-gradient(90deg,#2b6cb0,#60a5fa);
  color:#fff; border-radius:14px; padding:22px 28px 18px 28px;
  box-shadow:0 10px 30px rgba(2,8,23,.08); width:100%; max-width:980px; text-align:center;
}}
.header-title {{ font-size:32px; font-weight:800; margin:0 0 6px 0; color:#fff; }}
.header-sub {{ margin:0; font-size:15px; color:#e7f0ff; }}

/* Cards */
.input-card{{background:var(--card); border:1px solid var(--border); border-radius:12px; padding:20px; margin:12px 0 8px;}}
.task-card{{background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px; margin:8px 0;
           box-shadow:0 1px 3px rgba(0,0,0,.05); transition:all .2s ease; border-left:4px solid var(--primary);}}
.task-card:hover{{box-shadow:0 4px 12px rgba(0,0,0,.08); transform:translateY(-1px);}}
.task-card-done{{opacity:0.55; border-left-color:var(--success) !important;}}
.task-card-done strong{{text-decoration:line-through; color:var(--muted) !important;}}

.upload-area{{border:2px dashed #CBD5E1; border-radius:12px; padding:18px 14px;
              background:var(--upload-bg); margin:12px 0; transition:all .2s;}}
.upload-area:hover{{border-color:var(--upload-hover-border); background:var(--upload-hover-bg);}}

/* Badges */
.badge{{display:inline-block; padding:4px 12px; border-radius:20px; font-size:12px; font-weight:600; margin:2px 6px 2px 0;}}
.badge-work{{background:#EEF2FF; color:#6366F1;}}
.badge-study{{background:#F0FDF4; color:#10B981;}}
.badge-personal{{background:#FFFBEB; color:#F59E0B;}}
.badge-health{{background:#FEF2F2; color:#EF4444;}}

.stButton>button {{ border-radius:10px; font-weight:600; padding:10px 14px; }}
.input-card .stTextArea textarea {{ min-height:120px; }}

/* Settings titles */
.settings-title {{ font-size: 28px; font-weight: 800; margin: 0 0 .75rem 0; }}
.settings-h3    {{ font-size: 18px; font-weight: 700; margin: .25rem 0 1rem 0; }}
</style>
""", unsafe_allow_html=True)

# Header 

st.markdown("""
<div class="header-band-wrap">
  <div class="header-band">
    <div class="header-title">Smart To-Do List & Task Categorizer</div>
    <p class="header-sub">Turn natural-language tasks into structured, organised to-dos with AI-powered categorisation</p>
  </div>
</div>
""", unsafe_allow_html=True)

#  Tabs 

tab_input, tab_board, tab_analytics, tab_settings = st.tabs(
    ["➕ Add Tasks", "📋 Task Board", "📈 Analytics", "⚙️ Settings"]
)

# Clean-up expired tasks & fire reminders
_removed = sweep_expired_tasks()
if _removed:
    st.info(f"🧹 Auto-removed {_removed} past-due task(s).")

settings = st.session_state.get("settings", {})
check_and_fire_reminders(settings)

# INPUT TAB 

with tab_input:
    col_left, col_right = st.columns([1.35, 1])

    # LEFT: Type / Analyze 
    with col_left:
        st.subheader("✏️ Type or Paste Task")
        st.markdown('<div class="input-card">', unsafe_allow_html=True)

        st.text_area(
            "Task description",
            key="task_text",
            placeholder="e.g., Team meeting tomorrow at 2pm about project launch\nPaste multiple lines to analyse them all.",
            height=130,
            label_visibility="collapsed",
        )

        c_spacer, c_btn = st.columns([5, 1])
        with c_btn:
            if st.button("✨ Analyze Task", type="primary", use_container_width=True, key="btn_analyze_single"):
                raw = (st.session_state.get("task_text") or "").strip()
                if not raw:
                    st.error("Please enter a task description")
                else:
                    t = normalize(raw)
                    if not t:
                        st.error("Please enter a task description")
                    else:
                        with st.spinner("Analyzing your task..."):
                            dl, _, _ = parse_deadline(t)
                            ents = extract_entities(t)
                            cat, _, _ = classify(t)
                            st.session_state["suggest"] = {
                                "text": t,
                                "deadline": fmt_deadline(dl) if dl else "",
                                "category": cat,
                                "entities": _as_grouped_entities(ents),
                            }
                        st.rerun()

        st.markdown("</div>", unsafe_allow_html=True)

        # Bulk analysis
        col_a, col_b, col_c = st.columns([1, 3, 1])
        with col_b:
            if st.button("🧠 Analyze All Lines", use_container_width=True, key="btn_analyze_bulk"):
                raw_block = (st.session_state.get("task_text") or "").strip()
                lines = _split_bulk_lines(raw_block)
                if not lines:
                    st.warning("Please paste multiple lines to analyze.")
                else:
                    with st.spinner(f"Analyzing {len(lines)} lines..."):
                        st.session_state["bulk_suggestions"] = _make_suggestions(lines, "typed-bulk")

        # Bulk suggestions
        if st.session_state.get("bulk_suggestions"):
            st.markdown("### 🧾 Suggestions for Each Line")
            selected_bulk = []
            for s in st.session_state["bulk_suggestions"]:
                with st.container():
                    cols = st.columns([0.06, 0.62, 0.14, 0.18])
                    with cols[0]:
                        if st.checkbox("", key=f"pick_bulk_{s['idx']}"):
                            selected_bulk.append(s)
                    with cols[1]:
                        st.write(f"**{s['text']}**")
                    with cols[2]:
                        st.caption(s["deadline"] or "—")
                    with cols[3]:
                        ent_str = ", ".join([f"{k}: {', '.join(v)}" for k, v in s["entities"].items() if v]) if s["entities"] else "—"
                        st.caption(ent_str)

            if selected_bulk:
                if st.button("📥 Import selected lines as tasks", use_container_width=True, key="btn_import_bulk"):
                    ok, errors = 0, 0
                    for s in selected_bulk:
                        try:
                            ents_str = json.dumps(s["entities"], ensure_ascii=False)
                            insert_task(s["text"], s["category"], s["deadline"], ents_str, source="typed-bulk")
                            ok += 1
                        except Exception as exc:
                            errors += 1
                            logger.warning("Failed to import bulk task: %s", exc)
                    st.success(f"Imported {ok} task(s) from pasted lines")
                    if errors:
                        st.warning(f"⚠️ {errors} task(s) failed to import.")

        # Single suggestion review
        if st.session_state.get("suggest"):
            s = st.session_state["suggest"]
            st.subheader("📝 Review & Save")
            st.markdown('<div class="input-card">', unsafe_allow_html=True)

            st.markdown(f"**Task:** {s['text']}")
            col_rev1, col_rev2 = st.columns(2)
            with col_rev1:
                new_cat = st.selectbox(
                    "Category", ORDER,
                    index=ORDER.index(s["category"]) if s["category"] in ORDER else 0,
                    key="sel_category",
                )
                new_deadline = st.text_input(
                    "Deadline", value=s["deadline"],
                    placeholder="YYYY-MM-DD HH:MM or natural language",
                    key="txt_deadline",
                )

            with col_rev2:
                st.markdown("**Extracted Entities:**")
                grouped = _as_grouped_entities(s.get("entities"))
                if grouped:
                    entity_text = " • ".join([f"{k.title()}: {', '.join(v)}" for k, v in grouped.items() if v])
                    if entity_text:
                        st.caption(f"🔑 {entity_text}")
                    with st.expander("Advanced: Edit Entities JSON"):
                        ents_str = st.text_area(
                            "Entities (JSON)",
                            value=json.dumps(grouped, ensure_ascii=False, indent=2),
                            height=120,
                            key="txt_entities_json",
                        )
                else:
                    st.caption("No entities detected")
                    ents_str = "{}"

            col_save1, col_save2, _ = st.columns([1, 1, 2])
            with col_save1:
                if st.button("💾 Save Task", use_container_width=True, key="btn_save_single"):
                    try:
                        json.loads(ents_str)  # validate JSON
                        insert_task(s["text"], new_cat, new_deadline, ents_str, source="typed")
                        st.success("✅ Task saved successfully!")
                        del st.session_state["suggest"]
                        st.rerun()
                    except Exception as e:
                        st.error(f"❌ Entities must be valid JSON. {e}")
            with col_save2:
                if st.button("🔄 Re-analyze", use_container_width=True, key="btn_reanalyze_single"):
                    del st.session_state["suggest"]
                    st.rerun()

            st.markdown("</div>", unsafe_allow_html=True)

    # RIGHT: Uploads (OCR & PDF) 
    with col_right:
        # Image OCR
        st.subheader("🖼️ Upload Image (OCR)")
        st.markdown('<div class="upload-area">', unsafe_allow_html=True)
        imgf = st.file_uploader("Choose image file", type=["png","jpg","jpeg"], key="up_img", label_visibility="collapsed")
        if imgf is not None:
            if st.button("🔍 Extract Text from Image", use_container_width=True, key="btn_img_ocr"):
                with st.spinner("Processing image with OCR..."):
                    try:
                        text_img = ocr_image_bytes(imgf.read())
                        st.session_state["ocr_text"] = text_img
                        st.success("✅ Text extracted from image!")
                    except Exception as e:
                        st.error(f"❌ OCR failed: {e}")

        if st.session_state.get("ocr_text"):
            with st.expander("🧾 OCR: Extracted Text from Image", expanded=True):
                st.text_area("OCR text", st.session_state["ocr_text"], height=160, label_visibility="collapsed")
                if st.button("🧠 Analyze OCR lines", use_container_width=True, key="btn_analyze_ocr_lines"):
                    lines = _split_bulk_lines(st.session_state["ocr_text"])
                    st.session_state["ocr_suggestions"] = _make_suggestions(lines, "ocr")

        if st.session_state.get("ocr_suggestions"):
            st.markdown("### 🧠 Suggested Tasks from OCR")
            selected_ocr = []
            for s in st.session_state["ocr_suggestions"]:
                with st.container():
                    cols = st.columns([0.06, 0.62, 0.14, 0.18])
                    with cols[0]:
                        if st.checkbox("", key=f"pick_ocr_{s['idx']}"):
                            selected_ocr.append(s)
                    with cols[1]:
                        st.write(f"**{s['text']}**")
                    with cols[2]:
                        st.caption(s["deadline"] or "—")
                    with cols[3]:
                        ent_str = ", ".join([f"{k}: {', '.join(v)}" for k, v in s["entities"].items() if v]) if s["entities"] else "—"
                        st.caption(ent_str)

            if selected_ocr:
                if st.button("📥 Import selected from OCR", use_container_width=True, key="btn_import_ocr"):
                    ok, errors = 0, 0
                    for s in selected_ocr:
                        try:
                            ents_str = json.dumps(s["entities"], ensure_ascii=False)
                            insert_task(s["text"], s["category"], s["deadline"], ents_str, source="ocr")
                            ok += 1
                        except Exception as exc:
                            errors += 1
                            logger.warning("Failed to import OCR task: %s", exc)
                    st.success(f"Imported {ok} task(s) from OCR")
                    if errors:
                        st.warning(f"⚠️ {errors} task(s) failed to import.")
        st.markdown("</div>", unsafe_allow_html=True)

        # PDF ingestion - candidate suggestions
        st.subheader("📄 Upload Document (PDF)")
        st.markdown('<div class="upload-area">', unsafe_allow_html=True)
        pdff = st.file_uploader("Choose PDF file", type=["pdf"], key="up_pdf", label_visibility="collapsed")
        if pdff is not None:
            if st.button("🔍 Analyze PDF", use_container_width=True, key="btn_pdf_analyze"):
                with st.spinner("Extracting and analyzing PDF..."):
                    try:
                        raw_text = pdf_to_text(pdff.read())
                        if not raw_text.strip():
                            st.error("Could not read any text from this PDF (it may be scanned; OCR not enabled here).")
                        else:
                            st.session_state["pdf_raw_text"] = raw_text
                            st.session_state["pdf_candidates"] = extract_task_candidates_from_pdf_text(raw_text)
                            st.success(f"Found {len(st.session_state['pdf_candidates'])} candidate lines.")
                    except Exception as e:
                        st.error(f"PDF analysis failed: {e}")

        if st.session_state.get("pdf_raw_text"):
            with st.expander("📜 PDF Text Preview", expanded=False):
                st.text_area("Raw text", st.session_state["pdf_raw_text"][:4000],
                            height=220, label_visibility="collapsed")

        if st.session_state.get("pdf_candidates"):
            st.markdown("### 🧠 Suggested Tasks from PDF")
            pdf_suggestions = _make_suggestions(st.session_state["pdf_candidates"], "pdf")
            selected_pdf = []
            for s in pdf_suggestions:
                with st.container():
                    cols = st.columns([0.06, 0.62, 0.14, 0.18])
                    with cols[0]:
                        if st.checkbox("", key=f"pick_pdf_{s['idx']}"):
                            selected_pdf.append(s)
                    with cols[1]:
                        st.write(f"**{s['text']}**")
                    with cols[2]:
                        st.caption(s["deadline"] or "—")
                    with cols[3]:
                        ent_str = ", ".join([f"{k}: {', '.join(v)}" for k, v in s["entities"].items() if v]) if s["entities"] else "—"
                        st.caption(ent_str)

            if selected_pdf:
                if st.button("📥 Import selected as tasks", use_container_width=True, key="btn_import_pdf"):
                    ok, errors = 0, 0
                    for s in selected_pdf:
                        try:
                            ents_str = json.dumps(s["entities"], ensure_ascii=False)
                            insert_task(s["text"], s["category"], s["deadline"], ents_str, source="pdf")
                            ok += 1
                        except Exception as exc:
                            errors += 1
                            logger.warning("Failed to import PDF task: %s", exc)
                    st.success(f"Imported {ok} task(s) from PDF")
                    if errors:
                        st.warning(f"⚠️ {errors} task(s) failed to import.")
        st.markdown("</div>", unsafe_allow_html=True)


# BOARD TAB 

with tab_board:
    st.subheader("📋 Task Board")

    col_f1, col_f2, col_f3, col_f4 = st.columns([1, 1, 1, 1])
    with col_f1:
        filt_cat = st.multiselect("Filter by category", ORDER, placeholder="All categories")
    with col_f2:
        due_only = st.checkbox("Show only tasks with deadlines")
    with col_f3:
        show_done = st.checkbox("Show completed tasks", value=False)
    with col_f4:
        show_stats = st.checkbox("Show quick stats", value=True)

    rows = list_tasks()
    if rows:
        df = pd.DataFrame(rows, columns=["id","text","category","deadline","entities","source","created_at","completed"])
        dff = df.copy()
        if filt_cat:
            dff = dff[dff["category"].isin(filt_cat)]
        if due_only:
            dff = dff[dff["deadline"].str.len() > 0]
        if not show_done:
            dff = dff[dff["completed"] == 0]

        if show_stats:
            c1, c2, c3, c4 = st.columns(4)
            with c1: st.metric("Total Tasks", len(dff))
            with c2: st.metric("With Deadlines", (dff["deadline"].str.len() > 0).sum())
            with c3: st.metric("Categories", dff["category"].nunique() if len(dff) else 0)
            with c4:
                if len(dff):
                    recent = pd.to_datetime(dff["created_at"]).max()
                    st.metric("Most Recent", pd.to_datetime(recent).strftime("%b %d"))
                else:
                    st.metric("Most Recent", "-")

        st.markdown("---")
        st.subheader("Your Tasks")

        for _, task in dff.iterrows():
            is_done = int(task.get("completed", 0)) == 1
            card_cls = "task-card task-card-done" if is_done else "task-card"
            with st.container():
                st.markdown(f'<div class="{card_cls}">', unsafe_allow_html=True)

                left, right = st.columns([3, 1])
                with left:
                    st.markdown(f"**{task['text']}**")
                    a, b, c = st.columns([1, 1, 2])
                    with a:
                        badge = (f"badge-{task['category'].lower()}"
                                 if task["category"].lower() in ["work","study","personal","health"] else "badge-work")
                        st.markdown(f'<span class="badge {badge}">{task["category"]}</span>', unsafe_allow_html=True)
                    with b:
                        if task["deadline"]:
                            st.caption(f"⏰ {task['deadline']}")
                    with c:
                        if task["entities"]:
                            try:
                                entities = json.loads(task["entities"])
                                entity_text = " • ".join([f"{k.title()}: {', '.join(v)}" for k, v in entities.items() if v])
                                if entity_text:
                                    st.caption(f"🔑 {entity_text}")
                            except Exception:
                                pass

                with right:
                    st.caption(f"Added: {task['created_at'][:10]}")
                    if is_done:
                        if st.button("↩️ Undo", key=f"undo_{task['id']}", use_container_width=True):
                            complete_task(int(task["id"]), completed=False)
                            st.rerun()
                    else:
                        if st.button("✅ Done", key=f"done_{task['id']}", use_container_width=True):
                            complete_task(int(task["id"]), completed=True)
                            st.rerun()
                    if st.button("Edit", key=f"edit_{task['id']}", use_container_width=True):
                        st.session_state["editing_task_id"] = task["id"]

                # Inline editor (only when this card is selected)
                is_editing = st.session_state.get("editing_task_id") == task["id"]
                if is_editing:
                    st.markdown(
                        '<div style="border:1px solid var(--border);background:#fafbff;padding:14px;border-radius:10px;margin-top:10px;">',
                        unsafe_allow_html=True,
                    )

                    _text = st.text_area(
                        "Text",
                        value=task["text"],
                        key=f"edit_text_{task['id']}",
                        height=90,
                    )
                    _cat = st.selectbox(
                        "Category",
                        ORDER,
                        index=ORDER.index(task["category"]) if task["category"] in ORDER else 0,
                        key=f"edit_cat_{task['id']}",
                    )

                    # --- Deadline: date + time widgets + freeform box ---
                    cdt, ctm = st.columns(2)
                    _prefill_date, _prefill_time = None, None
                    try:
                        if task["deadline"]:
                            dt = datetime.strptime(task["deadline"], "%Y-%m-%d %H:%M")
                            _prefill_date, _prefill_time = dt.date(), dt.time()
                    except Exception:
                        pass

                    with cdt:
                        _date = st.date_input("Date", value=_prefill_date, key=f"edit_date_{task['id']}")
                    with ctm:
                        _time = st.time_input("Time", value=_prefill_time, key=f"edit_time_{task['id']}")

                    st.caption("Or type a natural language time below (optional):")
                    _deadline_free = st.text_input(
                        "Deadline (natural language, e.g., 'tomorrow 3pm')",
                        value="",
                        key=f"edit_deadline_free_{task['id']}",
                        label_visibility="collapsed",
                    )

                    # Entities JSON editor
                    _ents_default = task["entities"] or "{}"
                    _ents_str = st.text_area(
                        "Entities (JSON)",
                        value=_ents_default,
                        key=f"edit_ents_{task['id']}",
                        height=110,
                    )

                    c1, c2, c3 = st.columns([1, 1, 1])

                    with c1:
                        if st.button("💾 Save", key=f"save_{task['id']}", use_container_width=True):
                            # Combine date & time if provided
                            new_deadline = task["deadline"] or ""
                            if _date and _time:
                                new_deadline = f"{_date.isoformat()} {_time.strftime('%H:%M')}"
                            # Otherwise, parse free text if present
                            if not (_date and _time) and _deadline_free.strip():
                                dl, _, _ = parse_deadline(f"{_text} { _deadline_free.strip() }")
                                if dl:
                                    new_deadline = fmt_deadline(dl)

                            # validate entities JSON
                            try:
                                json.loads(_ents_str)
                            except Exception as e:
                                st.error(f"Entities must be valid JSON. {e}")
                            else:
                                try:
                                    update_task(int(task["id"]), _text.strip(), _cat, new_deadline, _ents_str)
                                    st.success("Task updated.")
                                    st.session_state.pop("editing_task_id", None)
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Failed to update task: {e}")

                    with c2:
                        if st.button("🗑️ Delete", key=f"delete_{task['id']}", use_container_width=True):
                            try:
                                delete_task(int(task["id"]))
                                st.warning("Task deleted.")
                                st.session_state.pop("editing_task_id", None)
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to delete task: {e}")

                    with c3:
                        if st.button("✖️ Cancel", key=f"cancel_{task['id']}", use_container_width=True):
                            st.session_state.pop("editing_task_id", None)
                            st.rerun()

                    st.markdown("</div>", unsafe_allow_html=True)

                st.markdown("</div>", unsafe_allow_html=True)

        with st.expander("📊 Table View"):
            _tbl = dff[["text","category","deadline","source","created_at","completed"]].copy()
            _tbl["completed"] = _tbl["completed"].map({0: "No", 1: "✅ Yes"})
            st.dataframe(_tbl, use_container_width=True)
    else:
        st.info("🎯 No tasks yet. Add some tasks in the 'Add Tasks' tab to get started!")


#  ANALYTICS TAB 

with tab_analytics:
    st.subheader("📈 Analytics & Insights")
    rows = list_tasks()
    if rows:
        df = pd.DataFrame(rows, columns=["id","text","category","deadline","entities","source","created_at","completed"])
        total = len(df)
        done_count = int(df["completed"].sum())
        completion_rate = f"{done_count / total * 100:.0f}%" if total else "—"

        c1, c2, c3, c4 = st.columns(4)
        with c1: st.metric("Total Tasks", total)
        with c2: st.metric("Completed", done_count)
        with c3: st.metric("Tasks with Deadlines", (df["deadline"].str.len() > 0).sum())
        with c4: st.metric("Completion Rate", completion_rate)

        st.subheader("📊 Category Distribution")
        st.bar_chart(df["category"].value_counts())

        st.subheader("✅ Completed vs Pending")
        status_counts = df["completed"].map({0: "Pending", 1: "Completed"}).value_counts()
        st.bar_chart(status_counts)

        st.subheader("📥 Input Sources")
        src = df["source"].value_counts()
        st.bar_chart(src)
        st.dataframe(src, use_container_width=True)
    else:
        st.info("📊 Analytics will appear here once you add some tasks.")


#  SETTINGS TAB 

with tab_settings:
    st.markdown('<div class="settings-title">⚙️ Settings & Preferences</div>', unsafe_allow_html=True)

    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown('<div class="settings-h3">🔔 Notification Settings</div>', unsafe_allow_html=True)
        enable_desktop = st.checkbox("Enable desktop notifications", value=True)
        enable_email   = st.checkbox("Enable email reminders", value=False)

        reminder_choice = st.selectbox(
            "Default reminder time",
            ["10 minutes", "30 minutes", "1 hour", "2 hours", "1 day", "2 days"],
            index=1,  # 30 minutes
        )

        digest_hour = st.slider("Daily digest time", 0, 23, 9)

        # Pre-alert toggle
        enable_pre_alert = st.checkbox("Send a pre-alert before the deadline", value=True)

        play_sound = st.checkbox("Play a sound for reminders", value=True)
        sound_kind = st.selectbox("Sound", ["Chime", "Bell", "Ping"], index=0)
        volume     = st.slider("Sound volume", 0, 100, 70)

        if st.button("▶️ Test sound"):
            freq = {"Chime": 880, "Bell": 660, "Ping": 1000}[sound_kind]
            wav = _beep_wav_bytes(freq=freq, ms=350, volume=volume/100.0)
            st.audio(wav, format="audio/wav")

    with col_right:
        st.markdown('<div class="settings-h3">🎨 Appearance</div>', unsafe_allow_html=True)
        theme = st.selectbox("Theme", ["Light", "Dark", "Auto"])
        default_view = st.selectbox("Default view", ["Task Board", "Kanban", "List"])
        show_previews = st.checkbox("Show task previews", value=True)
        compact_mode  = st.checkbox("Compact mode", value=False)

    # Persist in session (used by reminders)
    st.session_state.setdefault("settings", {})
    st.session_state["settings"].update({
        "enable_desktop": enable_desktop,
        "enable_email": enable_email,
        "reminder_choice": reminder_choice,
        "digest_hour": digest_hour,
        "enable_pre_alert": enable_pre_alert,
        "play_sound": play_sound,
        "sound_kind": sound_kind,
        "sound_volume": volume,
        "theme": theme,
        "default_view": default_view,
        "show_previews": show_previews,
        "compact_mode": compact_mode,
    })

# Footer
st.markdown("---")
st.caption("Smart To-Do List & Task Categorizer • Built with Streamlit •")
