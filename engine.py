"""
engine.py - shared NLP engine and data layer.

Used by:
  app.py                      (student chatbot)
  pages/1_Admin_Dashboard.py  (admin dashboard)
  evaluate.py                 (accuracy testing and tuning)

NLP approach (unchanged from the original project):
  * word TF-IDF with unigrams + bigrams
  * character TF-IDF (char_wb, 3-5 grams) for spelling variations
  * cosine similarity, blended as  w * word + (1 - w) * char

Additions: Roman Urdu stop-words / spelling normalisation, light spelling
correction, a "known vocabulary" guard, and a top-1 vs top-2 margin check.
"""
import difflib
import json
import os
import re
import string
import threading
import time
from datetime import datetime

import numpy as np
import pandas as pd
from functools import lru_cache

from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FAQ_FILE = os.path.join(BASE_DIR, "faqs.csv")
UNKNOWN_FILE = os.path.join(BASE_DIR, "unanswered_questions.csv")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
FAQ_COLUMNS = ["id", "category", "question", "answer", "keywords"]

DEFAULT_CONFIG = {
    "university_name": "University Student Help Desk",
    "tagline": "FAQ Assistant",
    "word_weight": 0.60,   # weight of word TF-IDF (char TF-IDF gets 1 - this)
    "threshold": 0.30,     # minimum similarity to give an answer
    "margin": 0.05,        # min gap between best and 2nd best, else ask to clarify
    "high": 0.55,          # >= high  -> green
    "medium": 0.40,        # >= medium -> orange (never below threshold)
    "spell_correct": True,
    "vocab_guard": True,
}

# ----------------------------------------------------------------- text cleaning
KEEP_WORDS = {"fee", "fees", "not", "no"}
# Roman Urdu function words that carry no topic meaning. Question words such as
# kaise / kab / kitni are deliberately KEPT because they separate FAQs.
ROMAN_URDU_STOP = {
    "ka", "ki", "ke", "ko", "se", "mein", "main", "me", "hai", "hain", "hun",
    "ho", "hoga", "hogi", "hoti", "hota", "hotay", "kya", "aur", "ya", "ye",
    "yeh", "wo", "woh", "liye", "ke", "karun", "karna", "karni", "karte",
    "karein", "kare", "kar", "sakta", "sakti", "sakte", "mera", "meri",
    "mujhe", "hum", "aap", "to", "bhi", "jaye", "jata", "jati", "ho", "tha",
    "thi", "the", "gaya", "gayi", "raha", "rahi", "batao", "bataye", "please",
    "honi", "hona", "honay", "chahiye", "chahiyay", "chahiyen", "chahie", "hoti", "kijiye",
}
# generic words that appear all over a university FAQ and so say nothing about topic
GENERIC_STOP = {
    "please", "pls", "tell", "know", "want", "need", "available", "kindly",
    "information", "info", "like", "get", "give", "yes", "ok", "okay",
    "university", "universities", "campus", "student", "students", "just", "would",
}
STOP_WORDS = (set(ENGLISH_STOP_WORDS) - KEEP_WORDS) | ROMAN_URDU_STOP | GENERIC_STOP
# Roman Urdu spelling variants -> one canonical spelling
NORMALISE = {
    "kese": "kaise", "kesay": "kaise", "kaisay": "kaise", "kaisey": "kaise",
    "kesey": "kaise", "kitna": "kitni", "kitne": "kitni", "wapas": "wapis",
    "hazari": "hazri", "haziri": "hazri", "paisay": "paise", "qisat": "qist",
    "qistein": "qist", "qisten": "qist", "kiston": "qist", "nateeja": "result",
    "tareekh": "date", "tarikh": "date",
}
# Small student-domain thesaurus: different words students use for the same thing
SYNONYMS = {
    "tuition": "fee", "challan": "voucher", "instalment": "installment",
    "instalments": "installment", "installments": "installment",
    "lecture": "class", "lectures": "class", "classes": "class",
    "payment": "pay", "paying": "pay", "paid": "pay",
    "application": "apply", "applications": "apply", "applying": "apply",
    "accommodation": "hostel", "dorm": "hostel", "dormitory": "hostel",
    "reevaluate": "recheck", "reevaluated": "recheck", "evaluated": "recheck",
    "evaluation": "recheck", "recount": "recheck",
    "enrol": "register", "enroll": "register", "enrolment": "register",
    "enrollment": "register", "registration": "register", "registering": "register",
    "subject": "course", "subjects": "course", "courses": "course",
    "failed": "fail", "retake": "repeat", "retaking": "repeat",
    "timings": "time", "timing": "time", "hours": "time",
    "teacher": "instructor", "professor": "instructor", "faculty": "instructor",
    "grades": "grade", "marks": "mark", "percentage": "percent",
    "attended": "attend", "attending": "attend", "attendance": "attend",
    "deadline": "date", "dates": "date", "dormitories": "hostel",
}
_PUNCT = re.compile("[%s]" % re.escape(string.punctuation))
_stemmer = PorterStemmer()


