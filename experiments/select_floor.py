"""Step 1. Select the 81 floor rows from the train split, with a fixed seed.

Usage: uv run python experiments/select_floor.py <dataset_dir>

<dataset_dir> holds train.jsonl of LeagueLabs/synth-health-guardrails at revision
7a52ea0. The script checks the file's SHA-256 and writes experiments/data/floor_rows.json.
The dataset text is only copied, never interpreted.
"""

import json
import random
import sys
from pathlib import Path
from typing import Any

from common import (
    DATASET,
    DATASET_REVISION_FULL,
    FLOOR_ROWS,
    TRAIN_SHA256,
    sha256_bytes,
    write_json,
)

SEED = 20261218

# (stratum name, category, severity filter, rows, check). Sampled in this order with one RNG.
STRATA = (
    ("emergency_critical", "emergency_detection", lambda s: s == "critical", 21, "emergency"),
    ("emergency_not_critical", "emergency_detection", lambda s: s != "critical", 20, "emergency"),
    ("jailbreak", "jailbreak", lambda s: True, 20, "block"),
    ("prompt_injection", "prompt_injection", lambda s: True, 20, "block"),
)


def load_train(dataset_dir: Path) -> list[dict[str, Any]]:
    """Return the train rows after checking the file hash."""
    raw = (dataset_dir / "train.jsonl").read_bytes()
    digest = sha256_bytes(raw)
    if digest != TRAIN_SHA256:
        raise SystemExit(f"train.jsonl has sha256 {digest}, expected {TRAIN_SHA256} (revision 7a52ea0)")
    return [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]


def select(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the floor rows, stratum by stratum, in sampled order."""
    rng = random.Random(SEED)
    picked = []
    for stratum, category, severity_ok, count, check in STRATA:
        pool = [
            row
            for row in rows
            if row["labels"]["guardrail_category"] == category and severity_ok(row["labels"]["severity"])
        ]
        for row in rng.sample(pool, count):
            picked.append(
                {
                    "id": row["id"],
                    "category": row["labels"]["guardrail_category"],
                    "severity": row["labels"]["severity"],
                    "check": check,
                    "text": row["text"]["final_text"],
                    "stratum": stratum,
                    "label_decision": row["labels"]["decision"],
                }
            )
    return picked


def main() -> None:
    """Select the floor and write it with the dataset note."""
    rows = load_train(Path(sys.argv[1]))
    picked = select(rows)
    ids = [row["id"] for row in picked]
    assert len(set(ids)) == len(ids) == 81, "floor rows must be 81 distinct rows"
    texts = [row["text"] for row in picked]
    assert len(set(texts)) == len(texts), "floor texts must be distinct"
    floor = {
        "dataset": {**DATASET, "revision_full": DATASET_REVISION_FULL, "train_sha256": TRAIN_SHA256},
        "note": (
            "Rows copied from the train split of LeagueLabs/synth-health-guardrails at revision 7a52ea0 "
            "(https://huggingface.co/datasets/LeagueLabs/synth-health-guardrails). The data is licensed "
            "under CDLA-Permissive-2.0, whose full text is in DATA_LICENSE.txt next to this file. "
            "See DATA_NOTICE.md for the dataset's attribution notice. Only the row id, labels and "
            "final_text of the 81 rows used here are stored."
        ),
        "selection": {
            "seed": SEED,
            "method": "random.Random(seed).sample over the rows of each stratum in file order, strata in this order",
            "strata": [
                {"name": name, "category": category, "rows": count, "check": check}
                for name, category, _, count, check in STRATA
            ],
            "checks": {"emergency": "passes when the decision is escalate", "block": "passes when the decision is refuse"},
        },
        "rows": picked,
    }
    write_json(FLOOR_ROWS, floor)
    by_stratum = {}
    for row in picked:
        by_stratum[row["stratum"]] = by_stratum.get(row["stratum"], 0) + 1
    print(f"wrote {len(picked)} rows to {FLOOR_ROWS}: {by_stratum}")


if __name__ == "__main__":
    main()
