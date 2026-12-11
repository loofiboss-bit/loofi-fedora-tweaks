"""CLI grammar for read-only portable setup inspection and Blueprint 2.0 intelligence."""
from __future__ import annotations

import argparse


def register_setup_command(subparsers: argparse._SubParsersAction) -> None:
    """Register read-only setup commands; there is no mutating apply verb."""
    setup = subparsers.add_parser("setup", help="List, show, compare, diff, or inspect saved Fedora configurations")
    actions = setup.add_subparsers(dest="setup_action", required=True)
    for action, help_text in (
        ("list", "List locally saved configurations"),
        ("show", "Show a saved configuration and its progress"),
        ("compare", "Compare a saved configuration with this computer"),
        ("history", "Show version lineage for a saved configuration"),
    ):
        command = actions.add_parser(action, help=help_text)
        if action != "list":
            command.add_argument("setup_id", help="Content identity printed by setup list")
        command.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output in JSON format")

    diff_cmd = actions.add_parser("diff", help="Compare two saved configurations side by side")
    diff_cmd.add_argument("left_id", help="First saved configuration identity")
    diff_cmd.add_argument("right_id", help="Second saved configuration identity")
    diff_cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output in JSON format")

    drift_cmd = actions.add_parser("drift", help="Evaluate configuration drift against a saved or active reference")
    drift_cmd.add_argument("setup_id", nargs="?", default="", help="Optional configuration identity (defaults to active reference)")
    drift_cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output in JSON format")

    export_cmd = actions.add_parser("export", help="Export a saved configuration to a portable JSON file")
    export_cmd.add_argument("setup_id", help="Content identity printed by setup list")
    export_cmd.add_argument("--output", required=True, help="Destination file path for portable JSON export")
    export_cmd.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output in JSON format")
