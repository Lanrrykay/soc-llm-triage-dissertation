"""
pipeline.py

LLM-based SOC alert triage classification pipeline.

Submits alert descriptions to a locally hosted Ollama model under one of
three prompting strategies (zero-shot, few-shot, Chain-of-Thought) and
records the resulting classification, run by run, with checkpoint-based
resumption so an interrupted run can be restarted without repeating
completed work.

Reproduced from Appendix E of the accompanying dissertation:
"Prompt Engineering Strategies for LLM-Based SOC Alert Triage:
A Comparative Study for Resource-Constrained SME Environments"
(Sections 3.6.1-3.6.4, Appendix D-E).

Usage:
    python pipeline.py --model llama3.1:8b --strategy zero_shot
    python pipeline.py --model mistral:7b  --strategy chain_of_thought

The full system prompts (SYSTEM_SIMPLE and SYSTEM_COT) are reproduced
verbatim in Appendix D / prompts/ of this repository and should be pasted
into the two placeholders below before running.
"""

import requests
import json
import re
import time
import argparse
import os
import pandas as pd
from datetime import datetime

# ---------------------------------------------------------------------------
# E.1 — Configuration and System Prompts
# ---------------------------------------------------------------------------

DATA_PATH    = r"<path to dataset directory>"
INPUT_FILE   = os.path.join(DATA_PATH, "Classification_Input_LLM.xlsx")
FEWSHOT_FILE = os.path.join(DATA_PATH, "FewShot_Examples.xlsx")
RESULTS_FILE = os.path.join(DATA_PATH, "Classification_Results_Raw.xlsx")

OLLAMA_URL = "http://localhost:11434/api/generate"
RUNS = 3

TIMEOUTS = {
    "llama3.1:8b": {"zero_shot": 120, "few_shot": 180, "chain_of_thought": 600},
    "mistral:7b":  {"zero_shot": 120, "few_shot": 180, "chain_of_thought": 300},
}

# Note: these options are defined but NOT passed in the request payload in
# call_ollama() below (see E.4) — inference proceeded under Ollama's default
# sampling configuration for each model. Kept here to document the intended
# configuration referenced in Section 3.6.1.
OLLAMA_OPTIONS = {
    "temperature": 0.2, "num_ctx": 4096,
}

# Full text reproduced in prompts/zero_shot_prompt.txt (Appendix D.1)
SYSTEM_SIMPLE = """[Reproduced in full in prompts/zero_shot_prompt.txt — Appendix D.1]"""

# Full text reproduced in prompts/chain_of_thought_prompt.txt (Appendix D.3)
SYSTEM_COT = """[Reproduced in full in prompts/chain_of_thought_prompt.txt — Appendix D.3]"""


# ---------------------------------------------------------------------------
# E.2 — Prompt Construction Functions
# ---------------------------------------------------------------------------

def build_zero_shot(alert_desc):
    return SYSTEM_SIMPLE + "\n\nAlert Description:\n" + alert_desc


def build_few_shot(alert_desc, fs_df):
    examples = "\n\nHere are examples of correctly classified alerts:\n"
    for _, row in fs_df.iterrows():
        ex_json = json.dumps({
            "verdict": row["Label"],
            "confidence": "High",
            "reason": str(row["Selection_Rationale"])[:120],
            "evidence": str(row["Alert_Description"])[:80]
        }, indent=2)
        examples += f"\nAlert Description:\n{row['Alert_Description']}\n\nResponse:\n{ex_json}\n"
    return SYSTEM_SIMPLE + examples + "\n\nNow classify this alert.\n\nAlert Description:\n" + alert_desc


def build_cot(alert_desc):
    return SYSTEM_COT + "\n\nAlert Description:\n" + alert_desc


# ---------------------------------------------------------------------------
# E.3 — Response Parsing
# ---------------------------------------------------------------------------

def parse_response(raw):
    try:
        start = raw.rfind("{")
        end   = raw.rfind("}") + 1
        if start == -1 or end == 0:
            return None, "NO_JSON_FOUND"
        json_part = raw[start:end]
        json_clean = re.sub(
            r'(?<!\\)\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})',
            r'\\\\', json_part
        )
        parsed = json.loads(json_clean)
        verdict = parsed.get("verdict", "").strip()
        if verdict not in ["Interesting", "Not Interesting"]:
            return None, f"INVALID_VERDICT: {verdict}"
        return parsed, "OK"
    except json.JSONDecodeError as e:
        return None, f"JSON_ERROR: {str(e)[:80]}"


