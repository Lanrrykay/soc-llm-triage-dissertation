"""reparse_smoke.py - re-apply the parser in pipeline_v3.py to the stored raw responses. No model calls.
Usage: python reparse_smoke.py Smoke_Results.csv"""
import sys, pandas as pd, pipeline_v3 as p
d = pd.read_csv(sys.argv[1], dtype={"Alert_ID": str}, keep_default_na=False)
res = [p.parse_response(r) for r in d.Raw_Response]
d["ok_now"] = [x[0] is not None for x in res]; d["status_now"] = [x[1][:60] for x in res]
print(d.groupby(["Model", "Strategy"]).agg(rows=("ok_now", "size"), parsed_before=("Parse_Success", "sum"), parsed_now=("ok_now", "sum")).to_string())
chg = d[(d.ok_now) & (d.Parse_Success.astype(str) != "True")]
print("\nRescued by the fix:", len(chg)); print("Still failing:", int((~d.ok_now).sum()))
bad = d[d.Parse_Success.astype(str) == "True"]; bad = bad[[(p.parse_response(r)[0] or {}).get("verdict") != v for r, v in zip(bad.Raw_Response, bad.Verdict)]]
print("Rows whose verdict CHANGED under the new parser (must be 0):", len(bad))
