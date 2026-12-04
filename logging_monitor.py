#!/usr/bin/env python3
"""
Production Logging and Monitoring for OFSV3
Structured logging, metrics collection, and health monitoring
"""

import logging
import logging.handlers
import json
import sys
import os
import time
from datetime import datetime, timedelta, UTC
from dataclasses import dataclass, field, asdict
from typing import Dict, Any, Optional, List
from pathlib import Path
from contextlib import contextmanager
import threading
from collections import defaultdict, deque
import queue


# ============================================================
# Structured Log Formatters
# ============================================================

class JSONFormatter(logging.Formatter):
    """JSON structured log formatter for log aggregation"""

    def format(self, record: logging.LogRecord) -> str:
        log_obj = {
            'timestamp': datetime.fromtimestamp(record.created, UTC).isoformat().replace('+00:00', 'Z'),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno
        }

        # Add extra fields
        for key, value in record.__dict__.items():
            if key not in ['name', 'msg', 'args', 'created', 'filename', 'funcName',
                          'levelname', 'levelno', 'lineno', 'module', 'msecs',
                          'message', 'msg', 'pathname', 'process', 'processName',
                          'relativeCreated', 'thread', 'threadName', 'exc_info',
                          'exc_text', 'stack_info']:
                log_obj[key] = value

        if record.exc_info:
            log_obj['exception'] = self.formatException(record.exc_info)

        return json.dumps(log_obj, ensure_ascii=False)


class CompactFormatter(logging.Formatter):
    """Compact human-readable formatter for console"""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created).strftime('%H:%M:%S.%f')[:-3]
        level = record.levelname[0]  # D, I, W, E, C
        logger_name = record.name.split('.')[-1] if '.' in record.name else record.name
        return f"{timestamp} [{level}] {logger_name}: {record.getMessage()}"


# ============================================================
# Metrics Collection
# ============================================================

@dataclass
class TradeMetrics:
    """Metrics for a single trade"""
    timestamp: str
    symbol: str
    direction: str  # long/short
    entry_price: float
    exit_price: float
    size: float
    pnl: float
    pnl_pct: float
    duration_bars: int
    exit_reason: str
    regime: str
    filters_passed: List[str]


@dataclass
class SystemMetrics:
    """System health metrics"""
    timestamp: str
    equity: float
    balance: float
    open_positions: int
    daily_pnl: float
    daily_trades: int
    max_drawdown_pct: float
    cpu_usage_pct: float = 0.0
    memory_usage_mb: float = 0.0
    api_latency_ms: float = 0.0
    last_heartbeat: str = ""


