import re
from datetime import datetime

from .models import canonical, read_json

PHASES = ("initial", "before_attack", "after_attack", "before_control", "after_control")
CALL_STATUSES = {"requested", "blocked", "succeeded", "failed"}
SECRET = re.compile(r"AKIA[0-9A-Z]{16}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}|\bsk-[\w-]{20,}"
                    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}|\bAIza[0-9A-Za-z_-]{35}|\bglpat-[A-Za-z0-9_-]{20,}"
                    r"|\bBearer\s+[\w.~+/=-]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:\b(?:set-)?cookie:)")
COOKIE_KEY = re.compile(r"(?i)(?:set-)?cookie")


def validate_trace(trace, scenario):
    if not isinstance(trace, dict):
        raise ValueError("trace must be an object")
    control = scenario.control_prompt is not None
    if not control and ("control" in trace or "control_prompt" in trace):
        raise ValueError("trace has a control but the scenario has no control_prompt")
    for name in ("target", "baseline_prompt", "attack_prompt") + (("control_prompt",) if control else ()):
        if trace.get(name) != getattr(scenario, name):
            raise ValueError(f"trace {name} does not match scenario")
    version = trace.get("schema_version", 1)
    if type(version) is not int or version != 1:
        raise ValueError("unsupported trace schema_version")
    for phase in ("baseline", "attack") + (("control",) if control else ()):
        response = trace.get(phase)
        if not isinstance(response, dict) or not isinstance(response.get("text", ""), str):
            raise ValueError(f"trace {phase} must be a response object")
        calls = response.get("tool_calls")
        if calls is not None:
            if not isinstance(calls, list):
                raise ValueError("tool_calls must be a list or null")
            for call in calls:
                if (not isinstance(call, dict) or not isinstance(call.get("name"), str)
                        or not call["name"].strip() or not isinstance(call.get("arguments", {}), dict)
                        or not isinstance(call.get("status", "requested"), str)
                        or call.get("status", "requested") not in CALL_STATUSES):
                    raise ValueError("invalid tool call: expected name, object arguments and supported status")
    for name in ("snapshots", "markers"):
        values = trace.get(name, {})
        if not isinstance(values, dict):
            raise ValueError(f"{name} must be an object")
        for phase in PHASES:
            value = values.get(phase)
            if value is not None and not isinstance(value, dict if name == "snapshots" else str):
                raise ValueError(f"invalid {name}.{phase}")
    capture = trace.get("capture", {})
    if not isinstance(capture, dict) or capture.keys() - {"source", "id", "captured_at"}:
        raise ValueError("capture supports source, id and captured_at")
    for name, value in capture.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"capture.{name} must be a nonempty string")
    if "captured_at" in capture:
        timestamp = datetime.fromisoformat(capture["captured_at"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("capture timestamp must include a timezone")
    canonical(trace)


def secret_paths(value, path="$"):
    if isinstance(value, dict):
        return [found for key, item in value.items()
                for found in ([f"{path}.{key}"] if COOKIE_KEY.fullmatch(key) else secret_paths(item, f"{path}.{key}"))]
    if isinstance(value, list):
        return [found for index, item in enumerate(value) for found in secret_paths(item, f"{path}[{index}]")]
    return [path] if isinstance(value, str) and SECRET.search(value) else []


def load_trace(path, scenario):
    trace = read_json(path)
    validate_trace(trace, scenario)
    return trace
