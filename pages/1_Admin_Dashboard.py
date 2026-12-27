"""
Admin dashboard - manage FAQs, review unanswered questions, view the
evaluation results. Visually separate from the student chatbot.

Password: environment variable ADMIN_PASSWORD (default "admin123" - change it!).
"""
import os

import pandas as pd
import inspect

import streamlit as st

import engine

# 'width="stretch"' on new Streamlit, 'use_container_width' on older versions
STRETCH = ({"width": "stretch"} if "width" in inspect.signature(st.button).parameters
           else {"use_container_width": True})

st.set_page_config(page_title="Admin Dashboard", page_icon="🛠️", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.2rem;}
.adminbar {background:#1f2937; color:#fff; padding:14px 22px; border-radius:10px; margin-bottom:14px;
           border-left:6px solid #f59e0b;}
.adminbar h1 {color:#fff; font-size:1.35rem; margin:0; padding:0;}
.adminbar p {margin:2px 0 0 0; color:#cbd5e1; font-size:.9rem;}
</style>
<div class="adminbar"><h1>🛠️ Admin Dashboard</h1><p>FAQ management · unanswered questions · evaluation</p></div>
""", unsafe_allow_html=True)

PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

# ------------------------------------------------------------------ login
if not st.session_state.get("admin_ok"):
    with st.form("login"):
        pw = st.text_input("Admin password", type="password")
        if st.form_submit_button("Log in"):
            if pw == PASSWORD:
                st.session_state.admin_ok = True
                st.rerun()
            else:
                st.error("Wrong password.")
    if "ADMIN_PASSWORD" not in os.environ:
        st.caption("Default password is in use. Set the ADMIN_PASSWORD environment variable to change it.")
    st.stop()

with st.sidebar:
    st.markdown("### 🛠️ Admin")
    if st.button("Log out", **STRETCH):
        st.session_state.admin_ok = False
        st.rerun()
    st.caption("Changes to FAQs take effect in the student chatbot immediately.")

if st.session_state.get("flash"):
    st.success(st.session_state.pop("flash"))

faqs = engine.load_faqs()
cfg = engine.load_config()
unknown = engine.read_unknown()

tabs = st.tabs(["📊 Overview", "📚 FAQs", "❓ Unanswered", "🧪 Evaluation", "⚙️ Tester & settings"])


def category_input(key, current=None):
    cats = sorted(faqs["category"].unique())
    options = cats + ["➕ New category…"]
    idx = cats.index(current) if current in cats else 0
    choice = st.selectbox("Category", options, index=idx, key=f"{key}_cat")
    if choice == "➕ New category…":
        return st.text_input("New category name", key=f"{key}_newcat").strip()
    return choice


def duplicate_warning(question, ignore_id=None):
    """Warn if a very similar FAQ already exists (avoids duplicates/contradictions)."""
    if not question.strip():
        return None
    m = engine.get_matcher(cfg["spell_correct"])
    s = m.search(question)
    ranked = m.rank(s, cfg["word_weight"], n=3)
    for i, sc in ranked:
        if m.df.at[i, "id"] != ignore_id and (sc >= 0.75 or m.exact.get(s["cleaned"]) == i):
            return f"Very similar FAQ already exists: **{m.df.at[i, 'id']} - {m.df.at[i, 'question']}** (similarity {sc:.2f})"
    return None


# ------------------------------------------------------------------ overview
with tabs[0]:
    c = st.columns(3)
    c[0].metric("FAQs", len(faqs))
    c[1].metric("Categories", faqs["category"].nunique())
    c[2].metric("Unanswered", unknown["question"].nunique())
    st.markdown("**FAQs per category**")
    st.bar_chart(faqs["category"].value_counts())
    thin = faqs[faqs["keywords"].str.strip() == ""]
    if len(thin):
        st.warning(f"{len(thin)} FAQ(s) have no keywords. Adding keywords improves matching.")

# ------------------------------------------------------------------ FAQs
with tabs[1]:
    f1, f2 = st.columns([1, 2])
    cat_filter = f1.selectbox("Filter by category", ["All"] + sorted(faqs["category"].unique()))
    text_filter = f2.text_input("Search questions / answers / keywords")
    view = faqs if cat_filter == "All" else faqs[faqs["category"] == cat_filter]
    if text_filter:
        mask = view.apply(lambda r: text_filter.lower() in " ".join(r.astype(str)).lower(), axis=1)
        view = view[mask]
    st.dataframe(view, **STRETCH, hide_index=True, height=320)
    st.download_button("⬇️ Download faqs.csv", faqs.to_csv(index=False), "faqs.csv", "text/csv")

    add_t, edit_t, del_t = st.tabs(["➕ Add", "✏️ Edit", "🗑️ Delete"])

    with add_t:
        category = category_input("add")
        with st.form("add_faq", clear_on_submit=True):
            q = st.text_input("Question")
            a = st.text_area("Answer")
            k = st.text_input("Keywords (different ways to ask it, incl. Roman Urdu; space separated)")
            ok = st.form_submit_button("Add FAQ")
        if ok:
            if not (q.strip() and a.strip() and category):
                st.error("Category, question and answer are required.")
            elif (faqs["question"].str.lower() == q.strip().lower()).any():
                st.error("That exact question already exists.")
            else:
                w = duplicate_warning(q)
                new = pd.DataFrame([{"id": engine.next_id(faqs), "category": category,
                                     "question": q.strip(), "answer": a.strip(), "keywords": k.strip()}])
                engine.save_faqs(pd.concat([faqs, new], ignore_index=True))
                st.session_state.flash = f"Added {new.at[0, 'id']}." + (f" Note: {w}" if w else "")
                st.rerun()

    with edit_t:
        pick = st.selectbox("Choose FAQ to edit", faqs["id"],
                            format_func=lambda i: f"{i} - {faqs.set_index('id').at[i, 'question']}", key="edit_pick")
        row = faqs.set_index("id").loc[pick]
        category = category_input(f"edit_{pick}", row["category"])
        with st.form(f"edit_form_{pick}"):
            q = st.text_input("Question", row["question"])
            a = st.text_area("Answer", row["answer"])
            k = st.text_input("Keywords", row["keywords"])
            ok = st.form_submit_button("Save changes")
        if ok:
            if not (q.strip() and a.strip() and category):
                st.error("Category, question and answer are required.")
            else:
                w = duplicate_warning(q, ignore_id=pick)
                new = faqs.copy()
                new.loc[new["id"] == pick, ["category", "question", "answer", "keywords"]] = \
                    [category, q.strip(), a.strip(), k.strip()]
                engine.save_faqs(new)
                st.session_state.flash = f"Saved {pick}." + (f" Note: {w}" if w else "")
                st.rerun()

    with del_t:
        pick = st.selectbox("Choose FAQ to delete", faqs["id"],
                            format_func=lambda i: f"{i} - {faqs.set_index('id').at[i, 'question']}", key="del_pick")
        sure = st.checkbox("Yes, delete this FAQ permanently")
        if st.button("Delete FAQ", disabled=not sure):
            engine.save_faqs(faqs[faqs["id"] != pick])
            st.session_state.flash = f"Deleted {pick}."
            st.rerun()

# ------------------------------------------------------------------ unanswered
with tabs[2]:
    st.caption("Questions the chatbot could not answer. Turn them into FAQs or dismiss them.")
    if unknown.empty:
        st.info("No unanswered questions yet.")
    else:
        grouped = (unknown.assign(key=unknown["question"].str.strip().str.lower())
                   .groupby("key").agg(question=("question", "first"), asked=("question", "size"),
                                       last_asked=("time", "max")).sort_values("asked", ascending=False))
        for n, (_, r) in enumerate(grouped.iterrows()):
            with st.expander(f"{r['question']}   ·   asked {r['asked']}×   ·   last {r['last_asked']}"):
                category = category_input(f"un{n}")
                with st.form(f"un_form_{n}"):
                    q = st.text_input("Question (edit if needed)", r["question"])
                    a = st.text_area("Answer")
                    k = st.text_input("Keywords")
                    b1, b2 = st.columns(2)
                    add = b1.form_submit_button("Add to FAQ database")
                    dis = b2.form_submit_button("Dismiss")
                if add:
                    if not (a.strip() and category and q.strip()):
                        st.error("Category, question and answer are required.")
                    else:
                        new = pd.DataFrame([{"id": engine.next_id(faqs), "category": category,
                                             "question": q.strip(), "answer": a.strip(), "keywords": k.strip()}])
                        engine.save_faqs(pd.concat([faqs, new], ignore_index=True))
                        engine.remove_unknown(r["question"])
                        st.session_state.flash = f"Added {new.at[0, 'id']} and removed it from the unanswered list."
                        st.rerun()
                if dis:
                    engine.remove_unknown(r["question"])
                    st.session_state.flash = "Dismissed."
                    st.rerun()

# ------------------------------------------------------------------ evaluation
with tabs[3]:
    res = os.path.join(engine.BASE_DIR, "results")
    summ = os.path.join(res, "summary_by_configuration.csv")
    if not os.path.exists(summ):
        st.info("No results yet. Run `python evaluate.py` in the project folder.")
    else:
        st.caption("Produced by `python evaluate.py`. 'Tuning' questions were used to choose the settings; "
                   "'blind' questions were never used for tuning, so they are the honest estimate.")
        s = pd.read_csv(summ)
        st.dataframe(s[s["split"] != "all"], hide_index=True, **STRETCH)
        c1, c2 = st.columns(2)
        for col, name in ((c1, "accuracy_by_type.png"), (c2, "threshold_sweep.png")):
            if os.path.exists(os.path.join(res, name)):
                col.image(os.path.join(res, name))
        if os.path.exists(os.path.join(res, "weight_threshold_heatmap.png")):
            st.image(os.path.join(res, "weight_threshold_heatmap.png"))
        fq = os.path.join(res, "failed_questions.csv")
        if os.path.exists(fq):
            with st.expander("Questions the chatbot got wrong or did not answer"):
                st.dataframe(pd.read_csv(fq), hide_index=True, **STRETCH)

# ------------------------------------------------------------------ tester & settings
with tabs[4]:
    st.markdown("**Try a question** - see the top matches and what the chatbot would do")
    tq = st.text_input("Question to test", key="tester")
    if tq:
        m = engine.get_matcher(cfg["spell_correct"])
        r = engine.get_reply(tq, m, cfg)
        st.write(f"Decision: **{r['status']}**")
        if r.get("ranked"):
            st.dataframe(pd.DataFrame([{"FAQ": m.df.at[i, "id"], "question": m.df.at[i, "question"],
                                        "similarity": round(sc, 3)} for i, sc in r["ranked"]]),
                         hide_index=True, **STRETCH)
    st.divider()
    st.markdown("**Branding and matching settings** (saved to config.json; `python evaluate.py` overwrites "
                "weight / threshold / margin with the tuned values)")
    with st.form("settings"):
        uni = st.text_input("University name (shown in the chatbot header)", cfg["university_name"])
        tag = st.text_input("Tagline", cfg["tagline"])
        ww = st.slider("Word TF-IDF weight (character weight = 1 - this)", 0.0, 1.0, float(cfg["word_weight"]), 0.05)
        thr = st.slider("Similarity threshold", 0.05, 0.80, float(cfg["threshold"]), 0.01)
        mar = st.slider("Clarification margin (top-1 vs top-2)", 0.0, 0.30, float(cfg["margin"]), 0.01)
        if st.form_submit_button("Save settings"):
            cfg.update({"word_weight": ww, "threshold": thr, "margin": mar,
                        "university_name": uni.strip() or cfg["university_name"], "tagline": tag.strip()})
            engine.save_config(cfg)
            st.session_state.flash = "Settings saved."
            st.rerun()