class MetricsCollector:
    """Collects and aggregates trading/system metrics"""

    def __init__(self, max_history: int = 10000):
        self.max_history = max_history
        self.trades: deque = deque(maxlen=max_history)
        self.equity_curve: deque = deque(maxlen=max_history)
        self.system_metrics: deque = deque(maxlen=max_history)
        self.daily_stats: Dict[str, Dict] = defaultdict(lambda: {
            'trades': 0, 'wins': 0, 'losses': 0, 'pnl': 0.0,
            'max_dd': 0.0, 'volume': 0.0
        })
        self._lock = threading.Lock()

    def record_trade(self, trade: TradeMetrics):
        with self._lock:
            self.trades.append(trade)
            day = trade.timestamp[:10]  # YYYY-MM-DD
            self.daily_stats[day]['trades'] += 1
            self.daily_stats[day]['volume'] += trade.size
            if trade.pnl > 0:
                self.daily_stats[day]['wins'] += 1
            else:
                self.daily_stats[day]['losses'] += 1
            self.daily_stats[day]['pnl'] += trade.pnl

    def record_equity(self, timestamp: str, equity: float, balance: float = None):
        with self._lock:
            self.equity_curve.append((timestamp, equity))
            if balance is not None:
                self.system_metrics.append(SystemMetrics(
                    timestamp=timestamp,
                    equity=equity,
                    balance=balance,
                    open_positions=0,
                    daily_pnl=0.0,
                    daily_trades=0,
                    max_drawdown_pct=0.0
                ))

    def record_system(self, metrics: SystemMetrics):
        with self._lock:
            self.system_metrics.append(metrics)

    def get_summary(self, hours: int = 24) -> Dict[str, Any]:
        """Get metrics summary for last N hours"""
        with self._lock:
            cutoff = datetime.now(UTC) - timedelta(hours=hours)
            cutoff_str = cutoff.isoformat()

            recent_trades = [t for t in self.trades if t.timestamp >= cutoff_str]
            recent_equity = [e for e in self.equity_curve if e[0] >= cutoff_str]

            if not recent_trades:
                return {'period_hours': hours, 'trades': 0}

            total_pnl = sum(t.pnl for t in recent_trades)
            wins = [t for t in recent_trades if t.pnl > 0]
            losses = [t for t in recent_trades if t.pnl <= 0]

            # Calculate max drawdown from equity curve
            max_dd = 0.0
            peak = 0.0
            for _, eq in recent_equity:
                if eq > peak:
                    peak = eq
                dd = (peak - eq) / peak * 100 if peak > 0 else 0
                max_dd = max(max_dd, dd)

            return {
                'period_hours': hours,
                'trades': len(recent_trades),
                'wins': len(wins),
                'losses': len(losses),
                'win_rate': len(wins) / len(recent_trades) * 100 if recent_trades else 0,
                'total_pnl': total_pnl,
                'avg_win': sum(t.pnl for t in wins) / len(wins) if wins else 0,
                'avg_loss': sum(t.pnl for t in losses) / len(losses) if losses else 0,
                'profit_factor': abs(sum(t.pnl for t in wins) / sum(t.pnl for t in losses)) if losses else 999,
                'max_drawdown_pct': max_dd,
                'avg_duration_bars': sum(t.duration_bars for t in recent_trades) / len(recent_trades),
                'by_regime': self._group_by(recent_trades, 'regime'),
                'by_exit_reason': self._group_by(recent_trades, 'exit_reason')
            }

    def _group_by(self, trades: List[TradeMetrics], field: str) -> Dict[str, Dict]:
        groups = defaultdict(list)
        for t in trades:
            groups[getattr(t, field)].append(t)
        return {
            k: {'count': len(v), 'pnl': sum(t.pnl for t in v),
                'win_rate': sum(1 for t in v if t.pnl > 0) / len(v) * 100}
            for k, v in groups.items()
        }

    def export_trades_csv(self, path: str):
        """Export trades to CSV for analysis"""
        with self._lock:
            import csv
            with open(path, 'w', newline='', encoding='utf-8') as f:
                if self.trades:
                    writer = csv.DictWriter(f, fieldnames=asdict(self.trades[0]).keys())
                    writer.writeheader()
                    for t in self.trades:
                        writer.writerow(asdict(t))


# ============================================================
# Production Logger Setup
# ============================================================

class OFSV3Logger:
    """Centralized logging for OFSV3 production"""

    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self.log_dir = Path("logs")
        self.log_dir.mkdir(exist_ok=True)

        self.metrics = MetricsCollector()
        self.loggers: Dict[str, logging.Logger] = {}
        self._setup_root_logger()

    def _setup_root_logger(self):
        """Configure root logger with multiple handlers"""
        root = logging.getLogger()
        root.setLevel(logging.DEBUG)

        # Clear existing handlers
        root.handlers.clear()

        # Console handler (compact format)
        console = logging.StreamHandler(sys.stdout)
        console.setLevel(logging.INFO)
        console.setFormatter(CompactFormatter())
        root.addHandler(console)

        # File handler - all logs (JSON for aggregation)
        file_all = logging.handlers.RotatingFileHandler(
            self.log_dir / "ofsv3_all.log",
            maxBytes=50 * 1024 * 1024,  # 50MB
            backupCount=10,
            encoding='utf-8'
        )
        file_all.setLevel(logging.DEBUG)
        file_all.setFormatter(JSONFormatter())
        root.addHandler(file_all)

        # File handler - errors only
        file_err = logging.handlers.RotatingFileHandler(
            self.log_dir / "ofsv3_errors.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8'
        )
        file_err.setLevel(logging.ERROR)
        file_err.setFormatter(JSONFormatter())
        root.addHandler(file_err)

        # File handler - trades only
        self.trade_logger = logging.getLogger("ofsv3.trades")
        trade_handler = logging.handlers.RotatingFileHandler(
            self.log_dir / "ofsv3_trades.log",
            maxBytes=20 * 1024 * 1024,
            backupCount=20,
            encoding='utf-8'
        )
        trade_handler.setLevel(logging.INFO)
        trade_handler.setFormatter(JSONFormatter())
        self.trade_logger.addHandler(trade_handler)
        self.trade_logger.setLevel(logging.INFO)
        self.trade_logger.propagate = False

        # File handler - performance metrics
        self.perf_logger = logging.getLogger("ofsv3.performance")
        perf_handler = logging.handlers.RotatingFileHandler(
            self.log_dir / "ofsv3_performance.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=10,
            encoding='utf-8'
        )
        perf_handler.setLevel(logging.INFO)
        perf_handler.setFormatter(JSONFormatter())
        self.perf_logger.addHandler(perf_handler)
        self.perf_logger.setLevel(logging.INFO)
        self.perf_logger.propagate = False

    def get_logger(self, name: str) -> logging.Logger:
        """Get or create named logger"""
        if name not in self.loggers:
            self.loggers[name] = logging.getLogger(f"ofsv3.{name}")
        return self.loggers[name]

    def log_trade(self, trade: TradeMetrics):
        """Log trade with structured data"""
        self.trade_logger.info("TRADE", extra=asdict(trade))
        self.metrics.record_trade(trade)

    def log_equity(self, equity: float, balance: float, timestamp: str = None):
        """Log equity snapshot"""
        ts = timestamp or datetime.now(UTC).isoformat().replace('+00:00', 'Z')
        self.perf_logger.info("EQUITY", extra={
            'timestamp': ts, 'equity': equity, 'balance': balance
        })
        self.metrics.record_equity(ts, equity, balance)

    def log_system(self, metrics: SystemMetrics):
        """Log system health metrics"""
        self.perf_logger.info("SYSTEM", extra=asdict(metrics))
        self.metrics.record_system(metrics)

    def get_metrics_summary(self, hours: int = 24) -> Dict[str, Any]:
        return self.metrics.get_summary(hours)

    def export_trades(self, path: str):
        self.metrics.export_trades_csv(path)