@lru_cache(maxsize=None)
def _stem(w):
    return _stemmer.stem(w)


def clean_text(text):
    """lower-case -> remove punctuation -> normalise spelling/synonyms ->
    remove stop-words -> stem. Used identically for FAQs and student questions."""
    text = _PUNCT.sub(" ", str(text).lower())
    out = []
    for w in text.split():
        w = NORMALISE.get(w, w)
        if w in STOP_WORDS:
            continue
        w = SYNONYMS.get(w, w)
        out.append(_stem(w))
    return " ".join(out)


# ----------------------------------------------------------------- matcher
class Matcher:
    """TF-IDF index over the FAQ table."""

    def __init__(self, df, spell_correct=True):
        self.df = df.reset_index(drop=True)
        self.spell_correct = spell_correct
        texts = (self.df["question"] + " " + self.df["question"] + " "
                 + self.df["keywords"]).apply(clean_text)
        self.word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                        sublinear_tf=True)
        self.W = self.word_vec.fit_transform(texts)
        self.C = self.char_vec.fit_transform(texts)
        self.vocab = {t for t in self.word_vec.vocabulary_ if " " not in t}
        # normalised FAQ question -> row index (for the exact-match shortcut)
        self.exact = {clean_text(q): i for i, q in enumerate(self.df["question"])}
        self._vocab_list = sorted(self.vocab)

    def prepare(self, question):
        """Clean the question; optionally fix misspelled words."""
        tokens = clean_text(question).split()
        if self.spell_correct:
            fixed = []
            for t in tokens:
                if t not in self.vocab and len(t) >= 4:
                    m = difflib.get_close_matches(t, self._vocab_list, n=1, cutoff=0.78)
                    t = m[0] if m else t
                fixed.append(t)
            tokens = fixed
        return tokens

    def search(self, question):
        """Component scores for one question (computed once, re-blended cheaply)."""
        tokens = self.prepare(question)
        cleaned = " ".join(tokens)
        if not cleaned:
            return {"cleaned": "", "known": 0, "word": None, "char": None}
        return {
            "cleaned": cleaned,
            "known": sum(t in self.vocab for t in tokens),
            "word": cosine_similarity(self.word_vec.transform([cleaned]), self.W)[0],
            "char": cosine_similarity(self.char_vec.transform([cleaned]), self.C)[0],
        }

    @staticmethod
    def rank(search, word_weight, n=5):
        if search["word"] is None:
            return []
        s = word_weight * search["word"] + (1 - word_weight) * search["char"]
        order = np.argsort(s)[::-1][:n]
        return [(int(i), float(s[i])) for i in order]


def decide(ranked, known, threshold, margin, vocab_guard=True, exact_index=None):
    """Turn a ranking into a decision: answer / clarify / unknown."""
    if exact_index is not None:      # the question IS an FAQ question: no need to doubt it
        return {"status": "answer", "index": exact_index, "score": 1.0,
                "candidates": ranked[:3], "exact": True}
    if not ranked:
        return {"status": "unknown", "candidates": []}
    suggestions = [r for r in ranked[:3] if r[1] >= 0.10]
    if vocab_guard and known == 0:
        return {"status": "unknown", "candidates": []}
    (i1, s1) = ranked[0]
    if s1 < threshold:
        return {"status": "unknown", "candidates": suggestions}
    if len(ranked) > 1 and (s1 - ranked[1][1]) < margin:
        return {"status": "clarify", "candidates": ranked[:3]}
    return {"status": "answer", "index": i1, "score": s1, "candidates": suggestions}


# ----------------------------------------------------------------- chat replies
GREET_WORDS = {"hi", "hello", "hey", "salam", "salaam", "assalamualaikum", "assalam",
               "alaikum", "aoa", "morning", "evening", "afternoon", "good", "there",
               "bhai", "sir", "madam", "o", "u", "ji", "hii", "helo"}
