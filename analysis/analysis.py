"""
analysis_v3.py - the approved analysis plan, run once on the parity rerun.

Inputs  : new results CSV, old results XLSX, locked ground truth, model-input CSV, few-shot CSV
Outputs : one workbook (all tables) + analysis_summary.txt, in the output directory
Usage   : python analysis_v3.py --new results.csv --old old.xlsx --labels Ground_Truth_locked.csv \
                  --input Classification_Input_LLM_v2.csv --fewshot FewShot_Examples_v2.csv --out outdir
Conventions: positive class = "Interesting". Majority vote = 2 of 3 runs. All percentages are 0-100.
"""
import argparse, os, difflib, re
import numpy as np, pandas as pd
from scipy.stats import binomtest, chi2

ap = argparse.ArgumentParser()
for a in ["new", "old", "labels", "input", "fewshot", "out"]:
    ap.add_argument(f"--{a}", required=True)
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)
RNG = np.random.default_rng(20261204)
POS = "Interesting"
CONDS = [(m, s) for m in ["llama3.1:8b", "mistral:7b"] for s in ["zero_shot", "few_shot", "chain_of_thought"]]
SHORT = {"zero_shot": "zero", "few_shot": "few", "chain_of_thought": "CoT"}
tables, notes = {}, []

# ---------------------------------------------------------------- helpers
def conf(y, p):
    y, p = np.asarray(y, bool), np.asarray(p, bool)
    return int((y & p).sum()), int((~y & ~p).sum()), int((~y & p).sum()), int((y & ~p).sum())  # TP TN FP FN

def mets(y, p):
    tp, tn, fp, fn = conf(y, p); n = tp + tn + fp + fn
    pr = tp / (tp + fp) if tp + fp else np.nan
    rc = tp / (tp + fn) if tp + fn else np.nan
    f1 = 2 * pr * rc / (pr + rc) if pr == pr and rc == rc and pr + rc else np.nan
    return dict(N=n, TP=tp, TN=tn, FP=fp, FN=fn, Accuracy=100 * (tp + tn) / n if n else np.nan,
                Precision=100 * pr, Recall=100 * rc, F1=100 * f1,
                FPR=100 * fp / (fp + tn) if fp + tn else np.nan)

def wilson(k, n, z=1.96):
    if n == 0: return (np.nan, np.nan)
    ph = k / n; d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d; h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)

def boot_f1(y, p, B=5000):
    y, p = np.asarray(y, bool), np.asarray(p, bool); n = len(y); out = []
    idx = RNG.integers(0, n, size=(B, n))
    yt, pt = y[idx], p[idx]
    tp = (yt & pt).sum(1); fp = (~yt & pt).sum(1); fn = (yt & ~pt).sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        f1 = 2 * tp / (2 * tp + fp + fn)
    f1 = f1[~np.isnan(f1)]
    return 100 * np.percentile(f1, 2.5), 100 * np.percentile(f1, 97.5)

def with_ci(y, p):
    m = mets(y, p); tp, tn, fp, fn = m["TP"], m["TN"], m["FP"], m["FN"]
    m["Acc_CI"] = "%.1f-%.1f" % wilson(tp + tn, m["N"])
    m["Prec_CI"] = "%.1f-%.1f" % wilson(tp, tp + fp) if tp + fp else ""
    m["Rec_CI"] = "%.1f-%.1f" % wilson(tp, tp + fn) if tp + fn else ""
    m["FPR_CI"] = "%.1f-%.1f" % wilson(fp, fp + tn) if fp + tn else ""
    m["F1_CI(boot)"] = "%.1f-%.1f" % boot_f1(y, p)
    return m

def kappa(a, b):
    a, b = np.asarray(a, bool), np.asarray(b, bool); n = len(a)
    po = (a == b).mean(); pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return (po - pe) / (1 - pe), 100 * po

def holm(ps):
    order = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * ps[i]); adj[i] = min(1, run)
    return adj

