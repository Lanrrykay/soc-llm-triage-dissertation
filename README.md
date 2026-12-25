# Prompt strategies for LLM-based SOC Tier-1 alert triage — data, code and results

Companion repository for "Optimising SOC Tier-1 Alert Triage Using LLMs: A Comparative Evaluation of Prompt Strategies for LLM-Based Triage in SME Environments".

## Study in brief
- Wazuh 4.7.5 alerts from Windows 10 and Ubuntu endpoints during CALDERA 5.0 adversary emulation.
- 196 labelled alerts (96 Interesting, 100 Not Interesting): 8 few-shot examples and 188 evaluation alerts.
- Two local models through Ollama (Llama 3.1 8B and Mistral 7B, both Q4_K_M), three prompt strategies (zero-shot, few-shot, chain-of-thought), three runs each: 188 x 2 x 3 x 3 = 3,384 classifications.
- Settings: temperature 0.2, top_p 0.9, top_k 40, num_ctx 4096, num_predict 256 (zero-shot, few-shot) and 900 (CoT), seed = run number.

## Layout
| Folder | Content |
|---|---|
| `data/` | `Classification_Input_LLM.csv` (the 196 records the models received, verdict columns removed), `FewShot_Examples.csv` (the 8 examples), `Ground_Truth_locked.csv` (final labels, split, rater agreement), `Labels_and_Metadata.csv` (labels with rule level, timestamp and rule metadata for every alert) |
| `prompts/` | zero-shot and CoT system prompts; `All_Prompts.md` holds all three, including the few-shot template |
| `pipeline/` | `pipeline.py` (classification pipeline), `build_inputs.py`, smoke tests |
| `analysis/` | `analysis.py` (metrics, McNemar tests with Holm correction, consistency and latency tables) |
| `wazuh_rules/` | custom Wazuh detection rules used in the lab (unchanged from the earlier release) |
| `results/` | `Classification_Results_3384.csv` (all raw responses, verdicts, tokens and latency), analysis tables and summary |
| `audit/` | CoT reasoning audit sheet (30 responses; relevance, coherence, grounding, hallucination; consensus scores) and its scoring script |

## Reproducing the classification
```
ollama pull llama3.1:8b
ollama pull mistral:7b
cd pipeline
python pipeline.py --model llama3.1:8b --strategy zero_shot
python pipeline.py --model llama3.1:8b --strategy few_shot
python pipeline.py --model llama3.1:8b --strategy chain_of_thought
# repeat for mistral:7b; each command makes three runs per evaluation alert
```
Results are written to `results/Classification_Results_rerun.csv` and the run is resumable.

## Anonymisation
User names, the Windows host name and the Linux host name that appeared in the original alerts were replaced by neutral names (`labuser`, `WINUSER`, `WIN-LAB01`, `labhost`). The reported results were produced on the unreplaced text, so a rerun on these files can differ slightly from the reported verdicts. The verdicts, scores and latencies in `results/` are the as-run values.

## Notes
- Eight records carry the generic rule description "See alert description"; each still has a rule level, timestamp and a full enriched alert description.
- Labels were settled by CALDERA correlation, with agreement measured before reconciliation (Cohen's kappa 0.408).