THANK_WORDS = {"thanks", "thank", "you", "thankyou", "shukriya", "shukria",
               "jazakallah", "thx", "ty", "so", "much", "a", "lot"}
BYE_WORDS = {"bye", "goodbye", "allah", "hafiz", "khuda", "see", "later"}
HELP_PHRASES = {"help", "menu", "what can you do", "what can you help with"}


def _words(text):
    return re.sub(r"[^a-z\s]", " ", text.lower()).split()


def get_reply(question, matcher, cfg):
    """Pure function (no file writes). Returns a dict describing what to show."""
    q = (question or "").strip()
    if not q:
        return {"status": "empty"}
    words = _words(q)
    plain = " ".join(words)
    if words and len(words) <= 5 and set(words) <= GREET_WORDS:
        return {"status": "greeting"}
    if words and len(words) <= 6 and set(words) <= THANK_WORDS:
        return {"status": "thanks"}
    if words and len(words) <= 4 and set(words) <= BYE_WORDS:
        return {"status": "bye"}
    if plain in HELP_PHRASES:
        return {"status": "help"}

    s = matcher.search(q)
    if not s["cleaned"]:
        return {"status": "empty"}   # only stop-words / symbols
    ranked = matcher.rank(s, cfg["word_weight"])
    out = decide(ranked, s["known"], cfg["threshold"], cfg["margin"], cfg["vocab_guard"],
                 matcher.exact.get(s["cleaned"]))
    out["ranked"] = ranked
    return out


def confidence_label(score, cfg):
    medium = max(cfg["medium"], cfg["threshold"])
    if score >= cfg["high"]:
        return "High", "green"
    if score >= medium:
        return "Medium", "orange"
    return "Low", "red"


# ----------------------------------------------------------------- config
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                cfg.update({k: v for k, v in json.load(f).items() if k in DEFAULT_CONFIG})
        except (OSError, ValueError):
            pass
    return cfg


def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


# ----------------------------------------------------------------- FAQ storage
def load_faqs():
    df = pd.read_csv(FAQ_FILE, dtype=str).fillna("")
    for c in FAQ_COLUMNS:
        if c not in df.columns:
            df[c] = ""
    if (df["id"] == "").any():
        df["id"] = [f"FAQ{i + 1:03d}" for i in range(len(df))]
    return df[FAQ_COLUMNS]


def save_faqs(df):
    tmp = FAQ_FILE + ".tmp"
    df[FAQ_COLUMNS].to_csv(tmp, index=False)
    os.replace(tmp, FAQ_FILE)     # atomic: the app never reads a half-written file


def next_id(df):
    nums = pd.to_numeric(df["id"].str.extract(r"(\d+)")[0], errors="coerce").dropna()
    return f"FAQ{int(nums.max() if len(nums) else 0) + 1:03d}"


_lock = threading.Lock()
_cache = {}


def get_matcher(spell_correct=True):
    """Matcher cached per FAQ-file modification time, so admin edits take effect
    immediately in the student chatbot without restarting the app."""
    key = (os.path.getmtime(FAQ_FILE), spell_correct)
    with _lock:
        if _cache.get("key") != key:
            _cache["key"] = key
            _cache["matcher"] = Matcher(load_faqs(), spell_correct)
        return _cache["matcher"]


# ----------------------------------------------------------------- logs
def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class SaveError(Exception):
    """Raised when a log file cannot be written (e.g. it is open in Excel)."""


def _append(path, row, columns):
    last = None
    for _ in range(4):                      # Windows locks files that are open in Excel
        try:
            pd.DataFrame([row], columns=columns).to_csv(
                path, mode="a", header=not os.path.exists(path), index=False)
            return
        except PermissionError as e:
            last = e
            time.sleep(0.3)
    raise SaveError(f"Could not write to {os.path.basename(path)}. Close it if it is open "
                    f"in Excel, and make sure the folder is not read-only.") from last


def log_unknown(question):
    _append(UNKNOWN_FILE, {"time": _now(), "question": question}, ["time", "question"])


def read_unknown():
    if not os.path.exists(UNKNOWN_FILE):
        return pd.DataFrame(columns=["time", "question"])
    return pd.read_csv(UNKNOWN_FILE, dtype=str).fillna("")


def remove_unknown(question):
    df = read_unknown()
    df = df[df["question"].str.strip().str.lower() != question.strip().lower()]
    df.to_csv(UNKNOWN_FILE, index=False)
