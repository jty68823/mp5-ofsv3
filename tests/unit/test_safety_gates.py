"""Success Criteria ⑤ — 전 단계 live 주문 비활성 확인 (구조적 게이트, TESTED).

config 불변값 + 엔진/실행 코드에 주문 전송 경로(네트워크/브로커 API)가 없음을 검증한다.
"""
import ast
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT / "config" / "research.yaml").read_text(encoding="utf-8"))


def test_live_trading_disabled_in_config():
    assert CFG["runtime"]["live_trading_enabled"] is False
    assert CFG["runtime"]["mode"] in ("backtest", "dry_run", "paper")


def test_martingale_grid_forbidden_immutable():
    assert CFG["risk"]["allow_martingale"] is False
    assert CFG["risk"]["allow_unbounded_grid"] is False


def test_no_broker_order_path_in_research_code():
    """src/ AST 스캔: 브로커·주문 연결 모듈은 전체 금지. 네트워크 수신(urllib 등)은
    src/data/ (데이터 수집)에서만 허용 — 체결 경로는 어떤 모듈에도 존재할 수 없다(게이트 ⑤)."""
    always_banned = {"socket", "ssl", "websocket", "mt5", "MetaTrader5"}
    net_only_in_data = {"requests", "urllib", "http"}
    for py in (ROOT / "src").rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        in_data_pkg = py.parent.name == "data"
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module.split(".")[0]]
            assert not (set(mods) & always_banned), f"{py}: 금지 import {mods}"
            if not in_data_pkg:
                assert not (set(mods) & net_only_in_data), f"{py}: 데이터 수집 외 네트워크 import 금지 {mods}"


def test_config_has_no_secret_material():
    """비밀·계정 자격증명성 키가 config에 존재하면 실패 (plan §11.1)."""
    text = (ROOT / "config" / "research.yaml").read_text(encoding="utf-8")
    assert not re.search(r"(?i)(password|passwd|login|api_?key|token|secret)\s*:", text)
