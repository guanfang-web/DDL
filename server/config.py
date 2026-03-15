from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _getenv(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None else value


@dataclass(frozen=True)
class ServerConfig:
    data_dir: Path = Path(_getenv("LICENSE_DATA_DIR", "server/data"))
    db_path: Path = Path(_getenv("LICENSE_DB_PATH", "server/data/licenses.db"))
    private_key_path: Path = Path(_getenv("LICENSE_PRIVATE_KEY_PATH", "license_private.pem"))
    public_key_path: Path = Path(_getenv("LICENSE_PUBLIC_KEY_PATH", "license_public.pem"))
    admin_token: str = _getenv("LICENSE_ADMIN_TOKEN", "change-me")
    issuer: str = _getenv("LICENSE_ISSUER", "DDL Guardian Licensing")


CONFIG = ServerConfig()
