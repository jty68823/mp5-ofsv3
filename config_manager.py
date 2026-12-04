#!/usr/bin/env python3
"""
Production Configuration Management for OFSV3
Handles YAML config validation, environment-specific overrides, and schema validation
"""

import yaml
import os
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from pathlib import Path
import logging
from datetime import datetime


# Configuration schema definitions - matches trading_rules_optimized.yaml structure
SCHEMA = {
    'required_sections': [
        'breakout', 'grid', 'lot_sizing', 'session', 'filters',
        'emotional_index', 'volume_profile', 'risk', 'symbols', 'backtest'
    ],
    'breakout': {
        'required': ['breakout_length', 'ema_fast', 'ema_slow', 'adx_length', 'adx_smoothing', 'adx_threshold',
                     'atr_period', 'tp_atr_multiplier', 'sl_atr_multiplier'],
        'types': {
            'breakout_length': int, 'ema_fast': int, 'ema_slow': int,
            'adx_length': int, 'adx_smoothing': int, 'adx_threshold': (int, float),
            'atr_period': int, 'tp_atr_multiplier': (int, float), 'sl_atr_multiplier': (int, float)
        },
        'constraints': {
            'breakout_length': lambda x: 10 <= x <= 200,
            'ema_fast': lambda x: 5 <= x <= 50,
            'ema_slow': lambda x: 20 <= x <= 200,
            'adx_threshold': lambda x: 10 <= x <= 50,
            'tp_atr_multiplier': lambda x: 0.5 <= x <= 5.0,
            'sl_atr_multiplier': lambda x: 0.5 <= x <= 5.0,
        }
    },
    'grid': {
        'required': ['atr_multiplier', 'levels_per_side', 'reset_on_touch_without_breakout'],
        'types': {
            'atr_multiplier': (int, float), 'levels_per_side': int, 'reset_on_touch_without_breakout': bool
        }
    },
    'lot_sizing': {
        'required': ['reference_balance', 'initial_lot', 'base_lot_per_ref', 'level_multipliers', 'max_levels'],
        'types': {
            'reference_balance': (int, float), 'initial_lot': (int, float), 'base_lot_per_ref': (int, float),
            'level_multipliers': list, 'max_levels': int
        }
    },
    'session': {
        'required': ['start_hour', 'end_hour', 'timezone', 'exclude_weekends', 'trend_check_interval_min'],
        'types': {
            'start_hour': int, 'end_hour': int, 'timezone': str, 'exclude_weekends': bool, 'trend_check_interval_min': int
        }
    },
    'filters': {
        'required': ['volume_filter', 'trend_filter', 'vp_filter', 'emotion_filter', 'combination'],
        'types': {}
    },
    'emotional_index': {
        'required': ['indicator', 'period', 'extreme_fear_threshold', 'extreme_greed_threshold'],
        'types': {
            'indicator': str, 'period': int, 'extreme_fear_threshold': (int, float), 'extreme_greed_threshold': (int, float)
        },
        'constraints': {
            'extreme_fear_threshold': lambda x: 10 <= x <= 40,
            'extreme_greed_threshold': lambda x: 60 <= x <= 90
        }
    },
    'volume_profile': {
        'required': ['lookback_periods', 'vah_val_touch_threshold_pct'],
        'types': {
            'lookback_periods': (str, int), 'vah_val_touch_threshold_pct': (int, float)
        }
    },
    'risk': {
        'required': ['max_position_pct_equity', 'max_daily_loss_pct', 'max_concurrent_positions'],
        'types': {
            'max_position_pct_equity': (int, float), 'max_daily_loss_pct': (int, float), 'max_concurrent_positions': int
        }
    },
    'symbols': {
        'required': ['XAUUSD.s'],
        'types': {
            'XAUUSD.s': dict
        }
    },
    'backtest': {
        'required': ['initial_equity', 'commission_per_lot', 'slippage_ticks', 'timeframe'],
        'types': {
            'initial_equity': (int, float), 'commission_per_lot': (int, float),
            'slippage_ticks': int, 'timeframe': str
        }
    }
}


