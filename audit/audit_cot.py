"""
audit_cot.py

Stratified purposive sampling for the 30-alert Chain-of-Thought
reasoning quality audit.

Reproduced from Appendix G.1-G.2 of the accompanying dissertation
(Section 3.7.3, results reported in Section 4.5). Draws a stratified
sample from Run 1 Chain-of-Thought classifications, balanced by model
and ground-truth label:
  - Llama 3.1 8B:  8 Interesting, 7 Not Interesting
  - Mistral 7B:    7 Interesting, 8 Not Interesting

Sampling uses a fixed random seed (42) for reproducibility. No response
regeneration is required — the script samples directly from the full,
untruncated Raw_Response field already stored in
Classification_Results_Raw.xlsx by pipeline.py, joined to ground truth
by Alert_ID.

NOTE ON SCAFFOLDING: `df` (the loaded results dataframe) is assumed to
already exist, e.g.:

    df = pd.read_excel("Classification_Results_Raw.xlsx")
    df = df.merge(ground_truth_df[["Alert_ID", "Ground_Truth"]], on="Alert_ID")

The sampling logic itself is reproduced verbatim from Appendix G.1.
"""

import random
import pandas as pd

# --- G.1: Purposive Sampling Procedure ------------------------------------

cot = df[
    (df["Strategy"] == "chain_of_thought") &
    (df["Parse_Success"] == True) &
    (df["Run"] == 1)
].reset_index(drop=True)

random.seed(42)

llama_int   = cot[(cot["Model"] == "llama3.1:8b") & (cot["Ground_Truth"] == "Interesting")].sample(n=8, random_state=42)
llama_not   = cot[(cot["Model"] == "llama3.1:8b") & (cot["Ground_Truth"] == "Not Interesting")].sample(n=7, random_state=42)
mistral_int = cot[(cot["Model"] == "mistral:7b")  & (cot["Ground_Truth"] == "Interesting")].sample(n=7, random_state=42)
mistral_not = cot[(cot["Model"] == "mistral:7b")  & (cot["Ground_Truth"] == "Not Interesting")].sample(n=8, random_state=42)

selected = pd.concat([llama_int, llama_not, mistral_int, mistral_not], ignore_index=True)
selected = selected.sort_values(["Model", "Ground_Truth"]).reset_index(drop=True)
selected["Audit_ID"] = [f"AUD-{i+1:02d}" for i in range(len(selected))]

# selected now holds the 30 alerts (with full Raw_Response text) for manual
# scoring against the Relevance / Coherence / Grounding rubric in
# Appendix G.3 of the dissertation.
