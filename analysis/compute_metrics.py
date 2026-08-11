"""
compute_metrics.py

Classification metric computation, majority-vote aggregation, and
per-alert decision consistency for the SOC LLM triage experiment.

Reproduced from Appendix F.1 of the accompanying dissertation
(Sections 3.7.1-3.7.2). Operates on the output of pipeline.py
(Classification_Results_Raw.xlsx), joined against a ground-truth
label column ("Ground_Truth") per alert.
"""


def compute_metrics(y_true, y_pred):
    """
    Compute TP/TN/FP/FN and derived classification metrics for one
    model/strategy condition.

    y_true, y_pred: parallel lists of "Interesting" / "Not Interesting"
    """
    tp = sum(1 for t, p in zip(y_true, y_pred) if t == "Interesting" and p == "Interesting")
    tn = sum(1 for t, p in zip(y_true, y_pred) if t == "Not Interesting" and p == "Not Interesting")
    fp = sum(1 for t, p in zip(y_true, y_pred) if t == "Not Interesting" and p == "Interesting")
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == "Interesting" and p == "Not Interesting")
    n  = tp + tn + fp + fn

    accuracy  = round((tp + tn) / n * 100, 2) if n > 0 else 0
    precision = round(tp / (tp + fp) * 100, 2) if (tp + fp) > 0 else 0
    recall    = round(tp / (tp + fn) * 100, 2) if (tp + fn) > 0 else 0
    f1        = round(2 * precision * recall / (precision + recall), 2) if (precision + recall) > 0 else 0
    fpr       = round(fp / (fp + tn) * 100, 2) if (fp + tn) > 0 else 0

    return {
        "TP": tp, "TN": tn, "FP": fp, "FN": fn, "N": n,
        "Accuracy": accuracy, "Precision": precision,
        "Recall": recall, "F1": f1, "FPR": fpr,
    }


def majority_vote(verdicts):
    """Return the modal verdict across repeated runs for one alert."""
    verdicts = [v for v in verdicts if v in ["Interesting", "Not Interesting"]]
    if not verdicts:
        return None
    return max(set(verdicts), key=verdicts.count)


def compute_consistency(run_verdicts):
    """
    Return True if all valid runs for one alert produced an identical
    verdict (decision consistency, Section 3.7.3), else False.
    """
    valid = [v for v in run_verdicts if v in ["Interesting", "Not Interesting"]]
    if len(valid) < 2:
        return None
    return len(set(valid)) == 1
