"""Compile and exercise the EA's indicator and basket arithmetic on hosts with C++."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_reel_rules_and_closed_bar_breakouts(tmp_path):
    compiler = shutil.which("c++")
    if compiler is None:
        pytest.skip("C++ compiler required for portable MQL rule checks")
    source = Path(__file__).resolve().parents[1] / "mql5" / "reel_rules.cpp"
    binary = tmp_path / "reel_rules"
    subprocess.run([compiler, "-std=c++17", str(source), "-o", str(binary)], check=True)
    candles = "".join(f"{102+i} {100+i} {102+i}\n" for i in range(65))
    replay = subprocess.run([binary], input=candles, capture_output=True, text=True, check=True)
    assert replay.stdout.strip() == "16 0 16 0"
