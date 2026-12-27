"""
evaluate.py - measures chatbot accuracy and tunes its parameters.

Run:  python evaluate.py

Method
  * test_questions.csv holds the test questions (exact, reworded, typo, Roman Urdu,
    unrelated, out-of-scope), each with the FAQ id it should return (blank = the
    chatbot should NOT answer).
  * Questions are split into TUNING (the 81 dev + test questions) and BLIND (49
    questions written afterwards and never used for tuning or fixing). The grid
    search sees only the tuning questions, so BLIND is the most honest estimate of
    real-world performance.
  * Tuning objective = "utility": +1 for a correct answer, +1 for correctly refusing
    an unrelated question, -2 for a wrong answer, 0 for "I don't know"/clarify.
    A wrong answer is worse than admitting uncertainty.
  * Outputs go to results/ (CSV tables + PNG charts + summary.md) and the best
    settings are written to config.json, which app.py loads automatically.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import engine

OUT = os.path.join(engine.BASE_DIR, "results")
os.makedirs(OUT, exist_ok=True)

faqs = engine.load_faqs()
tests = pd.read_csv(os.path.join(engine.BASE_DIR, "test_questions.csv"), dtype=str).fillna("")
id_of = dict(enumerate(faqs["id"]))

# Pre-compute similarity components once per question (for each spelling mode)
matchers = {True: engine.Matcher(faqs, True), False: engine.Matcher(faqs, False)}
searches = {sp: [matchers[sp].search(q) for q in tests["question"]] for sp in (True, False)}


WRONG_COST = 2.0   # a wrong answer is twice as bad as a correct answer is good


def run(ww, thr, margin, spell, guard):
    """Predict for every test question with one parameter combination."""
    rows = []
    for k, (_, t) in enumerate(tests.iterrows()):
        s = searches[spell][k]
        ranked = matchers[spell].rank(s, ww)
        d = engine.decide(ranked, s["known"], thr, margin, guard, matchers[spell].exact.get(s["cleaned"]))
        pred = id_of[d["index"]] if d["status"] == "answer" else ""
        top3 = [id_of[i] for i, _ in ranked[:3]]
        rows.append({"status": d["status"], "pred": pred,
                     "top_score": ranked[0][1] if ranked else 0.0,
                     "in_top3": t["expected_id"] in top3 if t["expected_id"] else None})
    r = pd.DataFrame(rows)
    r = pd.concat([tests.reset_index(drop=True), r], axis=1)
    ans = r["expected_id"] != ""
    r["outcome"] = np.where(
        ans & (r["status"] == "answer") & (r["pred"] == r["expected_id"]), "correct",
        np.where(ans & (r["status"] == "answer"), "wrong",
        np.where(ans & (r["status"] == "clarify"), "clarify",
        np.where(ans, "missed",
        np.where(r["status"] == "answer", "false_answer", "rejected")))))
    return r


def metrics(r):
    n = len(r)
    ans = r[r["expected_id"] != ""]
    unr = r[r["expected_id"] == ""]
    c = r["outcome"].value_counts()
    g = lambda k: int(c.get(k, 0))
    return {
        "questions": n,
        "overall_accuracy": 100 * (g("correct") + g("rejected")) / n,
        "utility": 100 * (g("correct") + g("rejected") - WRONG_COST * (g("wrong") + g("false_answer"))) / n,
        "answer_accuracy": 100 * g("correct") / max(len(ans), 1),
        "incorrect_answer_pct": 100 * (g("wrong") + g("false_answer")) / n,
        "unknown_detection": 100 * g("rejected") / max(len(unr), 1),
        "missed_or_clarify_pct": 100 * (g("missed") + g("clarify")) / max(len(ans), 1),
        "top3_retrieval": 100 * ans["in_top3"].mean() if len(ans) else float("nan"),
    }


def on(r, split):
    if split == "all":
        return r
    if split == "tuning":
        return r[r["split"].isin(["dev", "test"])]
    return r[r["split"] == split]


# ------------------------------------------------------------ configurations
BASELINE = dict(ww=0.60, thr=0.30, margin=0.0, spell=False, guard=False)  # original app
STEP2 = dict(ww=0.60, thr=0.30, margin=0.0, spell=True, guard=True)       # + new preprocessing

# ------------------------------------------------------------ grid search on DEV
WEIGHTS = [round(x, 1) for x in np.arange(0.3, 0.91, 0.1)]
THRESHOLDS = [round(x, 2) for x in np.arange(0.15, 0.61, 0.01)]
MARGINS = [0.0, 0.03, 0.05, 0.08, 0.10, 0.12, 0.15]

grid = []
for ww in WEIGHTS:
    for thr in THRESHOLDS:
        for m in MARGINS:
            r = on(run(ww, thr, m, True, True), "tuning")
            M = metrics(r)
            grid.append({"word_weight": ww, "threshold": thr, "margin": m,
                         "tune_utility": M["utility"],
                         "tune_accuracy": M["overall_accuracy"],
                         "tune_incorrect": M["incorrect_answer_pct"]})
grid = pd.DataFrame(grid)
# Selection: highest utility on the tuning questions; ties -> fewest wrong answers ->
# closest to the original 0.60 / 0.30 / 0.05.
grid["dist"] = (grid.word_weight - 0.6).abs() + (grid.threshold - 0.3).abs() + (grid.margin - 0.05).abs()
best = grid.sort_values(["tune_utility", "tune_incorrect", "dist"],
                        ascending=[False, True, True]).iloc[0]
TUNED = dict(ww=float(best.word_weight), thr=float(best.threshold),
             margin=float(best.margin), spell=True, guard=True)
grid.drop(columns="dist").to_csv(os.path.join(OUT, "grid_search.csv"), index=False)

cfg = engine.load_config()
cfg.update({"word_weight": TUNED["ww"], "threshold": TUNED["thr"], "margin": TUNED["margin"]})
engine.save_config(cfg)

# ------------------------------------------------------------ results tables
BALANCED = dict(ww=0.60, thr=0.30, margin=0.05, spell=True, guard=True)
configs = {"1. Original parameters (0.60 / 0.30, no margin)": BASELINE,
           "2. + spelling correction & vocab guard": STEP2,
           "2b. Balanced preset (0.60 / 0.30 / margin 0.05)": BALANCED,
           f"3. Tuned ({TUNED['ww']:.1f} / {TUNED['thr']:.2f} / margin {TUNED['margin']:.2f})": TUNED}
summary = []
final = None
for name, c in configs.items():
    r = run(**c)
    if c is TUNED:
        final = r
    for split in ("tuning", "blind", "all"):
        summary.append({"configuration": name, "split": split, **metrics(on(r, split))})
summary = pd.DataFrame(summary).round(1)
summary.to_csv(os.path.join(OUT, "summary_by_configuration.csv"), index=False)
final.to_csv(os.path.join(OUT, "per_question_results.csv"), index=False)

# per question-type table (final config, all questions) + baseline for comparison
base_r = run(**BASELINE)
type_rows = []
for t in ["exact", "reworded", "typo", "roman_urdu", "unrelated", "out_of_scope"]:
    for label, r in (("original", base_r), ("tuned", final)):
        sub = r[r["type"] == t]
        good = sub["outcome"].isin(["correct", "rejected"]).mean() * 100
        type_rows.append({"type": t, "configuration": label, "n": len(sub),
                          "correct_handling_pct": round(good, 1)})
by_type = pd.DataFrame(type_rows)
by_type.to_csv(os.path.join(OUT, "accuracy_by_question_type.csv"), index=False)

# ------------------------------------------------------------ charts
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

# 1. outcome by question type: original vs tuned (stacked: correct / not answered / wrong)
types = ["exact", "reworded", "typo", "roman_urdu", "unrelated", "out_of_scope"]
GROUPS = [("Correct (answer or correct refusal)", ["correct", "rejected"], "#1a7f37"),
          ("Asked to clarify / said 'I don't know'", ["clarify", "missed"], "#f0b429"),
          ("Wrong answer", ["wrong", "false_answer"], "#d1242f")]
fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
for ax, (label, r) in zip(axes, (("Original parameters", base_r), ("Tuned (final)", final))):
    bottom = np.zeros(len(types))
    for gname, outs, colr in GROUPS:
        vals = np.array([100 * r[r["type"] == t]["outcome"].isin(outs).mean() for t in types])
        ax.bar(range(len(types)), vals, bottom=bottom, color=colr, label=gname, width=0.7)
        for k, v in enumerate(vals):
            if v >= 8:
                ax.text(k, bottom[k] + v / 2, f"{v:.0f}", ha="center", va="center", fontsize=8, color="white")
        bottom += vals
    ax.set_xticks(range(len(types))); ax.set_xticklabels([t.replace("_", "\n") for t in types], fontsize=9)
    ax.set_title(label)
axes[0].set_ylabel("% of questions")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, frameon=False, fontsize=9, loc="lower center", ncol=3)
fig.suptitle(f"What the chatbot does with each type of question (all {len(tests)} questions)")
fig.subplots_adjust(left=0.06, right=0.99, top=0.84, bottom=0.25, wspace=0.05)
fig.savefig(os.path.join(OUT, "accuracy_by_type.png"), dpi=150); plt.close(fig)

# 2. threshold sweep at tuned weight/margin (all questions)
sweep = []
for thr in THRESHOLDS:
    M = metrics(run(TUNED["ww"], thr, TUNED["margin"], True, True))
    sweep.append({"threshold": thr, **M})
sweep = pd.DataFrame(sweep)
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.plot(sweep.threshold, sweep.overall_accuracy, label="Overall accuracy", color="#1f6feb", lw=2)
ax.plot(sweep.threshold, sweep.incorrect_answer_pct, label="Incorrect answers", color="#d1242f", lw=2)
ax.plot(sweep.threshold, sweep.unknown_detection, label="Unknown-question detection", color="#1a7f37", lw=2)
ax.axvline(TUNED["thr"], color="#555", ls="--", lw=1)
ax.text(TUNED["thr"] + 0.005, 3, f"chosen {TUNED['thr']:.2f}", fontsize=8)
ax.axvline(0.30, color="#aaa", ls=":", lw=1)
ax.text(0.305, 12, "original 0.30", fontsize=8, color="#777")
ax.set_xlabel("Similarity threshold"); ax.set_ylabel("%"); ax.set_ylim(0, 105)
ax.set_title("Effect of the similarity threshold"); ax.legend(frameon=False, loc="center right")
fig.tight_layout(); fig.savefig(os.path.join(OUT, "threshold_sweep.png"), dpi=150); plt.close(fig)
sweep.round(1).to_csv(os.path.join(OUT, "threshold_sweep.csv"), index=False)

# 3. heatmap: word weight x threshold (dev accuracy, best margin per cell)
hm = grid.groupby(["word_weight", "threshold"])["tune_utility"].max().unstack()
fig, ax = plt.subplots(figsize=(9, 3.6))
im = ax.imshow(hm.values, aspect="auto", cmap="Blues", origin="lower")
ax.set_xticks(range(0, len(hm.columns), 5)); ax.set_xticklabels([f"{c:.2f}" for c in hm.columns[::5]])
ax.set_yticks(range(len(hm.index))); ax.set_yticklabels([f"{i:.1f}" for i in hm.index])
ax.set_xlabel("Threshold"); ax.set_ylabel("Word-TF-IDF weight")
ax.set_title("Tuning-set utility (%) for each weight / threshold combination")
fig.colorbar(im, ax=ax, label="utility %"); fig.tight_layout()
fig.savefig(os.path.join(OUT, "weight_threshold_heatmap.png"), dpi=150); plt.close(fig)

# ------------------------------------------------------------ summary.md + console
def md(df):
    return df.to_markdown(index=False) if hasattr(df, "to_markdown") else df.to_string(index=False)

try:
    import tabulate  # noqa: F401
    to_md = md
except ImportError:
    to_md = lambda d: d.to_string(index=False)

fails = final[final["outcome"].isin(["wrong", "false_answer", "missed", "clarify"])]
fails = fails[["test_id", "split", "type", "question", "expected_id", "pred", "status", "top_score", "outcome"]].round(2)
fails.to_csv(os.path.join(OUT, "failed_questions.csv"), index=False)

text = f"""# Chatbot evaluation summary

Questions: {len(tests)} (tuning {int(tests.split.isin(['dev','test']).sum())} / blind {int((tests.split=='blind').sum())}).
Settings were chosen on the TUNING questions only (dev + test). BLIND questions were
written after the improvements and never used for tuning.

Selection rule: highest utility (correct +1, correct refusal +1, wrong answer -2, clarify/unknown 0).
Chosen settings: word weight {TUNED['ww']:.1f} (char {1-TUNED['ww']:.1f}), threshold {TUNED['thr']:.2f}, margin {TUNED['margin']:.2f}.

## Results by configuration
{to_md(summary)}

## Accuracy by question type (all questions)
{to_md(by_type)}

## Questions the final configuration got wrong or did not answer
{to_md(fails)}
"""
with open(os.path.join(OUT, "summary.md"), "w") as f:
    f.write(text)
print(text)