# ---------------------------------------------------------------------------
# E.4 — Ollama API Call
# ---------------------------------------------------------------------------
# No sampling parameters (temperature, top_p, or context window) are passed
# in the request payload. Inference therefore proceeded under Ollama's
# default configuration for each model (see Section 3.6.1).

def call_ollama(model, prompt, timeout):
    try:
        response = requests.post(
            OLLAMA_URL,
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=timeout
        )
        if response.status_code != 200:
            return None, f"HTTP_{response.status_code}"
        raw = response.json().get("response", "").strip()
        return raw, "OK"
    except requests.exceptions.Timeout:
        return None, "TIMEOUT"
    except requests.exceptions.ConnectionError:
        return None, "CONNECTION_ERROR"
    except Exception as e:
        return None, f"ERROR: {str(e)[:80]}"


# ---------------------------------------------------------------------------
# E.5 — Checkpointing and Result Persistence
# ---------------------------------------------------------------------------

def load_existing_results():
    if os.path.exists(RESULTS_FILE):
        try:
            df = pd.read_excel(RESULTS_FILE)
            print(f"Checkpoint: {len(df)} existing results found.")
            return df
        except Exception:
            return pd.DataFrame()
    return pd.DataFrame()


def already_done(existing_df, alert_id, model, strategy, run):
    if existing_df.empty:
        return False
    mask = (
        (existing_df["Alert_ID"].astype(str) == str(alert_id)) &
        (existing_df["Model"] == model) &
        (existing_df["Strategy"] == strategy) &
        (existing_df["Run"] == run)
    )
    return mask.any()


def save_result(row_data):
    if os.path.exists(RESULTS_FILE):
        existing = pd.read_excel(RESULTS_FILE)
        updated  = pd.concat([existing, pd.DataFrame([row_data])], ignore_index=True)
    else:
        updated = pd.DataFrame([row_data])
    updated.to_excel(RESULTS_FILE, index=False)


# ---------------------------------------------------------------------------
# E.6 — Main Execution Loop
# ---------------------------------------------------------------------------
# Accepts a model and strategy via command-line arguments, executes three
# repeated runs across all alerts in the evaluation dataset, and writes each
# classification result to the results file incrementally.

def main():
    parser = argparse.ArgumentParser(description="SOC LLM Triage Pipeline")
    parser.add_argument("--model",    required=True, choices=["llama3.1:8b", "mistral:7b"])
    parser.add_argument("--strategy", required=True, choices=["zero_shot", "few_shot", "chain_of_thought"])
    args = parser.parse_args()
    model, strategy = args.model, args.strategy
    timeout = TIMEOUTS[model][strategy]

    input_df    = pd.read_excel(INPUT_FILE)
    fs_df       = pd.read_excel(FEWSHOT_FILE)
    existing_df = load_existing_results()
    total       = len(input_df) * RUNS
    completed = skipped = errors = 0

    for run in range(1, RUNS + 1):
        for idx, alert_row in input_df.iterrows():
            alert_id   = alert_row["Alert_ID"]
            platform   = alert_row["Platform"]
            alert_desc = alert_row["Alert_Description"]

            if already_done(existing_df, alert_id, model, strategy, run):
                skipped += 1; completed += 1; continue

            if strategy == "zero_shot":
                prompt = build_zero_shot(alert_desc)
            elif strategy == "few_shot":
                prompt = build_few_shot(alert_desc, fs_df)
            else:
                prompt = build_cot(alert_desc)

            t0 = time.time()
            raw, api_status = call_ollama(model, prompt, timeout)
            inference_time  = round(time.time() - t0, 1)

            if api_status == "OK" and raw:
                parsed, parse_status = parse_response(raw)
            else:
                parsed, parse_status = None, api_status

            if parsed:
                verdict, confidence = parsed.get("verdict", "PARSE_ERROR"), parsed.get("confidence", "")
                reason, evidence = parsed.get("reason", ""), parsed.get("evidence", "")
                success = True
            else:
                verdict, confidence, reason, evidence = parse_status, "", "", ""
                success = False; errors += 1

            save_result({
                "Alert_ID": str(alert_id), "Platform": platform, "Alert_Description": alert_desc,
                "Model": model, "Strategy": strategy, "Run": run,
                "Verdict": verdict, "Confidence": confidence, "Reason": reason, "Evidence": evidence,
                "Parse_Success": success, "Raw_Response": (raw or "")[:500],
                "Inference_Time_s": inference_time,
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            completed += 1

    print(f"Done. Completed: {completed}/{total}  Skipped (checkpoint): {skipped}  Errors: {errors}")


if __name__ == "__main__":
    main()
