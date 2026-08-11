# Chain-of-Thought Reasoning Quality — Scoring Guide

Reproduced from Appendix G.3 of the accompanying dissertation.
Used to manually score the 30-alert purposive sample drawn by `audit_cot.py`,
supporting Section 3.7.3 (methodology) and Section 4.5 (results).

| Dimension | Score | Criterion |
|---|---|---|
| Relevance | 1 – Pass | Reasoning addresses the observable evidence in the alert description |
| Relevance | 0 – Fail | Reasoning ignores or misrepresents the alert content |
| Coherence | 1 – Pass | Reasoning is internally consistent and the verdict follows logically from the four steps |
| Coherence | 0 – Fail | Reasoning contradicts itself or the verdict does not follow from the stated steps |
| Grounding | 1 – Pass | All specific details cited in the reasoning are present in the alert description |
| Grounding | 0 – Fail | Reasoning cites specific details not present in the alert description (hallucination) |
| Hallucination | Yes | Marked where Grounding Score = 0 (model fabricated evidence) |
| Hallucination | No | Marked where Grounding Score = 1 (all cited evidence is real) |

**Table G.1**: Scoring criteria applied during the Chain-of-Thought reasoning quality audit.