@dataclass
class ValidationResult:
    """Result of configuration validation"""
    valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class ConfigManager:
    """Manages OFSV3 configuration with validation and environment overrides"""

    def __init__(self, config_path: str, env: str = "production"):
        self.config_path = Path(config_path)
        self.env = env
        self.config: Dict[str, Any] = {}
        self.logger = self._setup_logger()

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger(f"ConfigManager.{self.env}")
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        return logger

    def load(self) -> ValidationResult:
        """Load and validate configuration"""
        # Load base config
        if not self.config_path.exists():
            return ValidationResult(False, [f"Config file not found: {self.config_path}"])

        with open(self.config_path, 'r', encoding='utf-8') as f:
            self.config = yaml.safe_load(f)

        # Apply environment-specific overrides
        self._apply_env_overrides()

        # Validate
        result = self._validate()

        if result.valid:
            self.logger.info(f"Configuration loaded and validated for {self.env} environment")
        else:
            self.logger.error(f"Configuration validation failed: {result.errors}")

        return result

    def _apply_env_overrides(self):
        """Apply environment-specific configuration overrides"""
        env_file = self.config_path.parent / f"config_{self.env}.yaml"
        if env_file.exists():
            with open(env_file, 'r', encoding='utf-8') as f:
                env_config = yaml.safe_load(f)
            self._deep_update(self.config, env_config)
            self.logger.info(f"Applied {self.env} overrides from {env_file}")

        # Apply environment variables
        self._apply_env_vars()

    def _apply_env_vars(self):
        """Apply environment variable overrides (prefixed with OFSV3_)"""
        prefix = "OFSV3_"
        for key, value in os.environ.items():
            if key.startswith(prefix):
                config_key = key[len(prefix):].lower()
                # Convert to nested dict path (e.g., BREAKOUT_ADX_THRESHOLD -> breakout.adx_threshold)
                parts = config_key.split('_')
                self._set_nested(self.config, parts, self._parse_value(value))
                self.logger.info(f"Applied env var: {key} = {value}")

    def _parse_value(self, value: str) -> Any:
        """Parse string value to appropriate type"""
        # Boolean
        if value.lower() in ('true', 'false'):
            return value.lower() == 'true'
        # Integer
        try:
            return int(value)
        except ValueError:
            pass
        # Float
        try:
            return float(value)
        except ValueError:
            pass
        # List (comma-separated)
        if ',' in value:
            return [self._parse_value(v.strip()) for v in value.split(',')]
        return value

    def _set_nested(self, d: dict, keys: list, value: Any):
        """Set nested dictionary value"""
        for key in keys[:-1]:
            d = d.setdefault(key, {})
        d[keys[-1]] = value

    def _deep_update(self, base: dict, update: dict):
        """Recursively update nested dictionary"""
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_update(base[key], value)
            else:
                base[key] = value

    def _validate(self) -> ValidationResult:
        """Validate configuration against schema"""
        errors = []
        warnings = []

        # Check required sections
        for section in SCHEMA['required_sections']:
            if section not in self.config:
                errors.append(f"Missing required section: {section}")

        # Validate each section
        for section, spec in SCHEMA.items():
            if section == 'required_sections':
                continue
            if section not in self.config:
                continue

            section_config = self.config[section]
            section_errors, section_warnings = self._validate_section(section, section_config, spec)
            errors.extend(section_errors)
            warnings.extend(section_warnings)

        # Cross-section validation
        cross_errors = self._validate_cross_section()
        errors.extend(cross_errors)

        return ValidationResult(len(errors) == 0, errors, warnings)

    def _validate_section(self, section: str, config: dict, spec: dict) -> tuple:
        errors = []
        warnings = []

        # Required fields
        for field in spec.get('required', []):
            if field not in config:
                errors.append(f"{section}.{field}: required field missing")

        # Type checking
        for field, expected_type in spec.get('types', {}).items():
            if field in config:
                value = config[field]
                if isinstance(expected_type, tuple):
                    if not isinstance(value, expected_type):
                        errors.append(f"{section}.{field}: expected {expected_type}, got {type(value).__name__}")
                elif not isinstance(value, expected_type):
                    errors.append(f"{section}.{field}: expected {expected_type.__name__}, got {type(value).__name__}")

        # Constraints
        for field, constraint in spec.get('constraints', {}).items():
            if field in config:
                try:
                    if not constraint(config[field]):
                        errors.append(f"{section}.{field}: constraint failed for value {config[field]}")
                except Exception as e:
                    errors.append(f"{section}.{field}: constraint error - {e}")

        return errors, warnings

    def _validate_cross_section(self) -> List[str]:
        """Validate cross-section constraints"""
        errors = []

        # EMA fast < EMA slow
        if 'breakout' in self.config:
            b = self.config['breakout']
            if 'ema_fast' in b and 'ema_slow' in b:
                if b['ema_fast'] >= b['ema_slow']:
                    errors.append("breakout.ema_fast must be < breakout.ema_slow")

        # Note: TP1 < SL < TP2 is intentional in this strategy (pyramid with partial TP)
        # So we don't enforce sl_atr_multiplier < tp_atr_multiplier

        # Risk parameters consistency - max_position_pct_equity as fraction (0.1 = 10%)
        if 'risk' in self.config:
            r = self.config['risk']
            if 'max_position_pct_equity' in r:
                val = r['max_position_pct_equity']
                if isinstance(val, (int, float)) and val > 1.0:
                    errors.append(f"risk.max_position_pct_equity should be <= 1.0 (as fraction), got {val}")

        # Grid levels
        if 'grid' in self.config:
            g = self.config['grid']
            if 'levels_per_side' in g and g['levels_per_side'] > 10:
                errors.append("grid.levels_per_side should be <= 10")

        # Lot sizing
        if 'lot_sizing' in self.config:
            ls = self.config['lot_sizing']
            if 'max_levels' in ls and ls['max_levels'] > len(ls.get('level_multipliers', [])):
                errors.append("lot_sizing.max_levels cannot exceed length of level_multipliers")

        return errors

    def get(self, key: str, default: Any = None) -> Any:
        """Get config value by dot-notation key (e.g., 'breakout.adx_threshold')"""
        parts = key.split('.')
        value = self.config
        for part in parts:
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                return default
        return value

    def set(self, key: str, value: Any):
        """Set config value by dot-notation key"""
        parts = key.split('.')
        d = self.config
        for part in parts[:-1]:
            d = d.setdefault(part, {})
        d[parts[-1]] = value

    def save(self, path: Optional[str] = None):
        """Save configuration to YAML file"""
        save_path = Path(path) if path else self.config_path
        with open(save_path, 'w', encoding='utf-8') as f:
            yaml.dump(self.config, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
        self.logger.info(f"Configuration saved to {save_path}")

    def create_env_config(self, env: str, overrides: Dict[str, Any]):
        """Create environment-specific config file"""
        env_path = self.config_path.parent / f"config_{env}.yaml"
        with open(env_path, 'w', encoding='utf-8') as f:
            yaml.dump(overrides, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
        self.logger.info(f"Created {env} config at {env_path}")

    def get_full_config(self) -> Dict[str, Any]:
        """Get full configuration dictionary"""
        return self.config.copy()


def create_production_configs(base_config_path: str):
    """Create production-ready configuration files"""
    base_path = Path(base_config_path)
    config_dir = base_path.parent

    # Production overrides - matches actual config structure
    prod_overrides = {
        'session': {
            'start_hour': 9,
            'end_hour': 23,
            'timezone': 'GMT+9',
            'exclude_weekends': True,
            'trend_check_interval_min': 15
        },
        'risk': {
            'max_position_pct_equity': 0.20,
            'max_daily_loss_pct': 0.03,
            'max_concurrent_positions': 2,
            'max_hold_bars_trend': 150,
            'max_hold_bars_range': 36
        },
        'backtest': {
            'initial_equity': 50000,
            'commission_per_lot': 7.0,
            'slippage_ticks': 2,
            'timeframe': 'M15'
        },
        'lot_sizing': {
            'reference_balance': 50000,
            'base_lot_per_ref': 0.05,
            'initial_lot': 0.05,
            'max_levels': 6,
            'level_multipliers': [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610]
        },
        'filters': {
            'regime_filters': {
                'trend_adx_threshold': 30.0,
                'trend_adx_persistence': 25.0,
                'trend_atr_min': 5.0,
                'trend_atr_max': 25.0,
                'trend_trailing_atr_mult': 3.0,
                'trend_tp_r_multiples': [[1.5, 0.6], [4.0, 0.4]],
                'trend_max_hold_bars': 96,
                'range_adx_max': 20.0,
                'range_bb_width_min_pct': 0.002,
                'range_rsi_oversold': 30.0,
                'range_rsi_overbought': 70.0,
                'range_atr_stop_mult': 1.0,
                'range_tp_r_multiples': [[2.5, 1.0]],
                'range_max_hold_bars': 36
            }
        }
    }

    # Development overrides (more conservative)
    dev_overrides = {
        'risk': {
            'max_position_pct_equity': 0.10,
            'max_daily_loss_pct': 0.02,
            'max_concurrent_positions': 1,
            'max_hold_bars_trend': 100,
            'max_hold_bars_range': 24
        },
        'lot_sizing': {
            'reference_balance': 10000,
            'base_lot_per_ref': 0.01,
            'initial_lot': 0.01,
            'max_levels': 3
        },
        'backtest': {
            'initial_equity': 10000,
            'commission_per_lot': 5.0,
            'slippage_ticks': 1
        }
    }

    # Testing overrides (minimal size)
    test_overrides = {
        'risk': {
            'max_position_pct_equity': 0.05,
            'max_daily_loss_pct': 0.01,
            'max_concurrent_positions': 1
        },
        'lot_sizing': {
            'reference_balance': 10000,
            'base_lot_per_ref': 0.01,
            'initial_lot': 0.01,
            'max_levels': 2
        },
        'backtest': {
            'initial_equity': 10000,
            'commission_per_lot': 0,
            'slippage_ticks': 0
        },
        'session': {
            'start_hour': 0,
            'end_hour': 23,
            'exclude_weekends': False
        }
    }

    # Create config manager and generate env configs
    manager = ConfigManager(base_config_path)
    manager.load()

    for env, overrides in [('production', prod_overrides), ('development', dev_overrides), ('testing', test_overrides)]:
        manager.create_env_config(env, overrides)

    print(f"Created environment configs in {config_dir}")


if __name__ == "__main__":
    # Test config loading and validation
    print("Testing ConfigManager...")

    # Create production configs
    create_production_configs("trading_rules_optimized.yaml")

    # Test loading production config
    manager = ConfigManager("trading_rules_optimized.yaml", "production")
    result = manager.load()

    print(f"\nValidation: {'PASSED' if result.valid else 'FAILED'}")
    if result.errors:
        print("Errors:")
        for e in result.errors:
            print(f"  - {e}")
    if result.warnings:
        print("Warnings:")
        for w in result.warnings:
            print(f"  - {w}")

    # Print key settings
    print("\nKey Production Settings:")
    print(f"  Base lot: {manager.get('lot_sizing.base_lot_per_ref')}")
    print(f"  Max risk/trade: {manager.get('risk.max_risk_per_trade_pct')}%")
    print(f"  Max daily loss: {manager.get('risk.max_daily_loss_pct')}%")
    print(f"  Max drawdown: {manager.get('risk.max_drawdown_pct')}%")
    print(f"  Commission: ${manager.get('backtest.commission_per_lot')}/lot")