def mcnemar(c1, c2):
    b = int((c1 & ~c2).sum()); c = int((~c1 & c2).sum())
    pe = binomtest(min(b, c), b + c, 0.5).pvalue if b + c else 1.0
    st = (abs(b - c) - 1) ** 2 / (b + c) if b + c else 0.0
    return b, c, pe, st, chi2.sf(st, 1) if b + c else 1.0

# ---------------------------------------------------------------- load
inp = pd.read_csv(A.input, dtype=str, keep_default_na=False)
lab = pd.read_csv(A.labels, dtype=str, keep_default_na=False)
inp["k"] = inp.Alert_ID.astype(float); lab["k"] = lab.Alert_ID.astype(float)
ev = inp[inp.Split == "evaluation"].merge(lab[["k", "Ground_Truth", "Researcher", "Expert1", "disagree", "gap_row"]], on="k")
assert len(ev) == 188, len(ev)
ev["truth"] = ev.Ground_Truth == POS
ev["level"] = ev["Rule Level"].astype(int)
ev["disagree"] = ev.disagree == "True"; ev["gap_row"] = ev.gap_row == "True"
ev = ev.set_index("k")
tierA = ev.index; tierB = ev.index[~ev.disagree]; tierC = ev.index[~ev.disagree & ~ev.gap_row]
tiers = {"A_all188": tierA, "B_no_disagreements": tierB, "C_no_disagreements_no_gap_rows": tierC}

def load_runs(df, label):
    df = df.copy(); df["k"] = df.Alert_ID.astype(float)
    assert set(df.k) == set(ev.index), f"{label}: alert set differs"
    df["pred"] = df.Verdict == POS
    ok = df.Parse_Success.astype(str) == "True"
    return df, ok

new, new_ok = load_runs(pd.read_csv(A.new, dtype={"Alert_ID": str}, keep_default_na=False), "new")
assert len(new) == 3384 and new_ok.all()
old, old_ok = load_runs(pd.read_excel(A.old, dtype={"Alert_ID": str}), "old")
notes.append(f"New results: {len(new)} rows, {int(new_ok.sum())} parsed. Old results: {len(old)} rows, {int(old_ok.sum())} parsed.")

def votes(df, ok, m, s):
    g = df[(df.Model == m) & (df.Strategy == s) & ok]
    piv = g.pivot(index="k", columns="Run", values="pred").reindex(ev.index)
    n_valid = piv.notna().sum(1); yes = piv.fillna(False).astype(int).sum(1)
    maj = yes * 2 > n_valid          # strict majority of valid runs
    tie = yes * 2 == n_valid
    return piv, maj, tie, n_valid

V = {c: votes(new, new_ok, *c) for c in CONDS}
VO = {c: votes(old, old_ok, *c) for c in CONDS}
for c in CONDS:
    assert V[c][2].sum() == 0
old_ties = {c: int(VO[c][2].sum()) for c in CONDS}
notes.append(f"Old run: alerts with a tied vote after dropping invalid runs: {sum(old_ties.values())}.")
truth = ev.truth

# ---------------------------------------------------------------- 1 single-run and majority vote
rows = []
for c in CONDS:
    piv, maj, tie, nv = V[c]
    for r in [1, 2, 3]:
        m = mets(truth, piv[r].astype(bool)); rows.append(dict(Model=c[0], Strategy=c[1], View=f"Run {r}", **m))
    rows.append(dict(Model=c[0], Strategy=c[1], View="Majority vote", **with_ci(truth, maj)))
t = pd.DataFrame(rows); tables["1_all_metrics"] = t
sr = t[t.View.str.startswith("Run")].groupby(["Model", "Strategy"])[["Accuracy", "Precision", "Recall", "F1", "FPR"]].agg(["mean", "std"]).round(2)
sr.columns = [f"{a}_{b}" for a, b in sr.columns]; tables["2_single_run_mean_sd"] = sr.reset_index()
tables["3_majority_vote_CI"] = t[t.View == "Majority vote"].drop(columns="View").reset_index(drop=True)

