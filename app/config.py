from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parents[1]

ENV_PATH = APP_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def _getenv(name: str, default: str) -> str:
    # Tolerate accidental UTF-8 BOM prefix in env keys.
    value = os.getenv(name)
    if value is None:
        value = os.getenv(f"\ufeff{name}")
    if value is None:
        return default
    return value


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path = Path("data")
    db_path: Path = Path("data/ddls.db")
    app_version: str = _getenv("APP_VERSION", "0.2.0")
    top_k: int = int(_getenv("TOP_K", "8"))
    review_top_k: int = int(_getenv("REVIEW_TOP_K", "7"))
    done_k: int = int(_getenv("DONE_K", "10"))
    idle_ball_seconds: int = int(_getenv("IDLE_BALL_SECONDS", "60"))
    llm_input_price_per_m_tokens: float = float(_getenv("LLM_INPUT_PRICE_PER_M_TOKENS", "0.4"))
    llm_output_price_per_m_tokens: float = float(_getenv("LLM_OUTPUT_PRICE_PER_M_TOKENS", "2.4"))
    artifact_root_dir: Path = Path(_getenv("ARTIFACT_ROOT_DIR", r"D:\DDL_Guardian"))
    hotkey_toggle_topk: str = _getenv("HOTKEY_TOGGLE_TOPK", "ctrl+alt+d")
    hotkey_toggle_float: str = _getenv("HOTKEY_TOGGLE_FLOAT", "ctrl+alt+f")
    hotkey_quick_add: str = _getenv("HOTKEY_QUICK_ADD", "ctrl+alt+n")
    hotkey_quit: str = _getenv("HOTKEY_QUIT", "ctrl+alt+q")
    dmx_api_key: str = _getenv("DMX_API_KEY", "")
    dmx_base_url: str = _getenv("DMX_BASE_URL", "https://www.dmxapi.cn")
    dmx_model: str = _getenv("DMX_MODEL", "gpt-4o-mini")
    license_server_url: str = _getenv("LICENSE_SERVER_URL", "http://127.0.0.1:8787")
    license_product_code: str = _getenv("LICENSE_PRODUCT_CODE", "DDL-GUARDIAN-PRO")
    license_trial_days: int = int(_getenv("LICENSE_TRIAL_DAYS", "14"))
    license_enforce: bool = _getenv("LICENSE_ENFORCE", "0").strip() in {"1", "true", "TRUE", "yes", "YES"}
    license_public_key_path: Path = Path(_getenv("LICENSE_PUBLIC_KEY_PATH", str(APP_DIR / "license_public.pem")))
    license_public_key_pem: str = _getenv("LICENSE_PUBLIC_KEY_PEM", "")


CONFIG = AppConfig()