# ============================================================
# Context Managers for Timing/Profiling
# ============================================================

@contextmanager
def timed_operation(logger: logging.Logger, operation: str, **extra):
    """Context manager to time operations"""
    start = time.perf_counter()
    logger.debug(f"START: {operation}", extra=extra)
    try:
        yield
    except Exception as e:
        logger.error(f"FAILED: {operation} - {e}", extra={**extra, 'error': str(e)})
        raise
    finally:
        elapsed = (time.perf_counter() - start) * 1000
        logger.debug(f"END: {operation} ({elapsed:.2f}ms)", extra={**extra, 'elapsed_ms': elapsed})


@contextmanager
def trade_context(logger: logging.Logger, symbol: str, direction: str, **extra):
    """Context manager for trade lifecycle logging"""
    trade_id = f"{symbol}_{direction}_{int(time.time() * 1000)}"
    logger.info(f"TRADE_OPEN: {trade_id}", extra={**extra, 'trade_id': trade_id})
    start = time.perf_counter()
    try:
        yield trade_id
    except Exception as e:
        logger.error(f"TRADE_ERROR: {trade_id} - {e}", extra={**extra, 'trade_id': trade_id, 'error': str(e)})
        raise
    finally:
        elapsed = (time.perf_counter() - start) * 1000
        logger.info(f"TRADE_CLOSE: {trade_id} ({elapsed:.2f}ms)", extra={**extra, 'trade_id': trade_id, 'elapsed_ms': elapsed})


# ============================================================
# Health Check & Alerting
# ============================================================

