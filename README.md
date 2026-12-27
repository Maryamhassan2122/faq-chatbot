# University FAQ Chatbot

A Streamlit FAQ chatbot for university students. It matches a student's question to the
closest FAQ using **TF-IDF + cosine similarity** (no external AI service) and supports
English and Roman Urdu.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py            # student chatbot  (admin dashboard is in the sidebar)
python evaluate.py              # re-run the accuracy tests and tuning (~25 s)
```

Admin password: environment variable `ADMIN_PASSWORD` (default `admin123` - change it).
University name and tagline: Admin Dashboard -> Tester & settings (no file editing needed).
FAQ answers: Admin Dashboard -> FAQs (edit any answer there).

> The FAQ answers describe typical Pakistani university policies (e.g. 75% attendance). If your
> university's rules differ (fees, dates, attendance), correct them in the admin dashboard.

## How matching works

1. **Clean** the text: lower-case, remove punctuation, Roman Urdu spelling variants
   (`kese/kesay -> kaise`), stop-words (English + Roman Urdu + generic words such as
   "university"), small student-domain synonym list (`tuition -> fee`, `dorm -> hostel`),
   Porter stemming (`attended/attendance -> attend`).
2. **Fix spelling**: words not in the FAQ vocabulary are replaced by the closest FAQ word
   (`atendance -> attendance`).
3. **Score** every FAQ: `w x word-TF-IDF (1-2 grams) + (1-w) x character-TF-IDF (3-5 grams)`,
   cosine similarity. The score is a *similarity score*, not a probability.
4. **Decide**
   - question equals an FAQ question -> answer;
   - no known words, or best score < threshold -> "I don't know" + up to 3 suggestions;
   - best and second-best scores closer than the margin -> ask the student to choose;
   - otherwise -> answer.

Settings (`word_weight`, `threshold`, `margin`) live in `config.json`; `evaluate.py`
writes the tuned values, and they can also be changed in Admin -> Tester & settings.

## What was added

| Area | Feature |
|---|---|
| Admin dashboard (`pages/1_Admin_Dashboard.py`) | password login; view / search / add / edit / delete FAQs; duplicate-FAQ warning; unanswered questions (grouped, with counts) -> add to FAQs or dismiss; evaluation results; question tester; settings |
| Evaluation (`evaluate.py`, `test_questions.csv`) | 130 test questions (exact, reworded, typo, Roman Urdu, unrelated, out-of-scope); accuracy, wrong-answer %, unknown-detection %; grid search of weights / threshold / margin; tables + charts in `results/` |
| Roman Urdu | Roman Urdu keywords on all FAQs, spelling normalisation, stop-words, separate test group |
| Confidence handling | top-1 vs top-2 margin -> clarification; exact-match shortcut; vocabulary guard for unrelated questions |
| Suggestions | up to 3 clickable suggestions when no answer / ambiguous |
| Interface | branded header + logo, welcome message with example questions, clear-chat button, category + colour-coded confidence on every answer, sidebar category browser, "Browse FAQs" tab |
| FAQ database | 35 -> 74 FAQs in 9 categories, each with keywords and paraphrases |
| Edge cases | empty input, greetings / thanks / goodbye (incl. Salam), help, stop-word-only input |

## Evaluation results

Questions were written separately from the FAQ wording. 81 "tuning" questions were used to
choose the settings; **49 "blind" questions were written afterwards and never used for
tuning**, so the blind column is the honest estimate. (Full tables: `results/summary.md`.)

| Configuration | Set | Overall accuracy | Wrong answers | Unrelated refused | Not answered / clarify | Right FAQ in top 3 |
|---|---|---|---|---|---|---|
| Original parameters (0.60 / 0.30) | blind | 61.2% | 18.4% | 81.8% | 26.3% | 84.2% |
| + spelling fix & vocab guard | blind | 67.3% | 18.4% | 81.8% | 18.4% | 84.2% |
| Balanced (0.60 / 0.30 / margin 0.05) | blind | 65.3% | 8.2% | 81.8% | 34.2% | 84.2% |
| **Tuned (0.90 / 0.30 / margin 0.12) - used by the app** | blind | 63.3% | **2.0%** | **100%** | 44.7% | 84.2% |
| Tuned | tuning | 80.2% | 0.0% | 100% | 25.4% | 96.8% |

Definitions: *overall accuracy* = (correct answers + correctly refused unrelated questions) / all questions;
*wrong answers* = answered but wrong, as % of all questions; *not answered / clarify* is a % of answerable questions.

### How to read this honestly

- **The tuned setting trades coverage for safety.** The tuning objective gave +1 for a correct
  answer or correct refusal, **-2 for a wrong answer** and 0 for "I don't know". The result almost never
  gives a wrong answer (2% on blind questions) but often asks the student to pick from suggestions.
  The "Balanced" row shows the alternative; switch with the sliders in Admin -> Tester & settings.
- **Reworded questions are the weak spot** (TF-IDF only matches shared words, not meaning). The right FAQ is in the
  top 3 for 84% of blind questions, which is why clickable suggestions matter.
- **Weight (word vs character) barely matters**: 0.6 and 0.9 differ by about 2 points, within noise for this test size.
  Do not claim 0.9 is "optimal"; claim the result is flat.
- **Limits of the test**: 130 questions written by one person; a few percentage points is 1-3 questions. The
  tuning questions were also used to diagnose problems and add paraphrase keywords, which is why they score
  higher than the blind set.
- The tolerance/cost function was refined during development after seeing results; see `evaluate.py`.

## Files

```
app.py                      student chatbot
pages/1_Admin_Dashboard.py  admin dashboard
engine.py                   NLP + data layer (shared)
evaluate.py                 evaluation, grid search, charts
faqs.csv                    id, category, question, answer, keywords
test_questions.csv          test set (split: dev / test / blind)
config.json                 tuned settings
results/                    evaluation tables and charts
assets/logo.svg             logo shown in the header
unanswered_questions.csv    created automatically
```

Note: `nltk` is used only for its Porter stemmer (no data download needed). The original
requirements listed `nltk` but the code did not use it.
