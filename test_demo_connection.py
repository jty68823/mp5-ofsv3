#!/usr/bin/env python3
"""
Test MT5 Demo Account Connection
Run with: python test_demo_connection.py --login <login> --password <password> --server <server>
"""
import MetaTrader5 as mt5
import argparse
import sys

def test_connection(login: int, password: str, server: str, path: str = None):
    """Test MT5 demo account connection"""
    print(f"Connecting to MT5...")
    print(f"  Login: {login}")
    print(f"  Server: {server}")
    print(f"  Path: {path or 'default'}")

    # Initialize
    if path:
        if not mt5.initialize(path):
            print(f"❌ MT5 initialize failed: {mt5.last_error()}")
            return False
    else:
        if not mt5.initialize():
            print(f"❌ MT5 initialize failed: {mt5.last_error()}")
            return False

    print("✅ MT5 initialized")

    # Login
    authorized = mt5.login(login, password=password, server=server)
    if not authorized:
        print(f"❌ Login failed: {mt5.last_error()}")
        mt5.shutdown()
        return False

    print("✅ Login successful")

    # Get account info
    info = mt5.account_info()
    if info is None:
        print(f"❌ Failed to get account info: {mt5.last_error()}")
        mt5.shutdown()
        return False

    print(f"\n📊 Account Info:")
    print(f"  Balance: {info.balance:.2f} {info.currency}")
    print(f"  Equity: {info.equity:.2f} {info.currency}")
    print(f"  Margin: {info.margin:.2f} {info.currency}")
    print(f"  Free Margin: {info.margin_free:.2f} {info.currency}")
    print(f"  Leverage: 1:{info.leverage}")
    print(f"  Currency: {info.currency}")
    print(f"  Trade Mode: {info.trade_mode}")
    print(f"  Account Type: {info.trade_allowed}")

    # Check symbol
    symbol = "XAUUSD.s"
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        # Try without .s suffix
        symbol = "XAUUSD"
        symbol_info = mt5.symbol_info(symbol)

    if symbol_info:
        print(f"\n📈 Symbol ({symbol}):")
        print(f"  Bid: {symbol_info.bid:.5f}")
        print(f"  Ask: {symbol_info.ask:.5f}")
        print(f"  Spread: {symbol_info.spread} points")
        print(f"  Digits: {symbol_info.digits}")
        print(f"  Contract Size: {symbol_info.trade_contract_size}")
        print(f"  Tick Value: {symbol_info.trade_tick_value}")
        print(f"  Volume Min: {symbol_info.volume_min}")
        print(f"  Volume Max: {symbol_info.volume_max}")
        print(f"  Volume Step: {symbol_info.volume_step}")
    else:
        print(f"\n❌ Symbol XAUUSD.s or XAUUSD not found")
        print("Available symbols with 'GOLD' or 'XAU':")
        symbols = mt5.symbols_get()
        for s in symbols:
            if 'GOLD' in s.name.upper() or 'XAU' in s.name.upper():
                print(f"  {s.name}")

    # Test getting rates
    print(f"\n📊 Testing rate retrieval...")
    rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M15, 0, 5)
    if rates is not None and len(rates) > 0:
        print(f"✅ Retrieved {len(rates)} M15 bars")
        for i, r in enumerate(rates[-3:]):
            print(f"  Bar {i}: O={r['open']:.5f} H={r['high']:.5f} L={r['low']:.5f} C={r['close']:.5f}")
    else:
        print(f"❌ Failed to get rates: {mt5.last_error()}")

    mt5.shutdown()
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test MT5 Demo Connection")
    parser.add_argument("--login", type=int, required=True, help="MT5 demo account login (account number)")
    parser.add_argument("--password", type=str, required=True, help="MT5 demo account password")
    parser.add_argument("--server", type=str, required=True, help="MT5 server name (e.g., 'XMGlobal-Demo', 'ICMarkets-Demo')")
    parser.add_argument("--path", type=str, default=r"C:\Program Files\MetaTrader 5\terminal64.exe", help="MT5 terminal path")

    args = parser.parse_args()

    success = test_connection(args.login, args.password, args.server, args.path)
    sys.exit(0 if success else 1)