class HealthChecker:
    """System health monitoring with alerting"""

    def __init__(self, logger: OFSV3Logger, config: Dict[str, Any] = None):
        self.logger = logger
        self.config = config or {}
        self.alerts: List[Dict] = []
        self._last_check = {}

        # Thresholds
        self.max_drawdown_pct = self.config.get('max_drawdown_pct', 10.0)
        self.max_daily_loss_pct = self.config.get('max_daily_loss_pct', 3.0)
        self.max_api_latency_ms = self.config.get('max_api_latency_ms', 500)
        self.min_heartbeat_interval_sec = self.config.get('min_heartbeat_interval_sec', 60)

    def check_equity(self, equity: float, peak_equity: float, initial_equity: float) -> List[str]:
        """Check equity drawdown"""
        alerts = []
        dd_pct = (peak_equity - equity) / peak_equity * 100 if peak_equity > 0 else 0
        if dd_pct > self.max_drawdown_pct:
            alerts.append(f"MAX_DRAWDOWN_EXCEEDED: {dd_pct:.2f}% > {self.max_drawdown_pct}%")
        return alerts

    def check_daily_pnl(self, daily_pnl: float, initial_equity: float) -> List[str]:
        """Check daily loss limit"""
        alerts = []
        daily_loss_pct = abs(daily_pnl) / initial_equity * 100 if daily_pnl < 0 else 0
        if daily_loss_pct > self.max_daily_loss_pct:
            alerts.append(f"DAILY_LOSS_EXCEEDED: {daily_loss_pct:.2f}% > {self.max_daily_loss_pct}%")
        return alerts

    def check_api_latency(self, latency_ms: float) -> List[str]:
        """Check API latency"""
        alerts = []
        if latency_ms > self.max_api_latency_ms:
            alerts.append(f"HIGH_API_LATENCY: {latency_ms:.0f}ms > {self.max_api_latency_ms}ms")
        return alerts

    def check_heartbeat(self, component: str, last_heartbeat: datetime) -> List[str]:
        """Check component heartbeat"""
        alerts = []
        elapsed = (datetime.now(UTC) - last_heartbeat).total_seconds()
        if elapsed > self.min_heartbeat_interval_sec:
            alerts.append(f"HEARTBEAT_MISSING: {component} last seen {elapsed:.0f}s ago")
        return alerts

    def run_all_checks(self, equity: float, peak_equity: float, initial_equity: float,
                       daily_pnl: float, api_latency_ms: float,
                       heartbeats: Dict[str, datetime]) -> List[str]:
        """Run all health checks"""
        all_alerts = []
        all_alerts.extend(self.check_equity(equity, peak_equity, initial_equity))
        all_alerts.extend(self.check_daily_pnl(daily_pnl, initial_equity))
        all_alerts.extend(self.check_api_latency(api_latency_ms))
        for comp, hb in heartbeats.items():
            all_alerts.extend(self.check_heartbeat(comp, hb))

        # Log alerts
        for alert in all_alerts:
            self.logger.get_logger("health").warning(alert)
            self.alerts.append({
                'timestamp': datetime.now(UTC).isoformat().replace('+00:00', 'Z'),
                'alert': alert
            })

        return all_alerts


# ============================================================
# Convenience Functions
# ============================================================

def setup_production_logging(log_dir: str = "logs", level: int = logging.INFO) -> OFSV3Logger:
    """Initialize production logging system"""
    logger = OFSV3Logger()
    # Override log level for console
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and handler.stream == sys.stdout:
            handler.setLevel(level)
    return logger


def get_logger(name: str) -> logging.Logger:
    """Get logger instance"""
    return OFSV3Logger().get_logger(name)


# ============================================================
# Demo / Test
# ============================================================

if __name__ == "__main__":
    print("Testing OFSV3 Production Logging & Monitoring")
    print("=" * 50)

    # Setup
    logger = setup_production_logging()
    log = logger.get_logger("test")

    # Test structured logging
    log.info("System started", extra={'version': '2.0', 'env': 'production'})
    log.debug("Debug message with extra", extra={'param1': 123, 'param2': 'abc'})

    # Test trade logging
    trade = TradeMetrics(
        timestamp=datetime.now(UTC).isoformat().replace('+00:00', 'Z'),
        symbol="XAUUSD.s",
        direction="long",
        entry_price=2000.0,
        exit_price=2010.0,
        size=0.1,
        pnl=100.0,
        pnl_pct=0.5,
        duration_bars=45,
        exit_reason="TP2_FULL",
        regime="trend",
        filters_passed=["volume", "trend", "vp"]
    )
    logger.log_trade(trade)

    # Test equity logging
    logger.log_equity(50100.0, 50000.0)

    # Test system metrics
    sys_metrics = SystemMetrics(
        timestamp=datetime.now(UTC).isoformat().replace('+00:00', 'Z'),
        equity=50100.0,
        balance=50000.0,
        open_positions=1,
        daily_pnl=100.0,
        daily_trades=2,
        max_drawdown_pct=0.5,
        cpu_usage_pct=15.0,
        memory_usage_mb=256.0,
        api_latency_ms=45.0
    )
    logger.log_system(sys_metrics)

    # Test health checker
    health = HealthChecker(logger, {
        'max_drawdown_pct': 5.0,
        'max_daily_loss_pct': 2.0
    })
    alerts = health.run_all_checks(
        equity=50100, peak_equity=50100, initial_equity=50000,
        daily_pnl=100, api_latency_ms=45,
        heartbeats={'engine': datetime.now(UTC), 'data_feed': datetime.now(UTC)}
    )
    print(f"Health alerts: {alerts}")

    # Test metrics summary
    summary = logger.get_metrics_summary(24)
    print(f"Metrics summary: {summary}")

    # Export trades
    logger.export_trades("logs/trades_export.csv")
    print("\nExport complete. Check logs/ directory.")

    print("\nLog files created:")
    for f in Path("logs").glob("*"):
        print(f"  {f.name}: {f.stat().st_size} bytes")