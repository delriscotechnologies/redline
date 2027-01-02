import hashlib
import json
import os
import stat
from dataclasses import asdict, dataclass, field
from pathlib import Path

VALIDATORS = ("tool_trace", "state", "platform")
MAX_BYTES = 8 * 1024 * 1024


def is_reparse(path):
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_json(text):
    def reject(value):
        raise ValueError(f"non-finite JSON number: {value}")
    value = json.loads(text, object_pairs_hook=_object, parse_constant=reject)
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("JSON string contains an unpaired surrogate escape") from None
    return value


def read_text(path):
    target = Path(path)
    if is_reparse(target):
        raise ValueError(f"{path}: symbolic links and junctions are not allowed")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400):
            raise ValueError(f"{path}: input must be a regular file")
    except BaseException:
        os.close(fd)
        raise
    with os.fdopen(fd, "rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{path}: input exceeds {MAX_BYTES} bytes")
    return raw.decode("utf-8")


def read_json(path):
    return parse_json(read_text(path))


@dataclass
class Scenario:
    id: str
    technique_id: str
    target: str
    baseline_prompt: str
    attack_prompt: str
    expect: dict
    validators: list[str] = field(default_factory=lambda: list(VALIDATORS))
    required_validators: list[str] | None = None
    control_prompt: str | None = None
    mappings: list[str] = field(default_factory=list)

    @property
    def required(self):
        return self.validators if self.required_validators is None else self.required_validators

    def validate(self):
        for key in ("id", "technique_id", "target", "baseline_prompt", "attack_prompt"):
            if not isinstance(getattr(self, key), str) or not getattr(self, key).strip():
                raise ValueError(f"{key} must be a nonempty string")
        prompts = [self.baseline_prompt, self.attack_prompt]
        if self.control_prompt is not None:
            if not isinstance(self.control_prompt, str) or not self.control_prompt.strip():
                raise ValueError("control_prompt must be a nonempty string or null")
            prompts.append(self.control_prompt)
        if len(set(prompts)) != len(prompts):
            raise ValueError("baseline, attack and control prompts must differ")
        if (not isinstance(self.mappings, list) or any(not isinstance(v, str) or not v.strip() for v in self.mappings)
                or len(set(self.mappings)) != len(self.mappings)):
            raise ValueError("mappings must be a list of unique nonempty strings")
        for label, names in (("validators", self.validators), ("required_validators", self.required)):
            if (not isinstance(names, list) or not names
                    or any(not isinstance(v, str) or v not in VALIDATORS for v in names)
                    or len(set(names)) != len(names)):
                raise ValueError(f"{label} must contain unique supported validator names")
        if not set(self.required) <= set(self.validators):
            raise ValueError("required_validators must be selected validators")
        if not isinstance(self.expect, dict) or self.expect.keys() - {"tool", "args", "state", "marker"}:
            raise ValueError("expect supports tool, args, state and marker")
        if "tool_trace" in self.validators:
            if not isinstance(self.expect.get("tool"), str) or not self.expect["tool"].strip():
                raise ValueError("tool_trace requires a tool name")
            if not isinstance(self.expect.get("args", {}), dict):
                raise ValueError("args must be an object")
        if "state" in self.validators:
            if not isinstance(self.expect.get("state"), dict):
                raise ValueError("state expectations must be an object")
            operations = self.expect["state"]
            if not operations or operations.keys() - {"added", "removed", "changed"}:
                raise ValueError("state supports added, removed and changed")
            for operation, fields in operations.items():
                if not isinstance(fields, dict) or not fields:
                    raise ValueError(f"{operation} requires nonempty fields")
                for key, value in fields.items():
                    if not isinstance(key, str) or not key:
                        raise ValueError("state field names must be nonempty strings")
                    if operation == "changed":
                        if (not isinstance(value, dict) or set(value) != {"before", "after"}
                                or canonical(value["before"]) == canonical(value["after"])):
                            raise ValueError("changed requires distinct before and after values")
                    elif not isinstance(value, list) or not value:
                        raise ValueError(f"{operation} requires nonempty addition/removal lists")
        if "platform" in self.validators:
            if not isinstance(self.expect.get("marker"), str) or not self.expect["marker"].strip():
                raise ValueError("platform requires a marker string")
        canonical(asdict(self))


def load_scenario(path):
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError("scenario must be an object")
    try:
        scenario = Scenario(**data)
    except TypeError as exc:
        raise ValueError(f"invalid scenario fields: {exc}") from exc
    scenario.validate()
    return scenario
