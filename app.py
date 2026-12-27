"""
University FAQ Chatbot - student interface.

Run:  streamlit run app.py
The admin dashboard is a separate page (see the sidebar, or pages/1_Admin_Dashboard.py).
"""
import base64
import os

import inspect

import streamlit as st

import engine

# 'width="stretch"' on new Streamlit, 'use_container_width' on older versions
STRETCH = ({"width": "stretch"} if "width" in inspect.signature(st.button).parameters
           else {"use_container_width": True})

# ---------------------------------------------------------------- branding (set in Admin -> Settings)
cfg = engine.load_config()
UNIVERSITY_NAME = cfg["university_name"]
TAGLINE = cfg["tagline"]
LOGO_PATH = os.path.join(engine.BASE_DIR, "assets", "logo.svg")
EXAMPLES = [
    "How can I apply for admission?",
    "What is the minimum attendance requirement?",
    "How can I pay my fees?",
    "Scholarship ke liye apply kaise karun?",
    "Attendance kitni honi chahiye?",
    "Is hostel accommodation available?",
]
CATEGORY_ICONS = {"Admissions": "📝", "Fees": "💳", "Attendance": "🗓️", "Examinations": "📄",
                  "Course Registration": "📚", "Scholarships": "🎓", "General": "ℹ️",
                  "Hostel & Transport": "🏠", "Library & Facilities": "📖"}

