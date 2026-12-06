import subprocess
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
STEPS = (
    ("Download admissions data", "get_flu_data.py"),
    ("Check admissions data", "check_flu_data.py"),
    ("Download hospital breakdown data", "get_hospital_breakdown.py"),
    ("Download ER visit data", "get_er_visits.py"),
    ("Build baseline forecasts", "baseline_forecast.py"),
    ("Score baseline forecasts", "score_baseline.py"),
    ("Build improved forecasts", "improved_forecast.py"),
    ("Build calibrated forecasts", "calibrated_forecast.py"),
    ("Run project checks", "run_all_checks.py"),
    ("Write presentation statistics", "presentation_stats.py"),
    ("Build presentation charts", "presentation_charts.py"),
)


def run_step(name, script):
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT_DIR / script)],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        print(f"FAIL: {name} ({error})")
        return False

    if result.returncode == 0:
        print(f"PASS: {name}")
        return True

    output_lines = (result.stdout + "\n" + result.stderr).splitlines()
    detail = next(
        (line.strip() for line in reversed(output_lines) if line.strip()),
        "no error details",
    )
    print(f"FAIL: {name} (exit {result.returncode}) - {detail[:240]}")
    return False


def main():
    for name, script in STEPS:
        if not run_step(name, script):
            print(f"Pipeline stopped after failure in: {name}")
            return 1
    print("Pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
