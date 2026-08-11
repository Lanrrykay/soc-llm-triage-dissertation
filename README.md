# SOC LLM Alert Triage — Supporting Code

This repository contains the complete source code supporting the MRes dissertation:

**"Prompt Engineering Strategies for LLM-Based SOC Alert Triage: A Comparative Study for Resource-Constrained SME Environments"**
Elijah — MRes Cybersecurity, University of Wolverhampton

It is reproduced verbatim from the dissertation's appendices (D–G) so it can be run, inspected, and cited independently of the document itself.

## What this code does

Compares zero-shot, few-shot, and Chain-of-Thought prompting across two locally deployed open-source LLMs (Llama 3.1 8B, Mistral 7B) for classifying Wazuh SIEM alerts as "Interesting" or "Not Interesting" — i.e. automating the first pass of SOC Tier-1 alert triage. Full methodology is in the dissertation; this repo is the implementation referenced by Sections 3.6–3.7 and Appendices D–G.

## Structure

```
├── pipeline/
│   └── pipeline.py                  # Main classification pipeline (Appendix E)
│                                     # Submits alerts to Ollama, records verdicts,
│                                     # supports checkpointed/resumable runs.
│
├── prompts/
│   ├── zero_shot_prompt.txt         # Appendix D.1 — SYSTEM_SIMPLE
│   ├── few_shot_prompt_template.txt # Appendix D.2 — few-shot structure
│   └── chain_of_thought_prompt.txt  # Appendix D.3 — SYSTEM_COT
│
├── analysis/
│   ├── compute_metrics.py           # Appendix F.1 — accuracy/precision/recall/
│   │                                 # F1/FPR, majority vote, decision consistency
│   └── mcnemar_holm_bonferroni.py   # Appendix F.2 — significance testing
│
└── audit/
    ├── audit_cot.py                 # Appendix G.1–G.2 — stratified sampling for
    │                                 # the 30-alert reasoning-quality audit
    └── SCORING_GUIDE.md             # Appendix G.3 — manual scoring rubric
```

## Running the pipeline

Requires a local [Ollama](https://ollama.com) installation with `llama3.1:8b` and `mistral:7b` pulled, plus:

```bash
pip install requests pandas openpyxl scipy
```

Before running, paste the full prompt text from `prompts/zero_shot_prompt.txt` and `prompts/chain_of_thought_prompt.txt` into the `SYSTEM_SIMPLE` and `SYSTEM_COT` constants at the top of `pipeline/pipeline.py`, and set `DATA_PATH` to a directory containing your alert dataset (see Section 3.5 of the dissertation for the dataset generation and labelling protocol).

```bash
python pipeline/pipeline.py --model llama3.1:8b --strategy zero_shot
python pipeline/pipeline.py --model llama3.1:8b --strategy few_shot
python pipeline/pipeline.py --model llama3.1:8b --strategy chain_of_thought
python pipeline/pipeline.py --model mistral:7b  --strategy zero_shot
python pipeline/pipeline.py --model mistral:7b  --strategy few_shot
python pipeline/pipeline.py --model mistral:7b  --strategy chain_of_thought
```

Each command runs 3 repeated passes over the full alert set (`RUNS = 3`) and writes incrementally to `Classification_Results_Raw.xlsx`, so an interrupted run can simply be re-launched — completed (model, strategy, run, alert) combinations are skipped automatically.

## Analysing results

`analysis/compute_metrics.py` provides the metric functions used to score each condition and aggregate the three repeated runs into a majority-vote verdict per alert. `analysis/mcnemar_holm_bonferroni.py` reproduces the pairwise significance testing (McNemar's test, Holm-Bonferroni corrected) reported in the dissertation's results chapter. Both scripts assume a loaded results DataFrame as described in their docstrings — see the dissertation, Section 3.7, for the full experimental and statistical design.

## Reasoning quality audit

`audit/audit_cot.py` draws the stratified 30-alert sample (balanced by model and ground-truth label) used for the manual Chain-of-Thought reasoning audit. `audit/SCORING_GUIDE.md` is the rubric used to score each sampled response for relevance, coherence, and grounding (hallucination detection).

## Provenance note

This code is transcribed directly from the dissertation's appendices, which reproduce it in full for reproducibility. A small amount of orienting scaffolding (docstrings, and minimal `df`/`models` setup context) has been added around two snippets (`mcnemar_holm_bonferroni.py`, `audit_cot.py`) that were originally presented as excerpts assuming a preloaded results DataFrame — this is noted explicitly in each file's docstring, and the executable logic itself is unchanged from the dissertation text.

## Citation

If referencing this code, please cite the dissertation:

> Elijah, "Prompt Engineering Strategies for LLM-Based SOC Alert Triage: A Comparative Study for Resource-Constrained SME Environments," MRes dissertation, University of Wolverhampton, 2026.

## License

Add a license here before making this repository public (e.g. MIT for permissive reuse, or leave unlicensed / all-rights-reserved if you'd rather control reuse — see the "choosing a license" note in the setup guide).