st.set_page_config(page_title=f"{UNIVERSITY_NAME} | FAQ Chatbot", page_icon="🎓", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.2rem; max-width: 1100px;}
.hero {display:flex; align-items:center; gap:16px; padding:16px 22px; border-radius:14px;
       background:linear-gradient(120deg,#1d3b8b 0%,#2f5fd0 100%); color:#fff; margin-bottom:14px;}
.hero img {height:56px; width:56px;}
.hero h1 {font-size:1.45rem; margin:0; color:#fff; padding:0;}
.hero p {margin:2px 0 0 0; opacity:.85; font-size:.92rem;}
.welcome {background:#f1f4fb; border:1px solid #dbe3f6; border-radius:12px; padding:16px 18px; margin-bottom:10px;}
div[data-testid="stChatMessage"] {border-radius:12px;}
</style>""", unsafe_allow_html=True)


# ---------------------------------------------------------------- state / engine
matcher = engine.get_matcher(cfg["spell_correct"])
faqs = matcher.df

if "messages" not in st.session_state:
    st.session_state.messages = []
if "pending" not in st.session_state:
    st.session_state.pending = None


def ask_text(text):          # callback: student clicked an example / typed text
    st.session_state.pending = {"type": "text", "q": text}


def ask_faq(faq_id):         # callback: student picked a suggestion / sidebar FAQ
    st.session_state.pending = {"type": "faq", "id": faq_id}


def clear_chat():
    st.session_state.messages = []
    st.session_state.pending = None


def suggestion_list(candidates):
    return [{"id": faqs.at[i, "id"], "question": faqs.at[i, "question"], "score": sc}
            for i, sc in candidates[:3]]


def answer_message(idx, question, score):
    row = faqs.iloc[idx]
    meta = {"type": "answer", "question": question, "faq_id": row["id"],
            "faq_question": row["question"], "category": row["category"],
            "score": score}
    if score is not None:
        meta["label"], meta["color"] = engine.confidence_label(score, cfg)
    return {"role": "assistant", "content": row["answer"], "meta": meta}


def handle(pending):
    """Turn one student action into a user message + an assistant message."""
    msgs = st.session_state.messages
    if pending["type"] == "faq":
        idx = int(faqs.index[faqs["id"] == pending["id"]][0])
        q = faqs.at[idx, "question"]
        msgs.append({"role": "user", "content": q})
        msgs.append(answer_message(idx, q, None))
        return
    q = pending["q"].strip()
    if not q:
        return
    msgs.append({"role": "user", "content": q})
    r = engine.get_reply(q, matcher, cfg)
    s = r["status"]
    text = {
        "greeting": "Hello! 👋 Assalam-o-Alaikum! Ask me anything about admissions, fees, attendance, exams, "
                    "registration or scholarships. You can write in English or Roman Urdu.",
        "thanks": "You're welcome! 😊 Let me know if you have another question.",
        "bye": "Goodbye! Good luck with your studies. 🎓",
        "help": "I answer student questions about **admissions, fees, attendance, examinations, course "
                "registration, scholarships, hostel, library and general services**. Type a question, "
                "pick an example, or browse the FAQ list in the sidebar.",
        "empty": "Please type a complete question, for example *How can I pay my fees?*",
    }.get(s)
    if text:
        msgs.append({"role": "assistant", "content": text, "meta": {"type": "chat"}})
    elif s == "answer":
        m = answer_message(r["index"], q, r["score"])
        if r.get("exact"):
            m["meta"]["label"], m["meta"]["color"] = "High", "green"
        msgs.append(m)
    elif s == "clarify":
        msgs.append({"role": "assistant", "meta": {"type": "clarify",
                     "suggestions": suggestion_list(r["candidates"])},
                     "content": "Your question could match more than one FAQ, and I don't want to guess "
                                "wrongly. Which of these did you mean?"})
    else:  # unknown
        try:
            engine.log_unknown(q)
        except engine.SaveError as e:
            st.session_state.save_error = str(e)
        sug = suggestion_list(r["candidates"])
        msgs.append({"role": "assistant", "meta": {"type": "unknown", "suggestions": sug},
                     "content": "Sorry, I couldn't find a reliable answer to that. "
                                + ("Did you mean one of these?" if sug else
                                   "Please rephrase it, or contact the university office. ")
                                + "\n\n*Your question has been saved so the admin can add an answer.*"})


# ---------------------------------------------------------------- sidebar
with open(LOGO_PATH, "rb") as f:
    logo_b64 = base64.b64encode(f.read()).decode()

with st.sidebar:
    st.markdown(f"### 🎓 {UNIVERSITY_NAME}")
    st.button("🗑️ Clear chat", on_click=clear_chat, **STRETCH)
    st.divider()
    st.markdown("**Browse by category**")
    cats = list(dict.fromkeys(faqs["category"]))
    cat = st.selectbox("Category", cats, label_visibility="collapsed",
                       format_func=lambda c: f"{CATEGORY_ICONS.get(c, '📌')} {c}")
    for _, row in faqs[faqs["category"] == cat].iterrows():
        st.button(row["question"], key=f"side_{row['id']}", on_click=ask_faq,
                  args=(row["id"],), **STRETCH)
    st.divider()
    st.caption(f"{len(faqs)} FAQs · {len(cats)} categories")
    st.caption("Scores shown are similarity scores, not probabilities.")

# ---------------------------------------------------------------- input
typed = st.chat_input("Type your question (English or Roman Urdu)…")
if typed:
    st.session_state.pending = {"type": "text", "q": typed}
if st.session_state.pending:
    p, st.session_state.pending = st.session_state.pending, None
    handle(p)

# ---------------------------------------------------------------- main page
st.markdown(f"""<div class="hero"><img src="data:image/svg+xml;base64,{logo_b64}">
<div><h1>{UNIVERSITY_NAME}</h1><p>{TAGLINE} · ask in English or Roman Urdu</p></div></div>""",
            unsafe_allow_html=True)

if st.session_state.get("save_error"):
    st.warning("⚠️ " + st.session_state.save_error)

tab_chat, tab_browse = st.tabs(["💬 Chat", "📚 Browse FAQs"])

with tab_chat:
    msgs = st.session_state.messages
    if not msgs:
        st.markdown('<div class="welcome"><b>👋 Welcome!</b> I can answer your questions about '
                    'admissions, fees, attendance, exams, registration, scholarships and campus '
                    'services. Try one of these, or type your own question below:</div>',
                    unsafe_allow_html=True)
        cols = st.columns(2)
        for k, ex in enumerate(EXAMPLES):
            cols[k % 2].button(ex, key=f"ex_{k}", on_click=ask_text, args=(ex,),
                               **STRETCH)
    for i, m in enumerate(msgs):
        with st.chat_message(m["role"], avatar="🧑‍🎓" if m["role"] == "user" else "🤖"):
            st.markdown(m["content"])
            meta = m.get("meta") or {}
            t = meta.get("type")
            if t == "answer":
                icon = CATEGORY_ICONS.get(meta["category"], "📌")
                if meta.get("score") is None:
                    st.caption(f"{icon} {meta['category']} · selected from suggestions")
                else:
                    c = meta["color"]
                    st.caption(f"{icon} {meta['category']} · :{c}[● {meta['label']} confidence "
                               f"(similarity {meta['score']:.2f})] · matched: *{meta['faq_question']}*")
            elif t in ("clarify", "unknown"):
                for s_ in meta["suggestions"]:
                    st.button(f"➡️ {s_['question']}", key=f"sg_{i}_{s_['id']}",
                              on_click=ask_faq, args=(s_["id"],), **STRETCH)

with tab_browse:
    st.caption("All questions and answers, grouped by category.")
    for c in cats:
        sub = faqs[faqs["category"] == c]
        st.subheader(f"{CATEGORY_ICONS.get(c, '📌')} {c}")
        for _, row in sub.iterrows():
            with st.expander(row["question"]):
                st.write(row["answer"])
