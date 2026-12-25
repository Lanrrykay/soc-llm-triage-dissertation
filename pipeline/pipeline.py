"""
pipeline.py - classification pipeline used for the reported runs
SOC alert triage with information parity (fixed generation settings).

The model receives the same fields the human labellers saw on the labelling
sheet (verdict columns removed): Alert ID, Timestamp, Platform, Rule Level,
Rule Description, MITRE Technique, enriched Alert Description, and the
platform-specific command fields. Fields with no value are shown as "none".

Sampling options are now SENT with every request (v1 did not send them).
Results go to a CSV (append-only) with full raw responses and token counts.

Usage:  python pipeline.py --model llama3.1:8b --strategy zero_shot
"""
import argparse, csv, json, os, re, time
from datetime import datetime
import pandas as pd, requests

HERE = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE    = os.path.join(HERE, "..", "data", "Classification_Input_LLM.csv")
FEWSHOT_FILE  = os.path.join(HERE, "..", "data", "FewShot_Examples.csv")
RESULTS_FILE  = os.path.join(HERE, "..", "results", "Classification_Results_rerun.csv")
OLLAMA = "http://localhost:11434"
RUNS = 3
TIMEOUTS = {"llama3.1:8b": {"zero_shot": 120, "few_shot": 180, "chain_of_thought": 600},
            "mistral:7b":  {"zero_shot": 120, "few_shot": 180, "chain_of_thought": 300}}
BASE_OPTIONS = {"temperature": 0.2, "num_ctx": 4096, "top_p": 0.9, "top_k": 40}   # sent in every request
NUM_PREDICT = {"zero_shot": 256, "few_shot": 256, "chain_of_thought": 900}        # output cap; CoT value to be confirmed by pilot
KEEP_ALIVE = "30m"
def options_for(strategy, run):
    return {**BASE_OPTIONS, "seed": run, "num_predict": NUM_PREDICT[strategy]}

FIELDS = {  # order shown to the model; platform decides which command fields apply
    "common":  ["Alert_ID", "Timestamp", "Platform", "Rule Level", "Rule Description", "MITRE Technique"],
    "Windows": ["Command Line"],
    "Linux":   ["Audit Command", "Exec Arguments", "Sudo Command"],
}
LABEL = {"Alert_ID": "Alert ID"}

def _read(name):
    return open(os.path.join(HERE, "prompts", name), encoding="utf-8").read().strip()

def render_alert(row):
    """Same fields as the labelling sheet, platform-specific ones only for that platform."""
    keys = FIELDS["common"] + FIELDS[row["Platform"]]
    val = lambda k: (str(row.get(k, "")).strip() if pd.notna(row.get(k, "")) and str(row.get(k, "")).strip() else "none")
    lines = [f"{LABEL.get(k, k)}: {val(k)}" for k in keys]
    lines.append(f"Alert Description: {val('Alert Description')}")
    return "\n".join(lines)

def build_zero_shot(row): return _read("zero_shot_prompt.txt") + "\n\nAlert Record:\n" + render_alert(row)
def build_cot(row):       return _read("chain_of_thought_prompt.txt") + "\n\nAlert Record:\n" + render_alert(row)

def build_few_shot(row, fs):
    ex = "\n\nHere are examples of correctly classified alerts:\n"
    for _, e in fs.iterrows():
        resp = json.dumps({"verdict": e["Label"], "confidence": e["Example_Confidence"],
                           "reason": e["Example_Reason"], "evidence": e["Example_Evidence"]}, indent=2)
        ex += f"\nAlert Record:\n{render_alert(e)}\n\nResponse:\n{resp}\n"
    return _read("zero_shot_prompt.txt") + ex + "\n\nNow classify this alert.\n\nAlert Record:\n" + render_alert(row)

def parse_response(raw):
    try:
        # Anchor on the last "verdict" key, then take the nearest "{" before it. Using the last "{" in the
        # response breaks when a quoted command line in "evidence" contains braces (e.g. PowerShell "try {").
        k = raw.rfind('"verdict"')
        s = raw.rfind("{", 0, k) if k != -1 else raw.rfind("{")
        e = raw.rfind("}") + 1
        if s == -1 or e == 0: return None, "NO_JSON_FOUND"
        j = re.sub(r'(?<!\\)\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})', r'\\\\', raw[s:e])
        p = json.loads(j); v = p.get("verdict", "").strip()
        if v not in ("Interesting", "Not Interesting"): return None, f"INVALID_VERDICT: {v}"
        return p, "OK"
    except json.JSONDecodeError as ex:
        return None, f"JSON_ERROR: {str(ex)[:80]}"

