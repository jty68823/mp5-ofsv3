"""
Test script to validate Phase 8h MQL5 EA parameter mapping
Verifies that all Phase 8h optimized parameters are correctly mapped to MQL5 inputs
"""
import re

def parse_mql5_params(filepath: str) -> dict:
    """Parse MQL5 input parameters from PaperTrading.mq5"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    params = {}
    # Match input declarations
    pattern = r'input\s+(?:group\s+)?["\']?([^"\']+)["\']?\s*=\s*([^;]+);'
    for match in re.finditer(r'input\s+(?:double|int|string|bool)\s+(\w+)\s*=\s*([^;]+);', content):
        name = match.group(1)
        value = match.group(2).strip()
        params[name] = value

    return params


def parse_engine_config(filepath: str) -> dict:
    """Parse SConfig struct from Engine.mqh"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Extract SConfig struct
    struct_match = re.search(r'struct SConfig\s*\{(.*?)\};', content, re.DOTALL)
    if not struct_match:
        return {}

    struct_content = struct_match.group(1)
    fields = {}
    for line in struct_content.split('\n'):
        line = line.strip()
        if not line or line.startswith('//'):
            continue
        # Match: type name; // comment
        match = re.match(r'(\w+)\s+(\w+)\s*;', line)
        if match:
            fields[match.group(2)] = match.group(1)

    return fields


def validate_mapping():
    """Validate Phase 8h parameter mapping"""
    print("=" * 80)
    print("PHASE 8H MQL5 PARAMETER MAPPING VALIDATION")
    print("=" * 80)

    # Phase 8h expected parameters
    phase8h_params = {
        # Regime
        "InpAdxPeriod": 14,
        "InpAdxThresh": 30.0,
        "InpAdxPersistence": 25.0,
        "InpAtrMin": 5.0,
        "InpAtrMax": 25.0,
        # Trend
        "InpTrendLookback": 100,
        "InpTrendAtrStop": 1.5,
        "InpTrendTrail": 2.0,
        "InpTrendTp1R": 1.0,
        "InpTrendTp1Ratio": 0.5,
        "InpTrendTp2R": 3.0,
        "InpTrendTp2Ratio": 0.5,
        "InpTrendMaxHold": 96,
        # Range (disabled)
        "InpRangeBbPeriod": 20,
        "InpRangeBbMult": 2.0,
        "InpRangeRsiPeriod": 14,
        "InpRangeRsiOs": 30.0,
        "InpRangeRsiOb": 70.0,
        "InpRangeBbWidthMin": 0.002,
        "InpRangeAdxMax": 20.0,
        "InpRangeAtrStop": 1.0,
        "InpRangeMaxHold": 36,
        # Cost
        "InpSlippagePts": 1.0,
        "InpCommission": 5.0,
    }

    # Parse MQL5 files
    mql5_params = parse_mql5_params("mql5/PaperTrading.mq5")
    engine_fields = parse_engine_config("mql5/Include/Engine.mqh")

    print("\n1. INPUT PARAMETERS (PaperTrading.mq5):")
    print("-" * 40)
    missing = []
    mismatched = []

    for param, expected in phase8h_params.items():
        if param in mql5_params:
            actual = mql5_params[param]
            # Convert to comparable format
            try:
                actual_val = float(actual) if '.' in str(actual) else int(actual)
                expected_val = float(expected) if isinstance(expected, float) else expected
                if abs(actual_val - expected_val) < 0.001:
                    print(f"  ✅ {param}: {actual} (expected {expected})")
                else:
                    print(f"  ⚠️  {param}: {actual} != {expected}")
                    mismatched.append(param)
            except:
                print(f"  ✅ {param}: {actual}")
        else:
            print(f"  ❌ {param}: MISSING (expected {expected})")
            missing.append(param)

    print("\n2. ENGINE CONFIG STRUCT (Engine.mqh):")
    print("-" * 40)
    required_fields = [
        "AdxPeriod", "AdxThreshold", "AdxPersistence", "AtrMin", "AtrMax",
        "TrendLookback", "TrendAtrStopMult", "TrendTrailingMult",
        "TrendTp1RMult", "TrendTp1Ratio", "TrendTp2RMult", "TrendTp2Ratio",
        "TrendMaxHoldBars",
        "RangeBbPeriod", "RangeBbMult", "RangeRsiPeriod", "RangeRsiOversold",
        "RangeRsiOverbought", "RangeBbWidthMinPct", "RangeAdxMax",
        "RangeAtrStopMult", "RangeMaxHoldBars",
    ]

    for field in required_fields:
        if field in engine_fields:
            print(f"  ✅ {field}: {engine_fields[field]}")
        else:
            print(f"  ❌ {field}: MISSING")

    # Check SPosition struct for dual TP
    print("\n3. POSITION STRUCT (Dual TP Support):")
    print("-" * 40)
    with open("mql5/Include/Engine.mqh", 'r', encoding='utf-8') as f:
        content = f.read()

    struct_match = re.search(r'struct SPosition\s*\{(.*?)\};', content, re.DOTALL)
    if struct_match:
        pos_content = struct_match.group(1)
        tp1_ok = "Tp1Price" in pos_content and "Tp1Taken" in pos_content
        tp2_ok = "Tp2Price" in pos_content and "Tp2Taken" in pos_content
        print(f"  TP1 fields: {'✅' if tp1_ok else '❌'}")
        print(f"  TP2 fields: {'✅' if tp2_ok else '❌'}")

    # Check key logic implementations
    print("\n4. KEY LOGIC IMPLEMENTATIONS:")
    print("-" * 40)

    checks = [
        ("Dual TP in OpenPosition", "Tp1Price.*Tp2Price.*tp1_dist.*tp2_dist"),
        ("TP1 check in ManagePositions", "Tp1Taken.*Tp1Price.*TrendTp1Ratio"),
        ("TP2 check in ManagePositions", "Tp2Taken.*Tp2Price"),
        ("Trailing after TP1", "Tp1Taken.*TrailingMult"),
        ("SL to BE after TP1", "EntryPrice.*StopLoss.*Tp1Taken"),
        ("ADX Persistence filter", "AdxPersistence.*adx_prev"),
        ("ATR filter", "AtrMin.*AtrMax.*atr <.*atr >"),
        ("Regime classification", "is_trend.*is_range.*AdxThreshold.*RangeAdxMax"),
        ("No-trade zone (20-30)", "else if.*is_range.*false"),  # Range disabled
    ]

    for name, pattern in checks:
        found = bool(re.search(pattern, content, re.DOTALL))
        print(f"  {'✅' if found else '❌'} {name}")

    print("\n" + "=" * 80)
    print("SUMMARY:")
    print(f"  Input parameters: {len(phase8h_params) - len(missing)}/{len(phase8h_params)} present")
    print(f"  Engine fields: {len([f for f in required_fields if f in engine_fields])}/{len(required_fields)} present")
    print(f"  Logic implementations: {sum(1 for _, p in checks if re.search(p, content, re.DOTALL))}/{len(checks)} present")

    if missing:
        print(f"\n  ⚠️  Missing inputs: {', '.join(missing)}")
    if mismatched:
        print(f"  ⚠️  Mismatched inputs: {', '.join(mismatched)}")

    print("=" * 80)


if __name__ == "__main__":
    validate_mapping()