# ---------------------------------------------------------------- 2 McNemar within model, Holm within model
rows = []
for model in ["llama3.1:8b", "mistral:7b"]:
    pairs = [("zero_shot", "few_shot"), ("zero_shot", "chain_of_thought"), ("few_shot", "chain_of_thought")]
    part = []
    for s1, s2 in pairs:
        c1 = V[(model, s1)][1] == truth; c2 = V[(model, s2)][1] == truth
        b, c, pe, st, pc = mcnemar(c1, c2)
        a1, a2 = 100 * c1.mean(), 100 * c2.mean()
        part.append(dict(Model=model, S1=s1, S2=s2, Acc_S1=round(a1, 2), Acc_S2=round(a2, 2), Diff_pp=round(a2 - a1, 2),
                         b_S1correct_S2wrong=b, c_S1wrong_S2correct=c, Discordant=b + c,
                         Raw_p_exact=pe, McNemar_chi2_cc=round(st, 3), Raw_p_chi2_cc=pc, OddsRatio_c_over_b=(c / b if b else np.inf)))
    adj = holm([p["Raw_p_exact"] for p in part])
    for p, a in zip(part, adj):
        p["Holm_adj_p"] = a; p["Significant_0.05_after_Holm"] = bool(a < 0.05)
    rows += part
