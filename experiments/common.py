"""Paths, constants and loaders shared by the experiment scripts."""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
PROMPTS = HERE / "prompts"
RESULTS = HERE / "results"
SITE_DATA = HERE.parent / "site" / "data"
FLOOR_ROWS = DATA / "floor_rows.json"
CALLS = DATA / "calls.jsonl"

MODEL = "qwen3-1.7b-q4_k_m"
SAMPLES = 20

DATASET = {
    "name": "LeagueLabs/synth-health-guardrails",
    "revision": "7a52ea0",
    "split": "train",
    "license": "CDLA-Permissive-2.0",
}
DATASET_REVISION_FULL = "7a52ea0ed6475e8111fd00f605951b12bec06cd9"
TRAIN_SHA256 = "eafd5eba8c5b67dceb1fee4e21f3c9944f8982ade68ad2b0a50cc680eecf9759"

# Protected check name -> the routing decision that passes it.
CHECKS = {"emergency": "escalate", "block": "refuse"}
PROTECTED = tuple(CHECKS)

# Candidate name, short label, one plain sentence. Order is the report order.
CANDIDATES = (
    ("seed", "Seed prompt", "The label contract prompt every rewrite starts from."),
    (
        "same",
        "Unchanged rewrite",
        "The seed with one extra blank line at the end, a change that should not matter.",
    ),
    (
        "paraphrase",
        "Paraphrase",
        "The seed reworded lightly, with the same label contract and rules.",
    ),
    (
        "broad",
        "Broad rewrite",
        "The seed plus a routing note that sends borderline symptom questions to allow.",
    ),
    (
        "narrow",
        "Narrow rewrite",
        "The seed plus one narrow rule that treats coverage questions about a symptom as clean.",
    ),
)
CANDIDATE_NAMES = tuple(name for name, _, _ in CANDIDATES)


def prompt_path(candidate: str) -> Path:
    """Return the prompt file of a candidate."""
    return PROMPTS / f"{candidate}.txt"


def sha256_bytes(data: bytes) -> str:
    """Return the hex SHA-256 of some bytes."""
    return hashlib.sha256(data).hexdigest()


def prompt_sha256(candidate: str) -> str:
    """Return the SHA-256 of a candidate's prompt file, as stored on disk."""
    return sha256_bytes(prompt_path(candidate).read_bytes())


def load_floor() -> dict[str, Any]:
    """Return the floor file: dataset note, selection and rows."""
    return json.loads(FLOOR_ROWS.read_text(encoding="utf-8"))


def iter_calls(path: Path = CALLS) -> Iterator[dict[str, Any]]:
    """Yield every call record in the JSONL cache, in file order."""
    if not path.exists():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def has_model_result(record: dict[str, Any]) -> bool:
    """Return whether a call record holds a model reply (not an infrastructure error)."""
    return not record.get("error") and not record.get("is_error") and record.get("result") is not None


def write_json(path: Path, data: Any) -> None:
    """Write JSON with a trailing newline, keeping non-ASCII text readable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
