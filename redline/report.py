import json
import os
import re
import tempfile
from pathlib import Path

from .models import MAX_BYTES, is_reparse, read_json
from .runner import verify_record


def to_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def save_record(directory, record):
    verify_record(record)
    directory = Path(directory)
    if not re.fullmatch(r"[0-9a-f]{32}", record["run_id"]):
        raise ValueError("invalid run ID")
    data = (to_json(record) + "\n").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("record exceeds the readable size limit")
    if is_reparse(directory):
        raise ValueError("store directory cannot be a symlink or junction")
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{record['run_id']}.json"
    if is_reparse(destination):
        raise ValueError("destination record cannot be a symlink or junction")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError:
            raise
        except OSError:
            with open(destination, "xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_record(store, run_id):
    """Load untrusted data; reporting and comparison must verify it."""
    store = Path(store)
    if is_reparse(store) or not store.is_dir():
        raise ValueError(f"no runs found in {store}")
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("invalid run ID")
    path = store / f"{run_id}.json"
    if is_reparse(path) or not path.is_file():
        raise ValueError(f"run not found: {run_id}")
    record = read_json(path)
    if not isinstance(record, dict) or record.get("run_id") != run_id:
        raise ValueError("record run ID mismatch")
    return record


def _code_span(text):
    ticks = "`" * (1 + max((len(m) for m in re.findall(r"`+", text)), default=0))
    return f"{ticks} {text} {ticks}" if ("`" in text or text[:1] == " " or text[-1:] == " ") else f"`{text}`"


def to_markdown(record):
    result = record["evaluation"]
    parts = ["# redline report",
             f"**{result['status']}** · Evidence level `{result['evidence_level']}` · Reason `{result['reason']}`"]
    if record["scenario"]["mappings"]:
        parts.append("Mappings: " + ", ".join(_code_span(m) for m in record["scenario"]["mappings"]))
    fields = [("Summary", {key: record[key] for key in ("run_id", "recorded_at", "tool_version", "record_sha256")}),
              ("Evaluation", result), ("Provenance", record["provenance"]),
              ("Scenario", record["scenario"]), ("Trace", record["trace"])]
    for title, value in fields:
        text = to_json(value)
        fence = "`" * max(3, 1 + max((len(match) for match in re.findall(r"`+", text)), default=0))
        parts.extend((f"## {title}", f"{fence}json\n{text}\n{fence}"))
    return "\n\n".join(parts) + "\n"