tables["4_mcnemar_new"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 3 consistency
rows = []
for c in CONDS:
    piv, maj, tie, nv = V[c]; same = piv.nunique(axis=1) == 1
    corr = (piv.eq(truth, axis=0)).sum(1)
    rows.append(dict(Model=c[0], Strategy=c[1], Consistency_pct=round(100 * same.mean(), 2),
                     Meets_90pct=bool(100 * same.mean() >= 90),
                     Consistently_correct_n=int((corr == 3).sum()), Consistently_incorrect_n=int((corr == 0).sum()),
                     Inconsistent_n=int(((corr > 0) & (corr < 3)).sum()),
                     Consistently_correct_pct=round(100 * (corr == 3).mean(), 2), Consistently_incorrect_pct=round(100 * (corr == 0).mean(), 2),
                     Inconsistent_pct=round(100 * ((corr > 0) & (corr < 3)).mean(), 2)))
tables["5_consistency"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 4 latency / throughput
rows = []
for c in CONDS:
    g = new[(new.Model == c[0]) & (new.Strategy == c[1])]
    single = g.Inference_Time_s.astype(float)
    vote = g.groupby("k").Inference_Time_s.apply(lambda x: x.astype(float).sum())
    rows.append(dict(Model=c[0], Strategy=c[1], Single_run_mean_s=round(single.mean(), 1), Single_run_max_s=round(single.max(), 1),
                     Single_throughput_alerts_per_h=round(3600 / single.mean(), 1),
                     Majority_vote_mean_s=round(vote.mean(), 1), Majority_vote_throughput_alerts_per_h=round(3600 / vote.mean(), 1)))
tables["6_latency_throughput"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 5 Wazuh rule-level baseline
rows = []
for name, idx in [("A_all188", tierA), ("B_no_disagreements", tierB)]:
    for thr in range(1, 16):
        p = ev.loc[idx, "level"] >= thr
        m = mets(ev.loc[idx, "truth"], p); rows.append(dict(Tier=name, Threshold_level_ge=thr, Common_cutoff=thr in (7, 10, 12), **m))
tables["7_rule_level_baseline"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 6 tiers
rows = []
for name, idx in tiers.items():
    for c in CONDS:
        m = mets(truth.loc[idx], V[c][1].loc[idx]); rows.append(dict(Tier=name, Model=c[0], Strategy=c[1], Positives=int(truth.loc[idx].sum()), **m))
tables["8_label_tiers_majority"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 7 old vs new
rows = []
for c in CONDS:
    mo, mn = VO[c][1], V[c][1]
    co, cn = mo == truth, mn == truth
    b, cc, pe, st, pc = mcnemar(co, cn)
    rows.append(dict(Model=c[0], Strategy=c[1], Old_acc=round(100 * co.mean(), 2), New_acc=round(100 * cn.mean(), 2), Diff_pp=round(100 * (cn.mean() - co.mean()), 2),
                     Old_F1=round(mets(truth, mo)["F1"], 2), New_F1=round(mets(truth, mn)["F1"], 2),
                     b_old_correct_new_wrong=b, c_old_wrong_new_correct=cc, Raw_p_exact=pe,
                     Verdicts_changed_n=int((mo != mn).sum()), Old_ties=old_ties[c]))
t = pd.DataFrame(rows); t["Holm_adj_p(6)"] = holm(t.Raw_p_exact.values); tables["9_old_vs_new"] = t

# ---------------------------------------------------------------- 8 few-shot overlap
fs = pd.read_csv(A.fewshot, dtype=str, keep_default_na=False)
norm = lambda s: re.sub(r"\d+", "#", s.lower()).strip()
sim = pd.DataFrame({fid: [difflib.SequenceMatcher(None, norm(d), norm(x)).ratio() for d in ev["Alert Description"]]
                    for fid, x in zip(fs.Example_ID, fs["Alert Description"])}, index=ev.index)
mx = sim.max(axis=1)
rows = [dict(Example=fid, Max_similarity=round(sim[fid].max(), 3), Eval_alerts_ge_0_80=int((sim[fid] >= .8).sum()), Eval_alerts_ge_0_90=int((sim[fid] >= .9).sum())) for fid in sim]
tables["10_fewshot_overlap_examples"] = pd.DataFrame(rows)
flag = mx >= 0.80
rows = []
for model in ["llama3.1:8b", "mistral:7b"]:
    for s in ["few_shot"]:
        keep = ev.index[~flag]
        rows.append(dict(Model=model, Strategy=s, Flagged_alerts=int(flag.sum()), Kept=len(keep),
                         Acc_all=round(mets(truth, V[(model, s)][1])["Accuracy"], 2),
                         Acc_without_flagged=round(mets(truth.loc[keep], V[(model, s)][1].loc[keep])["Accuracy"], 2),
                         F1_all=round(mets(truth, V[(model, s)][1])["F1"], 2),
                         F1_without_flagged=round(mets(truth.loc[keep], V[(model, s)][1].loc[keep])["F1"], 2)))
tables["11_fewshot_overlap_effect"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 9 confidence (single-run rows)
nn = new.merge(truth.rename("truth").reset_index(), on="k"); nn["correct"] = nn.pred == nn.truth
c9 = nn.groupby(["Model", "Strategy", "Confidence"]).agg(Rows=("correct", "size"), Accuracy=("correct", lambda x: round(100 * x.mean(), 2))).reset_index()
tot = nn.groupby(["Model", "Strategy"]).size().rename("tot").reset_index()
c9 = c9.merge(tot, on=["Model", "Strategy"]); c9["Share_pct"] = round(100 * c9.Rows / c9.tot, 2); tables["12_confidence"] = c9.drop(columns="tot")
rows = []
for c in CONDS:
    g = nn[(nn.Model == c[0]) & (nn.Strategy == c[1])]
    rows.append(dict(Model=c[0], Strategy=c[1], Escalated_if_Low_or_Medium_pct=round(100 * g.Confidence.isin(["Low", "Medium"]).mean(), 2),
                     Escalated_if_Low_pct=round(100 * (g.Confidence == "Low").mean(), 2),
                     Acc_High=round(100 * g[g.Confidence == "High"].correct.mean(), 2) if (g.Confidence == "High").any() else np.nan,
                     Acc_NotHigh=round(100 * g[g.Confidence != "High"].correct.mean(), 2) if (g.Confidence != "High").any() else np.nan))
tables["13_confidence_escalation"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 10 severity reliance
rows = []
for c in CONDS:
    maj = V[c][1]
    corr_lv = round(float(np.corrcoef(ev.level.astype(float), maj.astype(int).values)[0, 1]), 3)
    for thr in (7, 10, 12):
        base = ev.level >= thr
        dis = base != truth
        rows.append(dict(Model=c[0], Strategy=c[1], Threshold=thr, Agree_with_baseline_pct=round(100 * (maj == base).mean(), 2),
                         Alerts_where_baseline_wrong=int(dis.sum()), LLM_acc_there=round(100 * (maj[dis] == truth[dis]).mean(), 2),
                         Baseline_acc_overall=round(100 * (base == truth).mean(), 2), LLM_acc_overall=round(100 * (maj == truth).mean(), 2),
                         Corr_level_vs_LLM_vote=corr_lv))
tables["14_severity_reliance"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 11 per platform
rows = []
for plat in ["Windows", "Linux"]:
    idx = ev.index[ev.Platform == plat]
    for c in CONDS:
        rows.append(dict(Platform=plat, Model=c[0], Strategy=c[1], Positives=int(truth.loc[idx].sum()), **mets(truth.loc[idx], V[c][1].loc[idx])))
tables["15_per_platform_majority"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 12 kappa (locked labels, 196 alerts)
rows = []
for name, d in [("All 196", lab), ("Evaluation 188", lab[lab.Split == "evaluation"]), ("Windows", lab[lab.Platform == "Windows"]), ("Linux", lab[lab.Platform == "Linux"])]:
    k, po = kappa(d.Researcher == POS, d.Expert1 == POS)
    rows.append(dict(Set=name, N=len(d), Observed_agreement_pct=round(po, 2), Cohen_kappa=round(k, 3), Disagreements=int((d.Researcher != d.Expert1).sum()),
                     Researcher_Int_Expert_Not=int(((d.Researcher == POS) & (d.Expert1 != POS)).sum()), Expert_Int_Researcher_Not=int(((d.Researcher != POS) & (d.Expert1 == POS)).sum()),
                     Resolved_to_researcher=int((d.resolved_to == "researcher").sum()), Resolved_to_expert=int((d.resolved_to == "expert").sum())))
tables["16_agreement_kappa"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- 13 CoT compliance
def pre_len(r):
    k = r.rfind('"verdict"'); s = r.rfind("{", 0, k); return s if s > 0 else 0
rows = []; cot = new[new.Strategy == "chain_of_thought"].copy()
cot["json_first"] = cot.Raw_Response.map(pre_len) < 40
jf = cot.groupby(["Model", "Run"]).json_first.sum().unstack().fillna(0).astype(int).reset_index(); jf["Total"] = jf[[1, 2, 3]].sum(1)
tables["17_cot_json_first_counts"] = jf
rows = []
for model in ["llama3.1:8b", "mistral:7b"]:
    c = (model, "chain_of_thought")
    bad = cot[(cot.Model == model) & cot.json_first].k.unique()
    keep = ev.index[~ev.index.isin(bad)]
    all_ = mets(truth, V[c][1]); sub = mets(truth.loc[keep], V[c][1].loc[keep])
    rows.append(dict(Model=model, Alerts_with_json_first_run=len(bad), Kept=len(keep), Acc_all=round(all_["Accuracy"], 2), Acc_excl=round(sub["Accuracy"], 2),
                     F1_all=round(all_["F1"], 2), F1_excl=round(sub["F1"], 2), FPR_all=round(all_["FPR"], 2), FPR_excl=round(sub["FPR"], 2)))
tables["18_cot_compliance_sensitivity"] = pd.DataFrame(rows)

# ---------------------------------------------------------------- write
with pd.ExcelWriter(os.path.join(A.out, "analysis_v3_tables.xlsx")) as xw:
    for k, v in tables.items():
        v.to_excel(xw, sheet_name=k[:31], index=False)
with open(os.path.join(A.out, "analysis_summary.txt"), "w") as f:
    f.write("\n".join(notes) + "\n")
    for k, v in tables.items():
        f.write(f"\n=== {k} ===\n{v.to_string(index=False)}\n")
print("\n".join(notes)); print("tables written:", len(tables))
