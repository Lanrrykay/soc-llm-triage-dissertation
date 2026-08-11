"""
mcnemar_holm_bonferroni.py

McNemar's test with Holm-Bonferroni correction for pairwise prompt
strategy comparisons, per model.

Reproduced from Appendix F.2 of the accompanying dissertation
(Section 3.7.2). Significance testing is performed on Run 1
classifications for each pairwise comparison. The Holm-Bonferroni
correction sorts comparisons by p-value while preserving each
comparison's original row index in the results table, ensuring the
corrected threshold and significance flag are written back to the
correct comparison (this corrects an index-misalignment defect present
in an earlier version of this script — see Section 3.7.2).

NOTE ON SCAFFOLDING: the loading/setup lines below (marked "# --- setup
---") reconstruct the minimal context the core snippet in Appendix F.2
assumes (a results dataframe `df`, a `models` list, and a
`master_sorted` ground-truth dataframe). The comparison and correction
logic itself is reproduced verbatim from the appendix.
"""

import pandas as pd
from scipy.stats import chi2

# --- setup ---------------------------------------------------------------
# df: Classification_Results_Raw.xlsx loaded as a DataFrame, with columns
#     Model, Strategy, Run, Alert_ID, Verdict
# master_sorted: ground-truth reference, one row per alert, sorted to align
#     with df's alert ordering, with a "Ground_Truth" column
#
# df = pd.read_excel("Classification_Results_Raw.xlsx")
# master_sorted = pd.read_excel("Ground_Truth_Master.xlsx").sort_values("Alert_ID")

models = ["llama3.1:8b", "mistral:7b"]
mcnemar_rows = []

# --- F.2: pairwise comparisons -------------------------------------------

pairs = [
    ("zero_shot", "few_shot"),
    ("zero_shot", "chain_of_thought"),
    ("few_shot", "chain_of_thought"),
]

for model in models:
    grp_model = df[df["Model"] == model]
    for (s1, s2) in pairs:
        g1 = grp_model[(grp_model["Strategy"] == s1) & (grp_model["Run"] == 1)].reset_index(drop=True)
        g2 = grp_model[(grp_model["Strategy"] == s2) & (grp_model["Run"] == 1)].reset_index(drop=True)
        gt = master_sorted["Ground_Truth"].values[:min(len(g1), len(g2))]
        p1, p2 = g1["Verdict"].values[:len(gt)], g2["Verdict"].values[:len(gt)]

        b = sum(1 for t, a, b_ in zip(gt, p1, p2) if a == t and b_ != t)
        c = sum(1 for t, a, b_ in zip(gt, p1, p2) if a != t and b_ == t)

        if (b + c) > 0:
            stat = (abs(b - c) - 1) ** 2 / (b + c)
            p_val = 1 - chi2.cdf(stat, df=1)
        else:
            stat, p_val = 0, 1.0

        odds_ratio = round((c / b) if b > 0 else float("inf"), 4) if (b > 0 or c > 0) else None

        mcnemar_rows.append({
            "Model": model, "Strategy_1": s1, "Strategy_2": s2,
            "b (S1 correct, S2 wrong)": b, "c (S1 wrong, S2 correct)": c,
            "McNemar_Statistic": round(stat, 4), "P_Value": round(p_val, 4),
            "Odds_Ratio": odds_ratio,
        })

# --- Holm-Bonferroni correction, applied per model, original index preserved ---

mcnemar_df = pd.DataFrame(mcnemar_rows).reset_index(drop=True)

for model in models:
    idx_list = mcnemar_df[mcnemar_df["Model"] == model].index.tolist()
    if not idx_list:
        continue
    model_sub = mcnemar_df.loc[idx_list].copy()
    model_sub = model_sub.sort_values("P_Value")  # index NOT reset here
    k = len(model_sub)
    thresholds = [round(0.05 / (k - i), 4) for i in range(k)]
    rejected, sigs = False, []
    for i, pval in enumerate(model_sub["P_Value"].values):
        if not rejected and pval <= thresholds[i]:
            sigs.append(True)
        else:
            rejected = True; sigs.append(False)
    for i, orig_idx in enumerate(model_sub.index):
        mcnemar_df.loc[orig_idx, "HB_Threshold"] = thresholds[i]
        mcnemar_df.loc[orig_idx, "Significant_After_HB"] = sigs[i]

# mcnemar_df now contains one row per (model, strategy pair) with the
# McNemar statistic, p-value, odds ratio, Holm-Bonferroni threshold, and
# significance flag reported in Table 4.4 / Table II of the dissertation.
