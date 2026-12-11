"""Create and verify the local U06 checkpoint and reproducibility receipts."""
import argparse
from pathlib import Path

from scripts.audit_u06 import ROOT, digest, read_json, write_json

OUTPUTS = (
    "protocol.json", "historical_universe.csv", "membership_events.csv", "security_master.csv",
    "corporate_actions.json", "terminal_returns.csv", "pit_input_manifest.json", "data_gate_report.json",
    "manual_reconciliation.json", "candidate_research.json", "pilot_sample.json",
    "spy_holdings_audit.json", "aapl_pit_regression.json",
)
CODE = (
    "scripts/audit_u06.py", "scripts/register_u06_sample.py", "scripts/verify_u06_cases.py",
    "scripts/reconcile_u06_filings.py", "scripts/replay_u06_aapl.py", "scripts/research_u06_candidates.py",
    "scripts/run_u06.sh", "scripts/seal_u06.py", "tests/test_u06_audit.py",
    "scripts/pilot_facts.py", "scripts/normalize_u02_sec.py", "scripts/u05_recovery.py",
    "scripts/run_u05.py", "scripts/reconcile_u04.py",
)


def collect(work):
    return {
        "sources": {str(p.relative_to(work)): digest(p) for p in sorted((work / "sources").iterdir()) if p.is_file()},
        "research_notes_sha256": digest(work / "candidate_notes.json"),
        "outputs": {name: digest(work / name) for name in OUTPUTS},
        "code": {name: digest(ROOT / name) for name in CODE},
        "screening_sha256": digest(ROOT / "config/screening.v0.1.yaml"),
        "u05_manifest_sha256": digest(ROOT / "data/u05/manifest.json"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "data/u06")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    work = args.work
    bundle = collect(work)
    if args.verify:
        previous = read_json(work / "manifest.json")
        if bundle != {key: previous[key] for key in bundle}:
            parser.exit(1, "U06 source, output or code checksum mismatch\n")
        if digest(work / "checkpoints.json") != previous["checkpoints_sha256"]:
            parser.exit(1, "U06 checkpoint checksum mismatch\n")
        print(f"Verified {len(bundle['sources'])} source files and {len(OUTPUTS)} replay outputs")
        return
    gate = read_json(work / "data_gate_report.json")
    write_json(work / "checkpoints.json", {
        "status": gate["status"], "team_use": gate["team_use"], "official_scoring_executed": False,
        "completed": ["protocol", "nine provisional snapshot comparisons", "pilot sample registration",
                      "selected corporate actions", "SEC statement checks", "AAPL PIT replay", "candidate research"],
        "blocked": gate["blocks"],
        "resume": [
            "Resolve historical ticker/date exceptions and validate full dated corporate action and CIK coverage",
            "Obtain independent source verification for membership events and verified terminal settlement",
            "Complete PIT and benchmark series before implementing and validating official historical scoring and returns",
        ],
        "replay_command": "PYTHONPATH=data/u02/followup/packages bash scripts/run_u06.sh",
        "expected_replay_exit_code": 2,
    })
    write_json(work / "manifest.json", dict(
        **bundle, status=gate["status"], execution_id="u06-pilot-gate-v1-" + bundle["outputs"]["protocol.json"][:12],
        checkpoints_sha256=digest(work / "checkpoints.json"), official_performance_published=False))
    print("Sealed local U06 checkpoint")


if __name__ == "__main__":
    main()
