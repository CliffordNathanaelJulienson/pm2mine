"""Command line entry points.

The skill runs the analysis through these commands instead of writing new pandas
code each time, so next month's numbers are calculated the same way.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pm2mine.analysis import run
from pm2mine.config import (
    ConfigError,
    load_config,
    read_raw,
    use_export,
    validate_config,
)
from pm2mine.profile import assess_readiness, profile_file
from pm2mine.report import build_report
from pm2mine.tables import DataError

OK = 0
PROBLEM = 1


def _print_profile(profile, readiness) -> None:
    print(f"File: {profile.path}")
    print(f"Rows: {profile.row_count}")
    print(f"Shape: {profile.detected_layout}")
    print()
    print(f"{'column':<28} {'reads as':<12} {'filled':>7} {'distinct':>9}")
    for column in profile.columns:
        filled = f"{(1 - column.null_fraction):.0%}"
        print(
            f"{column.name:<28} {column.kind:<12} {filled:>7} "
            f"{column.distinct_count:>9}"
        )
    print()
    if profile.case_column_candidates:
        print("Likely case column:      " + ", ".join(profile.case_column_candidates[:3]))
    if profile.activity_column_candidates:
        print("Likely activity column:  " + ", ".join(profile.activity_column_candidates[:3]))
    if profile.timestamp_column_candidates:
        print("Date columns:            " + ", ".join(profile.timestamp_column_candidates))
    print()

    print(f"Verdict: {readiness.verdict}")
    for reason in readiness.reasons:
        print(f"  {reason}")
    for note in readiness.notes:
        print(f"  note: {note}")
    if readiness.guidance:
        print()
        print("What would make it work:")
        for item in readiness.guidance:
            print(f"  - {item}")


def command_profile(args) -> int:
    profile = profile_file(
        args.path,
        sheet=args.sheet,
        encoding=args.encoding,
        case_column=args.case_column,
    )
    readiness = assess_readiness(profile)
    _print_profile(profile, readiness)
    return OK if readiness.ok else PROBLEM


def command_validate(args) -> int:
    result = validate_config(read_raw(args.config))

    for issue in result.errors:
        print(f"error   {issue}")
    for issue in result.warnings:
        print(f"warning {issue}")

    if result.ok and not result.warnings:
        print("Config is valid.")
    elif result.ok:
        print(f"\nConfig is usable, with {len(result.warnings)} thing(s) to confirm.")
    return OK if result.ok else PROBLEM


def command_analyse(args) -> int:
    config = load_config(args.config)
    if args.data:
        config = use_export(config, args.data)

    analysis = run(config)
    report = build_report(analysis)

    destination = Path(args.out) if args.out else None
    if destination:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(report, encoding="utf-8")
        print(f"Wrote {destination}")
    else:
        print(report)

    return OK if analysis.usable else PROBLEM


def command_generate(args) -> int:
    from pm2mine.generate import generate_skill

    config = load_config(args.config)
    written = generate_skill(config, args.out, config_path=args.config)
    print(f"Wrote a skill for '{config.process.name}' to {written}")
    print("Install it by copying that folder into your skills directory.")
    return OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pm2mine",
        description="Process mining for a process you can describe.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    profile = commands.add_parser(
        "profile", help="look at an export and say whether it can be mined"
    )
    profile.add_argument("path")
    profile.add_argument("--sheet", default=None)
    profile.add_argument("--encoding", default="utf-8")
    profile.add_argument(
        "--case-column", default=None,
        help="the column that identifies one case, if the guess is wrong",
    )
    profile.set_defaults(handler=command_profile)

    validate = commands.add_parser(
        "validate", help="check a process_config.yaml before running anything"
    )
    validate.add_argument("config")
    validate.set_defaults(handler=command_validate)

    analyse = commands.add_parser(
        "analyse", aliases=["analyze"], help="run the analysis and write the report"
    )
    analyse.add_argument("config")
    analyse.add_argument("--out", default=None, help="where to write the report")
    analyse.add_argument(
        "--data", default=None, help="use this export instead of source.path"
    )
    analyse.set_defaults(handler=command_analyse)

    generate = commands.add_parser(
        "generate", help="write a skill tailored to this config"
    )
    generate.add_argument("config")
    generate.add_argument("--out", required=True, help="directory to write into")
    generate.set_defaults(handler=command_generate)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except (ConfigError, DataError, FileNotFoundError) as problem:
        print(problem, file=sys.stderr)
        return PROBLEM


if __name__ == "__main__":
    raise SystemExit(main())
