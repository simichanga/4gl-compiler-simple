import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import main as mainmod


def run_main_with_args(args):
    old_argv = sys.argv[:]
    try:
        sys.argv = ['main.py'] + args
        return mainmod.main()
    finally:
        sys.argv = old_argv


def test_json_logging_schema_and_min_severity(tmp_path: Path, capsys):
    # Create a temporary 4GL source that triggers an unterminated block comment diagnostic
    src = tmp_path / "bad.4gl"
    src.write_text("MAIN\n  { this is an unterminated comment\nEND MAIN\n")

    # Run CLI main in-process to ensure imports and logging are configured
    rc = run_main_with_args([str(src), '--compile', '--min-severity', 'INFO'])
    out, err = capsys.readouterr()

    combined = out + "\n" + err

    json_lines = []
    for line in combined.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            json_lines.append(obj)
        except Exception:
            continue

    assert json_lines, "No JSON log lines found from CLI run"
    rec = json_lines[0]
    assert "timestamp" in rec
    assert "level" in rec or "severity" in rec
    assert "message" in rec

    # With min-severity=ERROR we should not see WARNING-level diagnostics
    rc2 = run_main_with_args([str(src), '--compile', '--min-severity', 'ERROR'])
    out2, err2 = capsys.readouterr()
    combined2 = out2 + "\n" + err2
    json_lines2 = []
    for line in combined2.splitlines():
        try:
            json_lines2.append(json.loads(line))
        except Exception:
            continue

    for rec in json_lines2:
        sev = rec.get('level') or rec.get('severity')
        if not sev:
            continue
        assert sev.upper() in ("ERROR",), f"Found lower severity in logs: {sev}"
