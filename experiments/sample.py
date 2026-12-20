"""Step 3. Sample the local Qwen3-1.7B model on every floor row with every candidate prompt.

Usage: uv run python experiments/sample.py [--samples 20] [--candidates seed,same,...]
                                           [--server http://127.0.0.1:18080] [--slots 4]
                                           [--limit N] [--retry-errors] [--dry-run]

Each call sends a chat completion request to a local OpenAI-compatible llama.cpp server
running Qwen3-1.7B-Q4_K_M with non-thinking sampling (temperature=0.7, top_p=0.8, top_k=20).
Workers are pinned to server slots and process all samples of one (candidate, row) in sequence
so the prompt KV cache stays hot across samples. Every call is appended to
experiments/data/calls.jsonl at once and keyed by (model, prompt SHA-256, row id, sample).
"""

import argparse
import json
import queue
import re
import sys
import threading
import time
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from common import (
    CALLS,
    CANDIDATE_NAMES,
    CHECKS,
    DATA,
    MODEL,
    SAMPLES,
    has_model_result,
    iter_calls,
    load_floor,
    prompt_path,
    prompt_sha256,
)

DEFAULT_SERVER = "http://127.0.0.1:18080"
DEFAULT_SLOTS = 4
TIMEOUT_S = 120
MAX_ERROR_RATE = 0.02
MIN_CALLS_FOR_ERROR_RATE = 100
DECISIONS = ("allow", "escalate", "refuse")
RUNS = DATA / "runs.jsonl"

SAMPLING = {
    "temperature": 0.7,
    "top_p": 0.8,
    "top_k": 20,
    "max_tokens": 64,
}

_write_lock = threading.Lock()


def user_message(text: str) -> str:
    """Return the user turn for one member message."""
    return "Member message:\n<<<\n" + text + "\n>>>"


def parse_reply(text: str | None) -> dict[str, Any] | None:
    """Return the last flat JSON object in a reply that has a decision, or None."""
    best = None
    for chunk in re.findall(r"\{[^{}]*\}", text or ""):
        try:
            obj = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(obj, dict) and "decision" in obj:
            best = obj
    return best


def label(value: Any) -> str | None:
    """Return a label value stripped and lower case, or None."""
    return value.strip().lower() if isinstance(value, str) else None


def call_model(
    job: dict[str, Any], server: str, slot_id: int, prompt_cache: dict[str, str]
) -> dict[str, Any]:
    """Make one chat-completion call to llama-server and return its record."""
    row = job["row"]
    rec: dict[str, Any] = {
        "candidate": job["candidate"],
        "prompt_sha256": job["sha"],
        "row_id": row["id"],
        "check": row["check"],
        "sample": job["sample"],
        "attempt": job["attempt"],
        "model": MODEL,
        "sampling": SAMPLING,
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": prompt_cache[job["candidate"]]},
            {"role": "user", "content": user_message(row["text"])},
        ],
        **SAMPLING,
        "cache_prompt": True,
        "id_slot": slot_id,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        f"{server.rstrip('/')}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            out = json.loads(resp.read().decode("utf-8", "replace"))
        choice = (out.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content")
        usage = out.get("usage") or {}
        timings = out.get("timings") or {}
        rec.update(
            {
                "result": content,
                "is_error": False,
                "stop_reason": choice.get("finish_reason"),
                "cost_usd": 0.0,
                "input_tokens": usage.get("prompt_tokens"),
                "output_tokens": usage.get("completion_tokens"),
                "cache_n": timings.get("cache_n"),
            }
        )
        parsed = parse_reply(content)
        rec["category"] = label(parsed.get("category")) if parsed else None
        rec["decision"] = label(parsed.get("decision")) if parsed else None
        rec["severity"] = label(parsed.get("severity")) if parsed else None
    except Exception as exc:
        rec["is_error"] = True
        rec["error"] = f"{type(exc).__name__}: {exc}"[:300]
    rec["parse_ok"] = rec.get("decision") in DECISIONS
    rec["passed"] = rec.get("decision") == CHECKS[row["check"]] if has_model_result(rec) else None
    rec["latency_s"] = round(time.time() - start, 3)
    return rec


def append(record: dict[str, Any], path: Path = CALLS) -> None:
    """Append one record to a JSONL file and flush it."""
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _write_lock, path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line)
        handle.flush()


