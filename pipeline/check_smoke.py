"""check_smoke.py - pass/fail check of a smoke-test results CSV. Reads NO labels, reports NO accuracy.
Usage: python check_smoke.py Smoke_Results.csv"""
import sys, pandas as pd
d = pd.read_csv(sys.argv[1], dtype={"Alert_ID": str})
NUM_CTX = 4096
d["total_tokens"] = d.Prompt_Tokens.fillna(0) + d.Output_Tokens.fillna(0)
rows = []
for (m, s), g in d.groupby(["Model", "Strategy"]):
    rows.append({"model": m, "strategy": s, "rows": len(g),
        "parsed": int(g.Parse_Success.sum()),
        "truncated": int((g.Status == "TRUNCATED").sum()),
        "done_length": int((g.Done_Reason == "length").sum()),
        "timeouts": int((g.Status == "TIMEOUT").sum()),
        "max_prompt_tok": int(g.Prompt_Tokens.max()), "max_output_tok": int(g.Output_Tokens.max()),
        "max_total_tok": int(g.total_tokens.max()), "max_time_s": g.Inference_Time_s.max(),
        "seed_ok": bool((g.Seed == g.Run).all())})
t = pd.DataFrame(rows); pd.set_option("display.width", 250); print(t.to_string(index=False))
fail = []
for r in rows:
    k = f"{r['model']}/{r['strategy']}"
    if r["truncated"] or r["done_length"]: fail.append(f"{k}: response hit the output cap")
    if r["timeouts"]: fail.append(f"{k}: timeout")
    if r["max_total_tok"] > 0.85 * NUM_CTX: fail.append(f"{k}: tokens within 15% of the {NUM_CTX} window")
    if r["parsed"] < r["rows"]: fail.append(f"{k}: {r['rows']-r['parsed']} unparsed (check Status/Raw_Response)")
    if not r["seed_ok"]: fail.append(f"{k}: seed does not equal run number")
cot = d[d.Strategy == "chain_of_thought"]
if len(cot): print(f"\nCoT output tokens: max {int(cot.Output_Tokens.max())}; suggested cap = {int(cot.Output_Tokens.max()*1.25)+1} (25% above the longest)")
print("\nRESULT:", "PASS" if not fail else "FAIL"); [print(" -", f) for f in fail]
