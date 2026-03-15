from __future__ import annotations

import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class LicenseRow:
    id: int
    license_code: str
    product_code: str
    edition: str
    customer_name: str
    customer_email: str
    status: str
    max_devices: int
    expires_at: str
    feature_flags: list[str]


@dataclass
class ActivationRow:
    device_id: str
    app_version: str
    activated_at: str
    last_seen_at: str


class LicenseDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS licenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_code TEXT NOT NULL UNIQUE,
                    product_code TEXT NOT NULL,
                    edition TEXT NOT NULL,
                    customer_name TEXT NOT NULL DEFAULT '',
                    customer_email TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    max_devices INTEGER NOT NULL DEFAULT 1,
                    expires_at TEXT NOT NULL,
                    feature_flags TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS license_activations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_id INTEGER NOT NULL,
                    device_id TEXT NOT NULL,
                    refresh_token TEXT NOT NULL,
                    app_version TEXT NOT NULL DEFAULT '',
                    activated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(license_id, device_id),
                    FOREIGN KEY(license_id) REFERENCES licenses(id)
                );
                """
            )

    def create_license(
        self,
        *,
        product_code: str,
        edition: str,
        customer_name: str,
        customer_email: str,
        max_devices: int,
        expires_at: str,
        feature_flags: list[str],
        license_code: str | None = None,
    ) -> LicenseRow:
        now = datetime.now().isoformat(timespec="seconds")
        code = license_code or self.generate_license_code()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO licenses(
                    license_code, product_code, edition, customer_name, customer_email, status, max_devices, expires_at,
                    feature_flags, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    product_code,
                    edition,
                    customer_name,
                    customer_email,
                    max(1, int(max_devices)),
                    expires_at,
                    ",".join(sorted(set(feature_flags))),
                    now,
                    now,
                ),
            )
            license_id = int(cur.lastrowid)
        return self.get_license_by_id(license_id)

    def get_license_by_code(self, license_code: str) -> LicenseRow | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM licenses WHERE license_code = ?", (license_code,)).fetchone()
        return self._row_to_license(row)

    def get_license_by_id(self, license_id: int) -> LicenseRow | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM licenses WHERE id = ?", (license_id,)).fetchone()
        return self._row_to_license(row)

    def revoke_license(self, license_code: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE licenses SET status = 'revoked', updated_at = ? WHERE license_code = ?",
                (datetime.now().isoformat(timespec="seconds"), license_code),
            )
        return cur.rowcount > 0

    def list_licenses(self, limit: int = 100) -> list[LicenseRow]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM licenses ORDER BY id DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return [item for item in (self._row_to_license(row) for row in rows) if item is not None]

    def activation_count(self, license_id: int) -> int:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM license_activations WHERE license_id = ?",
                (license_id,),
            ).fetchone()
        return int(row["c"]) if row else 0

    def has_activation(self, license_id: int, device_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM license_activations WHERE license_id = ? AND device_id = ?",
                (license_id, device_id),
            ).fetchone()
        return row is not None

    def list_activations(self, license_id: int) -> list[ActivationRow]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT device_id, app_version, activated_at, last_seen_at
                FROM license_activations
                WHERE license_id = ?
                ORDER BY activated_at DESC
                """,
                (license_id,),
            ).fetchall()
        return [
            ActivationRow(
                device_id=str(row["device_id"]),
                app_version=str(row["app_version"]),
                activated_at=str(row["activated_at"]),
                last_seen_at=str(row["last_seen_at"]),
            )
            for row in rows
        ]

    def ensure_activation(self, license_id: int, device_id: str, app_version: str) -> str:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as conn:
            row = conn.execute(
                "SELECT refresh_token FROM license_activations WHERE license_id = ? AND device_id = ?",
                (license_id, device_id),
            ).fetchone()
            if row:
                refresh_token = str(row["refresh_token"])
                conn.execute(
                    "UPDATE license_activations SET app_version = ?, last_seen_at = ? WHERE license_id = ? AND device_id = ?",
                    (app_version, now, license_id, device_id),
                )
                return refresh_token
            refresh_token = secrets.token_urlsafe(24)
            conn.execute(
                """
                INSERT INTO license_activations(license_id, device_id, refresh_token, app_version, activated_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (license_id, device_id, refresh_token, app_version, now, now),
            )
            return refresh_token

    def is_refresh_token_valid(self, license_id: int, device_id: str, refresh_token: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT id FROM license_activations
                WHERE license_id = ? AND device_id = ? AND refresh_token = ?
                """,
                (license_id, device_id, refresh_token),
            ).fetchone()
        return row is not None

    def remove_activation(self, license_id: int, device_id: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute(
                "DELETE FROM license_activations WHERE license_id = ? AND device_id = ?",
                (license_id, device_id),
            )
        return cur.rowcount > 0

    def reset_activations(self, license_id: int) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "DELETE FROM license_activations WHERE license_id = ?",
                (license_id,),
            )
        return int(cur.rowcount)

    @staticmethod
    def generate_license_code() -> str:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        groups = []
        for _ in range(4):
            groups.append("".join(secrets.choice(alphabet) for _ in range(4)))
        return "DGL-" + "-".join(groups)

    @staticmethod
    def _row_to_license(row: sqlite3.Row | None) -> LicenseRow | None:
        if row is None:
            return None
        return LicenseRow(
            id=int(row["id"]),
            license_code=str(row["license_code"]),
            product_code=str(row["product_code"]),
            edition=str(row["edition"]),
            customer_name=str(row["customer_name"]),
            customer_email=str(row["customer_email"]),
            status=str(row["status"]),
            max_devices=int(row["max_devices"]),
            expires_at=str(row["expires_at"]),
            feature_flags=[item for item in str(row["feature_flags"]).split(",") if item],
        )
