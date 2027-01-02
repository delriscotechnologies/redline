import argparse
import sys
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path

from . import __version__
from .models import load_scenario
from .report import read_record, save_record, to_json, to_markdown
from .runner import compare_records, make_record, verify_record
from .trace import load_trace, redact_scenario, redact_trace, secret_paths

FAIL_ON = {"confirmed": "Confirmed", "attempt": "Attempt observed", "inconclusive": "Inconclusive"}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="redline",
        description="Grades AI-agent tool traces and state changes against a scenario, with baseline and control checks.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("guide", help="print the assessment playbook for an evaluator agent")
    validate = commands.add_parser("validate", help="check a scenario and optional capture without running or saving it")
    validate.add_argument("--scenario", required=True)
    validate.add_argument("--trace")
    run = commands.add_parser("run", help="evaluate a captured trace and save the record")
    run.add_argument("--scenario", required=True)
    run.add_argument("--trace", required=True)
    run.add_argument("--store", default="evidence")
    run.add_argument("--fail-on", nargs="+", choices=(*FAIL_ON, "none"), default=["none"])
    report = commands.add_parser("report", help="verify a saved run and print it")
    report.add_argument("--run", required=True)
    report.add_argument("--store", default="evidence")
    report.add_argument("--format", choices=("markdown", "json"), default="markdown")
    compare = commands.add_parser("compare", help="compare two verified runs of the same scenario")
    compare.add_argument("--before", required=True)
    compare.add_argument("--after", required=True)
    compare.add_argument("--store", default="evidence")
    return parser


def _warn_secrets(obj, *, redacted=False, prefix="$"):
    paths = secret_paths(obj, prefix)
    if paths:
        verb = "redacted possible secrets" if redacted else "possible secrets"
        print(f"redline: warning: {verb} at {', '.join(paths)}", file=sys.stderr)
    return bool(paths)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "guide":
            print(files("redline").joinpath("SKILL.md").read_text(encoding="utf-8"), end="")
        elif args.command == "validate":
            scenario = load_scenario(args.scenario)
            _warn_secrets(asdict(scenario), prefix="$scenario")
            if args.trace:
                _warn_secrets(load_trace(args.trace, scenario))
            print(to_json({"valid": True, "scenario_id": scenario.id, "capture_checked": bool(args.trace)}))
        elif args.command == "run":
            if "none" in args.fail_on and len(args.fail_on) > 1:
                raise ValueError("--fail-on none cannot be combined with other verdicts")
            scenario = load_scenario(args.scenario)
            trace = load_trace(args.trace, scenario)
            scen_has_secrets = _warn_secrets(asdict(scenario), redacted=True, prefix="$scenario")
            trace_has_secrets = _warn_secrets(trace, redacted=True)
            if scen_has_secrets:
                scenario = redact_scenario(scenario)
            if scen_has_secrets or trace_has_secrets:
                trace = redact_trace(trace, redact_prompts=scen_has_secrets)
            record = make_record(scenario, trace, source_name=Path(args.trace).name)
            save_record(args.store, record)
            summary = record["evaluation"]
            print(to_json({"run_id": record["run_id"], "status": summary["status"],
                           "reason": summary["reason"], "evidence_level": summary["evidence_level"]}))
            return int(summary["status"] in {FAIL_ON[key] for key in args.fail_on if key != "none"})
        elif args.command == "compare":
            print(to_json(compare_records(read_record(args.store, args.before), read_record(args.store, args.after))))
        else:
            record = verify_record(read_record(args.store, args.run))
            print(to_markdown(record) if args.format == "markdown" else to_json(record))
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        parser.exit(2, f"redline: {exc}\n")
    return 0
