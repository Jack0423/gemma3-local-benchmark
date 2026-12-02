"""Run a JSONL question set against a local llama.cpp server."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
from statistics import median
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "http://127.0.0.1:8080"
FIELDS = [
    "model", "id", "task", "expected", "output", "correct", "json_valid",
    "finish_reason", "ttft_ms", "total_ms", "generation_tps", "output_tokens",
]


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def parse_json(value):
    return json.loads(
        value, object_pairs_hook=reject_duplicate_keys, parse_constant=reject_constant
    )


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def grade(task, output, answer):
    clean = output.strip()
    if task == "choice":
        return clean.upper() == answer, ""
    if task == "math":
        number = re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", clean)
        return bool(number and Decimal(clean) == Decimal(str(answer))), ""
    try:
        parsed = parse_json(clean)
    except ValueError:
        return False, 0
    return canonical_json(parsed) == canonical_json(answer), 1


def load_questions(path):
    questions = [
        parse_json(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if not questions:
        raise ValueError("The question file is empty.")
    seen = set()
    for question in questions:
        qid, task, prompt, answer = (
            question[key] for key in ("id", "task", "prompt", "answer")
        )
        if not isinstance(qid, str) or not qid or qid in seen:
            raise ValueError(f"Missing or duplicate question ID: {qid!r}")
        seen.add(qid)
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"Empty prompt: {qid}")
        valid = (
            (task == "choice" and answer in ("A", "B", "C", "D"))
            or (task == "math" and isinstance(answer, str)
                and re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", answer))
            or (task == "json" and isinstance(answer, dict))
        )
        if not valid:
            raise ValueError(f"Invalid task or answer for {qid}")
    return questions


def model_id():
    with urlopen(f"{BASE_URL}/v1/models", timeout=15) as response:
        models = json.load(response)["data"]
    if len(models) != 1:
        raise ValueError("Start the server with exactly one model.")
    return models[0]["id"]


def generate(prompt, model):
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "stream_options": {"include_usage": True},
        "temperature": 0,
        "max_tokens": 128,
        "cache_prompt": False,
    }
    request = Request(
        f"{BASE_URL}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    pieces = []
    first = None
    timings = {}
    usage = {}
    finish_reason = None
    started = perf_counter()
    with urlopen(request, timeout=120) as response:
        for raw in response:
            if not raw.startswith(b"data:"):
                continue
            data = raw[5:].strip()
            if data == b"[DONE]":
                break
            event = json.loads(data)
            if event.get("error"):
                raise ValueError(str(event["error"]))
            timings.update(event.get("timings") or {})
            usage.update(event.get("usage") or {})
            for choice in event.get("choices", []):
                content = choice.get("delta", {}).get("content")
                if content:
                    if first is None:
                        first = perf_counter()
                    pieces.append(content)
                finish_reason = choice.get("finish_reason") or finish_reason

    if finish_reason is None:
        raise ValueError("The response stream ended before generation finished.")
    return {
        "output": "".join(pieces),
        "finish_reason": finish_reason,
        "ttft_ms": "" if first is None else round((first - started) * 1000, 1),
        "total_ms": round((perf_counter() - started) * 1000, 1),
        "generation_tps": timings.get("predicted_per_second", ""),
        "output_tokens": usage.get("completion_tokens", ""),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        questions = load_questions(args.questions)
        model = model_id()
        print(f"Server model: {model}")
        rows = []
        with args.output.open("x", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            print("Warming up...")
            generate("Reply with only the digit 1.", model)
            for question in questions:
                result = generate(question["prompt"], model)
                correct, valid = grade(question["task"], result["output"], question["answer"])
                row = {
                    "model": model, "id": question["id"], "task": question["task"],
                    "expected": canonical_json(question["answer"]),
                    **result, "correct": int(correct), "json_valid": valid,
                }
                writer.writerow(row)
                handle.flush()
                rows.append(row)
                print(f'{row["id"]}: {row["correct"]} ({row["total_ms"]} ms)')
    except HTTPError as error:
        raise SystemExit(f"Server HTTP {error.code}: {error.read().decode(errors='replace')}") from error
    except (URLError, OSError, KeyError, TypeError, ValueError) as error:
        raise SystemExit(f"Evaluation stopped: {error}") from error

    for task in ("math", "choice", "json"):
        group = [row for row in rows if row["task"] == task]
        if not group:
            continue
        correct_count = sum(row["correct"] for row in group)
        print(f"{task}: {correct_count}/{len(group)}")
        if task == "json":
            print(f'valid JSON: {sum(row["json_valid"] for row in group)}/{len(group)}')
    for field in ("ttft_ms", "total_ms", "generation_tps"):
        values = [row[field] for row in rows if row[field] != ""]
        if values:
            print(f"Median {field}: {median(values):.1f} ({len(values)} responses)")
    print(f"Saved {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()
