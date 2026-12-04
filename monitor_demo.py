#!/usr/bin/env python3
"""
OFSV3 Demo Trading Monitor
Runs continuously, checks system health every 30 minutes, logs status
"""
import MetaTrader5 as mt5
import logging
import time
import json
from datetime import datetime, timedelta
from pathlib import Path

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "demo_monitor.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("DemoMonitor")

# Demo account config
DEMO_CONFIG = {
    "login": 75637029,
    "password": "UlM-QpDiZ7",
    "server": "XMTrading-MT5 3",
    "path": r"C:\Program Files\MetaTrader 5\terminal64.exe",
    "symbol": "GOLD",
    "timeframe": mt5.TIMEFRAME_M15,
}

def connect_mt5(config):
    """Connect to MT5"""
    if not mt5.initialize(config["path"]):
        logger.error(f"MT5 init failed: {mt5.last_error()}")
        return False
    if not mt5.login(config["login"], password=config["password"], server=config["server"]):
        logger.error(f"MT5 login failed: {mt5.last_error()}")
        mt5.shutdown()
        return False
    return True

def get_account_status():
    """Get current account status"""
    info = mt5.account_info()
    if info is None:
        return None
    return {
        "balance": info.balance,
        "equity": info.equity,
        "margin": info.margin,
        "free_margin": info.margin_free,
        "margin_level": info.margin_level if info.margin > 0 else 0,
        "currency": info.currency,
        "leverage": info.leverage,
    }

def get_positions(symbol):
    """Get open positions for symbol"""
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    result = []
    for pos in positions:
        result.append({
            "ticket": pos.ticket,
            "symbol": pos.symbol,
            "type": "BUY" if pos.type == 0 else "SELL",
            "volume": pos.volume,
            "price_open": pos.price_open,
            "sl": pos.sl,
            "tp": pos.tp,
            "price_current": pos.price_current,
            "profit": pos.profit,
            "swap": pos.swap,
            "magic": pos.magic,
        })
    return result

def get_symbol_info(symbol):
    """Get symbol current prices"""
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        return None
    return {
        "bid": tick.bid,
        "ask": tick.ask,
        "spread": tick.ask - tick.bid,
        "time": datetime.fromtimestamp(tick.time).isoformat(),
    }

def check_system_health():
    """Comprehensive system health check"""
    logger.info("=" * 60)
    logger.info("📊 SYSTEM HEALTH CHECK")
    logger.info("=" * 60)

    # Account
    acc = get_account_status()
    if acc:
        logger.info(f"💰 Account: Balance={acc['balance']:.2f} {acc['currency']}, "
                    f"Equity={acc['equity']:.2f}, Free Margin={acc['free_margin']:.2f}, "
                    f"Margin Level={acc['margin_level']:.1f}%")
    else:
        logger.warning("⚠️ Failed to get account info")

    # Positions
    positions = get_positions(DEMO_CONFIG["symbol"])
    logger.info(f"📈 Open Positions: {len(positions)}")
    for pos in positions:
        logger.info(f"  #{pos['ticket']} {pos['type']} {pos['volume']} lots @ {pos['price_open']:.5f} "
                    f"SL={pos['sl']:.5f} TP={pos['tp']:.5f} PnL={pos['profit']:.2f}")

    # Symbol
    sym = get_symbol_info(DEMO_CONFIG["symbol"])
    if sym:
        logger.info(f"💎 {DEMO_CONFIG['symbol']}: Bid={sym['bid']:.5f} Ask={sym['ask']:.5f} "
                    f"Spread={sym['spread']:.1f}pts @ {sym['time']}")

    # MT5 Connection
    terminal_info = mt5.terminal_info()
    if terminal_info:
        logger.info(f"🔌 MT5: Connected={terminal_info.connected}, "
                    f"Trade Allowed={terminal_info.trade_allowed}, "
                    f"Build={terminal_info.build}")

    logger.info("=" * 60)

    return {
        "timestamp": datetime.now().isoformat(),
        "account": acc,
        "positions": positions,
        "symbol": sym,
    }

def main():
    """Main monitoring loop - check every 30 minutes"""
    logger.info("🚀 Starting OFSV3 Demo Trading Monitor")
    logger.info(f"Config: Login={DEMO_CONFIG['login']}, Server={DEMO_CONFIG['server']}, Symbol={DEMO_CONFIG['symbol']}")

    if not connect_mt5(DEMO_CONFIG):
        logger.error("Failed to connect to MT5")
        return

    logger.info("✅ Connected to MT5 Demo Account")

    try:
        check_count = 0
        while True:
            check_count += 1
            logger.info(f"\n⏰ Check #{check_count} at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

            try:
                status = check_system_health()

                # Save status to JSON for external monitoring
                status_file = log_dir / "demo_status.json"
                with open(status_file, 'w') as f:
                    json.dump(status, f, indent=2, default=str)

            except Exception as e:
                logger.error(f"Health check error: {e}")

            # Sleep for 30 minutes (1800 seconds)
            logger.info(f"😴 Sleeping 30 minutes... (next check at {(datetime.now() + timedelta(minutes=30)).strftime('%H:%M:%S')})")
            time.sleep(1800)

    except KeyboardInterrupt:
        logger.info("🛑 Monitor stopped by user")
    except Exception as e:
        logger.error(f"Monitor error: {e}")
    finally:
        mt5.shutdown()
        logger.info("🔌 MT5 disconnected")

if __name__ == "__main__":
    main()