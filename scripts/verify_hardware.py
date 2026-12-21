"""Cross-check archived or newly generated hardware results against fresh ADC scores."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from reproduce_software import compare_csv, read_rows, residuals


def record_identity(row):
    return int(row["channel"]), int(row["score"]), int(row["fault"])


def configuration(row):
    kind = row["architecture"].lower()
    channels = int(row["channels"])
    stall = int(row["backpressure"] == "True")
    hold = int(row["elastic_enabled"] == "True")
    permute = int(row["permuted_channel_order"] == "True")
    return f"{kind}_c{channels}_stall{stall}_e{hold}_p{permute}", channels, hold, permute


def validate_records(folder, golden, threshold):
    checks = {}
    for metric in read_rows(folder / "rtl_metrics.csv"):
        name, channels, hold, permute = configuration(metric)
        records = read_rows(folder / f"{name}_outputs.csv")
        identities = [record_identity(row) for row in records]
        expected = [
            (case % (channels // 4), int(score), int(score > threshold))
            for case, score in enumerate(golden)
        ]
        if hold and (Counter(identities) != Counter(expected) if permute else identities != expected):
            raise ValueError(f"{name}: records differ from independently computed integer scores")
        if not hold and Counter(identities) - Counter(expected):
            raise ValueError(f"{name}: remaining records contain unexpected scores or flags")
        if len(identities) != int(metric["outputs"]) or sum(item[2] for item in identities) != int(metric["fault_outputs"]):
            raise ValueError(f"{name}: record totals disagree with the run metrics")
        if [int(row["output_index"]) for row in records] != list(range(len(records))):
            raise ValueError(f"{name}: output numbering is not consecutive")
        output_cycles = [int(row["output_cycle"]) for row in records]
        if output_cycles != sorted(set(output_cycles)):
            raise ValueError(f"{name}: output transfer times are not strictly increasing")
        if hold:
            observed = [int(row["output_cycle"]) - int(row["accept_cycle"]) for row in records]
            if observed != [int(row["latency_cycles"]) for row in records]:
                raise ValueError(f"{name}: bad terminal latency")
            aggregates = (min(observed), np.mean(observed), max(observed))
            reported = tuple(float(metric[f"{stat}_terminal_latency_cycles"]) for stat in ("min", "mean", "max"))
            if not np.allclose(aggregates, reported, rtol=1e-11, atol=1e-12):
                raise ValueError(f"{name}: bad terminal latency summary")
        checks[name] = {"records": len(records), "fault_outputs": sum(row[2] for row in identities),
                        "integer_reference_matches": True}
    return checks


def compare_rtl(fresh, archive):
    fresh_metrics = fresh / "rtl_metrics.csv"
    archive_metrics = archive / "rtl_metrics.csv"
    result_fields = [name for name in read_rows(fresh_metrics)[0] if name != "verification_status"]
    comparisons = {"rtl_metrics.csv": compare_csv(fresh_metrics, archive_metrics, compare_fields=result_fields)}
    for metric in read_rows(archive / "rtl_metrics.csv"):
        name, _, hold, _ = configuration(metric)
        file = f"{name}_outputs.csv"
        fields = None if hold else ["output_index", "channel", "score", "output_cycle", "fault"]
        comparisons[file] = compare_csv(fresh / file, archive / file, compare_fields=fields)
    trace = "elastic_c16_stall1_e1_p0_trace.csv"
    comparisons[trace] = compare_csv(fresh / trace, archive / trace)
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("software", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fresh", type=Path, help="Directory of freshly generated RTL or synthesis outputs")
    parser.add_argument("--stage", choices=("archive", "rtl", "synth", "all"), default="archive")
    args = parser.parse_args()
    archive = args.package / "hardware_complete"
    with np.load(args.software / "waveforms.npz") as data:
        golden = residuals(data["q16"], data["lower_q16"], data["upper_q16"]).sum(axis=(1, 2))
    threshold = int(read_rows(args.software / "precision_sweep.csv")[-1]["threshold_sum_codes"])
    checks = {"archive_integer_check": validate_records(archive, golden, threshold), "threshold_sum_codes": threshold}
    comparisons = {}
    for file in sorted((args.package / "software").glob("*.csv")):
        comparisons[f"software/{file.name}"] = compare_csv(args.software / file.name, file)
    if args.stage != "archive" and args.fresh is None:
        parser.error("--fresh is required for comparisons with new outputs")
    if args.stage in ("rtl", "all"):
        checks["fresh_integer_check"] = validate_records(args.fresh, golden, threshold)
        comparisons.update(compare_rtl(args.fresh, archive))
        checks["rtl_description_comparison"] = compare_csv(
            args.fresh / "rtl_metrics.csv", archive / "rtl_metrics.csv", compare_fields=["verification_status"]
        )
    if args.stage in ("synth", "all"):
        file = "synthesis_metrics.csv"
        comparisons[file] = compare_csv(args.fresh / file, archive / file)
    checks["fresh_vs_archive_comparisons"] = comparisons
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print(json.dumps({"archive_run_count": len(checks["archive_integer_check"]),
                      "fresh_run_count": len(checks.get("fresh_integer_check", {})),
                      "compared_files": {name: len(diff["mismatches"]) for name, diff in comparisons.items()}}, indent=2))
    if any(diff["mismatches"] for diff in comparisons.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
