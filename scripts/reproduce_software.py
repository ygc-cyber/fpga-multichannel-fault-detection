"""Recompute the ADC experiment from the supplied selected solver waveforms."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path, PurePosixPath

import numpy as np


NODES = ("/net039", "/net010", "/net09", "/net08")
METHODS = ("Envelope-L1", "Envelope-peak", "Mean-L1")
BITS = (6, 8, 10, 12, 14, 16)
SAMPLES = 256
TOTAL = SAMPLES * len(NODES)
TIME = np.linspace(0.0, 15e-9, SAMPLES)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_waveforms(source):
    # Assigning an existing timestamp keeps its last solver value.
    points = defaultdict(lambda: [dict() for _ in NODES])
    row_counts = defaultdict(int)
    columns = [(f"{node} X", f"{node} Y") for node in NODES]
    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            case = row["source_case"]
            row_counts[case] += 1
            for node, (tx, vy) in enumerate(columns):
                if row[tx] and row[vy]:
                    points[case][node][float(row[tx])] = float(row[vy])
    result = {}
    for case, nodes in points.items():
        aligned = []
        for node in nodes:
            timestamps = sorted(node)
            aligned.append(np.interp(TIME, timestamps, [node[t] for t in timestamps]))
        result[case] = np.array(aligned)
    return result, row_counts


def partition(catalog, row_counts):
    if len(set(row["record_id"] for row in catalog)) != len(catalog):
        raise ValueError("The case catalogue includes repeated identifiers.")
    if set(row["record_id"] for row in catalog) != set(row_counts):
        raise ValueError("Catalogued and available waveform identifiers differ.")
    for row in catalog:
        if row_counts[row["record_id"]] != int(row["original_points"]):
            raise ValueError(f"Unexpected source count for {row['record_id']}")
    healthy = sorted(
        (row for row in catalog if row["temperature_C"]),
        key=lambda row: float(row["temperature_C"]),
    )
    faults = sorted(
        (row for row in catalog if "/shorttrans/" in row["path"]),
        key=lambda row: row["path"],
    )
    calibration, test_healthy = healthy[::2], healthy[1::2]
    test = test_healthy + faults
    if (len(calibration), len(test_healthy), len(faults)) != (18, 17, 45):
        raise ValueError("Unexpected numbers of calibration, healthy and fault cases.")
    if any(row["split"] != "calibration" for row in calibration) or any(
        row["split"] != "test" for row in test
    ):
        raise ValueError("Recomputed partition disagrees with the source catalogue.")
    return calibration, test, np.r_[np.zeros(len(test_healthy), int), np.ones(len(faults), int)]


def residuals(signals, lower, upper):
    return np.maximum(np.maximum(lower - signals, signals - upper), 0)


def scores(signals, templates):
    lower, upper, mean = templates
    residual = residuals(signals, lower, upper)
    return {
        "Envelope-L1": residual.mean(axis=(1, 2)),
        "Envelope-peak": residual.max(axis=(1, 2)),
        "Mean-L1": np.abs(signals - mean).mean(axis=(1, 2)),
    }


def templates(signals):
    return signals.min(axis=0), signals.max(axis=0), signals.mean(axis=0)


def roc_counts(labels, score):
    order = np.argsort(score, kind="stable")[::-1]
    sorted_scores = score[order]
    cutoffs = np.r_[np.flatnonzero(np.diff(sorted_scores)), len(labels) - 1]
    tp = np.cumsum(labels[order])[cutoffs]
    fp = cutoffs + 1 - tp
    return fp, tp, sorted_scores[cutoffs]


def auc(labels, score):
    fp, tp, _ = roc_counts(labels, score)
    tpr = np.r_[0, tp] / tp[-1]
    fpr = np.r_[0, fp] / fp[-1]
    return float(np.sum(np.diff(fpr) * (tpr[1:] + tpr[:-1]) / 2))


def quantize(signals, scale):
    return np.rint((np.clip(signals, -0.1, 5.1) + 0.1) * scale).astype(np.int64)


def compare_csv(generated, reference, *, compare_fields=None):
    old, new = read_rows(reference), read_rows(generated)
    if len(old) != len(new):
        raise ValueError(f"Different row counts for {generated.name}")
    fields = compare_fields or list(new[0])
    mismatches = []
    max_abs = 0.0
    for row_no, (expected, actual) in enumerate(zip(old, new), start=2):
        for field in fields:
            a, b = actual[field], expected[field]
            if a == b:
                continue
            try:
                x, y = float(a), float(b)
                if np.isfinite(x) and np.isfinite(y):
                    max_abs = max(max_abs, abs(x - y))
                if np.isclose(x, y, atol=1e-13, rtol=1e-11, equal_nan=True):
                    continue
            except ValueError:
                pass
            mismatches.append([row_no, field, a, b])
    return {"rows": len(new), "fields": len(fields), "max_abs_difference": max_abs, "mismatches": mismatches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Directory containing data/processed")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = args.package / "data" / "processed"
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    wave_path = source / "B02_original_selected_nodes.csv"
    waveforms, row_counts = load_waveforms(wave_path)
    cal, test, labels = partition(read_rows(source / "data_split.csv"), row_counts)
    c = np.array([waveforms[row["record_id"]] for row in cal])
    x = np.array([waveforms[row["record_id"]] for row in test])
    temperatures = np.array([int(float(row["temperature_C"])) for row in cal])
    loo = {method: [] for method in METHODS}
    for index in range(len(c)):
        trial = scores(c[index : index + 1], templates(np.delete(c, index, axis=0)))
        for method in METHODS:
            loo[method].append(float(trial[method][0]))
    thresholds = {method: float(np.quantile(values, 0.95, method="higher")) for method, values in loo.items()}
    lower, upper, mean = templates(c)
    test_scores = scores(x, (lower, upper, mean))
    records = []
    for row, label in zip(test, labels):
        location = PurePosixPath(row["path"]).parent.name if label else "healthy"
        resistance = float(row["record_id"].rsplit("_", 1)[1][:-3]) if label else ""
        records.append({
            "record_id": row["record_id"], "label": int(label), "location": location,
            "resistance_ohm": resistance, "temperature_C": row["temperature_C"],
            "split": "test", "original_points": row["original_points"], "path": row["path"],
        })
    metrics = []
    for method in METHODS:
        score = test_scores[method]
        pred = score > thresholds[method]
        tp, tn = int(pred[labels == 1].sum()), int((~pred[labels == 0]).sum())
        fp, fn = int((labels == 0).sum() - tn), int((labels == 1).sum() - tp)
        sensitivity, specificity = tp / (tp + fn), tn / (tn + fp)
        fps, tps, limits = roc_counts(labels, score)
        recall, precision = tps / tps[-1], tps / (tps + fps)
        metrics.append({
            "method": method, "threshold_V": thresholds[method], "AUROC": auc(labels, score),
            "AP": float(np.sum(np.diff(np.r_[0, recall]) * precision)),
            "TP": tp, "TN": tn, "FP": fp, "FN": fn, "sensitivity": sensitivity,
            "specificity": specificity, "balanced_accuracy": (sensitivity + specificity) / 2,
        })
        for record, value, decision in zip(records, score, pred):
            record[f"score_{method}"] = float(value)
            record[f"prediction_{method}"] = int(decision)
        # Preserve the ROC points kept by the supplied plotting convention.
        keep = np.r_[True, (np.diff(fps, 2) != 0) | (np.diff(tps, 2) != 0), True]
        if len(fps) == 1:
            keep = np.ones(1, dtype=bool)
        write_rows(output / f"roc_{method}.csv", [
            {"false_positive_rate": f, "true_positive_rate": t, "threshold_V": v}
            for f, t, v in zip(np.r_[0, fps[keep]] / fps[-1], np.r_[0, tps[keep]] / tps[-1], np.r_[np.inf, limits[keep]])
        ])
    precision = []
    float_scores = test_scores["Envelope-L1"]
    for bits in BITS:
        scale = (2**bits - 1) / 5.2
        q, lq, uq = (quantize(array, scale) for array in (x, lower, upper))
        sums = residuals(q, lq, uq).sum(axis=(1, 2))
        quantized_scores = sums / scale / TOTAL
        limit = int(np.floor(thresholds["Envelope-L1"] * scale * TOTAL))
        errors = np.abs(quantized_scores - float_scores) * 1000
        precision.append({
            "bits": bits, "maximum_score_error_mV": float(errors.max()),
            "mean_score_error_mV": float(errors.mean()),
            "decision_disagreements": int(((sums > limit) != (float_scores > thresholds["Envelope-L1"])).sum()),
            "AUROC": auc(labels, quantized_scores), "threshold_sum_codes": limit,
        })
        for record, value in zip(records, quantized_scores):
            record[f"score_Q{bits}"] = float(value)
    write_rows(output / "detector_metrics.csv", metrics)
    write_rows(output / "precision_sweep.csv", precision)
    write_rows(output / "record_scores.csv", records)
    write_rows(output / "calibration_leave_one_out.csv", [dict(zip(METHODS, row)) for row in zip(*loo.values())])
    write_rows(output / "template.csv", [
        {"time_ns": TIME[i] * 1e9,
         **{f"lower_node{node}_V": lower[node, i] for node in range(len(NODES))},
         **{f"upper_node{node}_V": upper[node, i] for node in range(len(NODES))}}
        for i in range(SAMPLES)
    ])
    arrays = dict(time_s=TIME, calibration=c, calibration_temperatures_C=temperatures,
                  signals=x, labels=labels, lower=lower, upper=upper, mean=mean,
                  q16=q, lower_q16=lq, upper_q16=uq)
    np.savez_compressed(output / "waveforms.npz", **arrays)
    comparisons = {}
    for file in sorted(output.glob("*.csv")):
        if not (source / file.name).exists():
            continue
        comparisons[file.name] = compare_csv(file, source / file.name)
    with np.load(source / "waveforms.npz") as previous:
        array_matches = {name: bool(np.array_equal(value, previous[name])) for name, value in arrays.items()}
        array_deltas = {name: float(np.max(np.abs(value - previous[name]))) for name, value in arrays.items()}
    mux_index = next(i for i, row in enumerate(records) if row["record_id"] == "4thbitmux_100000ohm")
    mux = residuals(x[mux_index], lower, upper)
    node, point = np.unravel_index(int(np.argmax(mux)), mux.shape)
    source_hash = hashlib.sha256(wave_path.read_bytes()).hexdigest()
    summary = {
        "source": str(wave_path), "sha256": source_hash,
        "python_numpy": np.__version__, "cases": len(waveforms), "test_cases": len(x),
        "test_samples": int(x.size), "thresholds_V": thresholds, "metrics": metrics,
        "precision": precision, "comparisons": comparisons, "array_exact_matches": array_matches,
        "array_max_abs_deltas": array_deltas,
        "mux4_100k": {"node": int(node), "phase": int(point), "time_ns": float(TIME[point] * 1e9),
                      "peak_residual_V": float(mux.max()), "mean_residual_mV": float(mux.mean() * 1000)},
    }
    (output / "software_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"test_samples": summary["test_samples"], "metrics": metrics, "precision_16": precision[-1],
                      "mux4_100k": summary["mux4_100k"], "array_exact_matches": array_matches,
                      "csv_mismatch_counts": {k: len(v["mismatches"]) for k, v in comparisons.items()}}, indent=2))
    if any(v["mismatches"] for v in comparisons.values()) or not all(array_matches.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