def call_ollama(model, prompt, timeout, options):
    try:
        r = requests.post(f"{OLLAMA}/api/generate", timeout=timeout,
                          json={"model": model, "prompt": prompt, "stream": False, "keep_alive": KEEP_ALIVE, "options": options})
        if r.status_code != 200: return None, f"HTTP_{r.status_code}", {}
        j = r.json()
        return j.get("response", "").strip(), "OK", {"prompt_tokens": j.get("prompt_eval_count"), "output_tokens": j.get("eval_count"), "done_reason": j.get("done_reason")}
    except requests.exceptions.Timeout: return None, "TIMEOUT", {}
    except requests.exceptions.ConnectionError: return None, "CONNECTION_ERROR", {}
    except Exception as ex: return None, f"ERROR: {str(ex)[:80]}", {}

def model_info(model):
    try:
        j = requests.post(f"{OLLAMA}/api/show", json={"model": model}, timeout=30).json()
        d = j.get("details", {})
        return {"family": d.get("family"), "params": d.get("parameter_size"), "quant": d.get("quantization_level"), "digest": j.get("digest")}
    except Exception: return {}

def done_keys():
    if not os.path.exists(RESULTS_FILE): return set()
    d = pd.read_csv(RESULTS_FILE, dtype=str)
    return set(zip(d.Alert_ID, d.Model, d.Strategy, d.Run))

COLS = ["Alert_ID","Platform","Model","Strategy","Run","Verdict","Confidence","Reason","Evidence",
        "Parse_Success","Status","Raw_Response","Inference_Time_s","Prompt_Tokens","Output_Tokens","Done_Reason","Seed","Num_Predict","Timestamp"]
def save(row):
    new = not os.path.exists(RESULTS_FILE)
    with open(RESULTS_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if new: w.writeheader()
        w.writerow(row)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=list(TIMEOUTS))
    ap.add_argument("--strategy", required=True, choices=["zero_shot", "few_shot", "chain_of_thought"])
    ap.add_argument("--dry-run", action="store_true", help="print first prompt and stop")
    ap.add_argument("--input", default=INPUT_FILE, help="input CSV (default: full 196-row file)")
    ap.add_argument("--results", default=None, help="results CSV (default: Classification_Results_Raw_v3.csv)")
    ap.add_argument("--limit", type=int, default=None, help="only the first N evaluation alerts")
    ap.add_argument("--runs", type=int, default=RUNS)
    ap.add_argument("--ids-file", default=None, help="text file of Alert_IDs to run (one per line)")
    a = ap.parse_args()
    global RESULTS_FILE
    if a.results: RESULTS_FILE = a.results
    df = pd.read_csv(a.input, dtype=str, keep_default_na=False)
    df = df[df["Split"] == "evaluation"].reset_index(drop=True)
    if a.ids_file: df = df[df["Alert_ID"].isin(open(a.ids_file).read().split())].reset_index(drop=True)
    if a.limit: df = df.head(a.limit)
    fs = pd.read_csv(FEWSHOT_FILE, dtype=str, keep_default_na=False)
    build = {"zero_shot": lambda r: build_zero_shot(r), "chain_of_thought": lambda r: build_cot(r),
             "few_shot": lambda r: build_few_shot(r, fs)}[a.strategy]
    if a.dry_run:
        p = build(df.iloc[0]); print(p); print("\nchars:", len(p)); return
    try: ver = requests.get(f"{OLLAMA}/api/version", timeout=10).json().get("version")
    except Exception: ver = None
    print("ollama version:", ver); print("model info:", model_info(a.model)); print("options (seed = run no.):", options_for(a.strategy, 1))
    done = done_keys(); timeout = TIMEOUTS[a.model][a.strategy]
    for run in range(1, a.runs + 1):
        for _, r in df.iterrows():
            if (r["Alert_ID"], a.model, a.strategy, str(run)) in done: continue
            t0 = time.time(); raw, st, meta = call_ollama(a.model, build(r), timeout, options_for(a.strategy, run))
            dt = round(time.time() - t0, 1)
            parsed, ps = parse_response(raw) if st == "OK" and raw else (None, st)
            save({"Alert_ID": r["Alert_ID"], "Platform": r["Platform"], "Model": a.model, "Strategy": a.strategy,
                  "Run": run, "Verdict": parsed["verdict"] if parsed else ps,
                  "Confidence": parsed.get("confidence", "") if parsed else "",
                  "Reason": parsed.get("reason", "") if parsed else "", "Evidence": parsed.get("evidence", "") if parsed else "",
                  "Parse_Success": bool(parsed), "Status": ("TRUNCATED" if meta.get("done_reason") == "length" and not parsed else ps), "Raw_Response": raw or "",
                  "Inference_Time_s": dt, "Prompt_Tokens": meta.get("prompt_tokens"), "Output_Tokens": meta.get("output_tokens"), "Done_Reason": meta.get("done_reason"), "Seed": run, "Num_Predict": NUM_PREDICT[a.strategy],
                  "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
if __name__ == "__main__": main()