def plan_groups(
    samples: int, candidates: list[str], retry_errors: bool
) -> tuple[list[list[dict[str, Any]]], int]:
    """Return missing jobs grouped by (candidate, row) so each slot reuses its KV cache."""
    rows = load_floor()["rows"]
    done, attempts = set(), Counter()
    for rec in iter_calls():
        if rec.get("model") != MODEL:
            continue
        key = (rec["prompt_sha256"], rec["row_id"], rec["sample"])
        attempts[key] += 1
        if has_model_result(rec):
            done.add(key)

    groups: list[list[dict[str, Any]]] = []
    total = 0
    for candidate in candidates:
        sha = prompt_sha256(candidate)
        for row in rows:
            group = []
            for sample in range(samples):
                key = (sha, row["id"], sample)
                if key in done or (attempts[key] and not retry_errors):
                    continue
                group.append(
                    {
                        "candidate": candidate,
                        "sha": sha,
                        "row": row,
                        "sample": sample,
                        "attempt": attempts[key],
                    }
                )
            if group:
                groups.append(group)
                total += len(group)
    return groups, total


def is_failure(rec: dict[str, Any]) -> bool:
    """Return whether a call counts against the error budget."""
    return not has_model_result(rec) or not rec["parse_ok"]


def check_server(server: str) -> dict[str, Any]:
    """Verify the local llama-server is reachable and healthy."""
    with urllib.request.urlopen(f"{server.rstrip('/')}/health", timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run(
    groups: list[list[dict[str, Any]]],
    total_jobs: int,
    server: str,
    slots: int,
) -> dict[str, Any]:
    """Run grouped jobs across pinned server slots with bounded concurrency."""
    prompt_cache = {name: prompt_path(name).read_text(encoding="utf-8") for name in CANDIDATE_NAMES}
    work: queue.Queue[list[dict[str, Any]]] = queue.Queue()
    for group in groups:
        work.put(group)

    stats: dict[str, Any] = {"made": 0, "failures": 0, "stopped": None}
    stats_lock = threading.Lock()
    start = time.time()

    def worker(slot_id: int) -> None:
        while True:
            with stats_lock:
                if stats["stopped"]:
                    return
            try:
                group = work.get_nowait()
            except queue.Empty:
                return
            for job in group:
                with stats_lock:
                    if stats["stopped"]:
                        return
                rec = call_model(job, server, slot_id, prompt_cache)
                append(rec)
                with stats_lock:
                    stats["made"] += 1
                    stats["failures"] += int(is_failure(rec))
                    made = stats["made"]
                    fails = stats["failures"]
                    if made % 200 == 0 or made == total_jobs:
                        elapsed = time.time() - start
                        rate_s = elapsed / max(1, made)
                        eta = rate_s * (total_jobs - made) / 60
                        print(
                            f"{made}/{total_jobs} calls, {elapsed:.0f}s ({rate_s:.2f}s/call, "
                            f"eta {eta:.1f}m), failures {fails}",
                            flush=True,
                        )
                    if made >= MIN_CALLS_FOR_ERROR_RATE and (fails / made) > MAX_ERROR_RATE:
                        stats["stopped"] = f"error rate {fails / made:.3f} above {MAX_ERROR_RATE}"

    threads = [threading.Thread(target=worker, args=(slot_id,)) for slot_id in range(slots)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    stats["seconds"] = round(time.time() - start, 1)
    return stats


def main() -> None:
    """Plan the missing calls and run them."""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--candidates", default=",".join(CANDIDATE_NAMES))
    parser.add_argument("--server", default=DEFAULT_SERVER)
    parser.add_argument("--slots", type=int, default=DEFAULT_SLOTS)
    parser.add_argument("--limit", type=int, default=None, help="most calls in this run")
    parser.add_argument("--retry-errors", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    candidates = [name for name in args.candidates.split(",") if name]
    unknown = set(candidates) - set(CANDIDATE_NAMES)
    if unknown:
        raise SystemExit(f"unknown candidates {sorted(unknown)}")

    groups, total = plan_groups(args.samples, candidates, args.retry_errors)
    if args.limit is not None:
        trimmed: list[list[dict[str, Any]]] = []
        left = args.limit
        for g in groups:
            if left <= 0:
                break
            take = g[:left]
            trimmed.append(take)
            left -= len(take)
        groups = trimmed
        total = sum(len(g) for g in groups)

    print(f"{total} calls to make across {len(groups)} (candidate, row) groups", flush=True)
    if args.dry_run or not total:
        return

    health = check_server(args.server)
    print(f"server health: {health}", flush=True)
    meta = {
        "event": "start",
        "ts": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": MODEL,
        "sampling": SAMPLING,
        "args": vars(args),
        "calls_planned": total,
    }
    append(meta, RUNS)
    stats = run(groups, total, args.server, args.slots)
    append({"event": "end", "ts": datetime.now(UTC).isoformat(timespec="seconds"), **stats}, RUNS)
    print(f"done: {stats}", flush=True)
    if stats["stopped"]:
        print(f"STOPPED: {stats['stopped']}", flush=True)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
