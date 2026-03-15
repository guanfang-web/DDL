from __future__ import annotations

from app.storage.db import Database


class LicenseStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, key: str, default: str | None = None) -> str | None:
        return self.db.get_setting(f"license.{key}", default)

    def set(self, key: str, value: str) -> None:
        self.db.set_setting(f"license.{key}", value)

    def clear(self, key: str) -> None:
        self.db.set_setting(f"license.{key}", "")

    def load_token(self) -> str:
        return self.get("token", "") or ""

    def save_token(self, token: str) -> None:
        self.set("token", token)

    def load_refresh_token(self) -> str:
        return self.get("refresh_token", "") or ""

    def save_refresh_token(self, refresh_token: str) -> None:
        self.set("refresh_token", refresh_token)

    def load_license_code(self) -> str:
        return self.get("license_code", "") or ""

    def save_license_code(self, license_code: str) -> None:
        self.set("license_code", license_code)

    def load_trial_started_at(self) -> str:
        return self.get("trial_started_at", "") or ""

    def save_trial_started_at(self, value: str) -> None:
        self.set("trial_started_at", value)

    def load_last_verified_at(self) -> str:
        return self.get("last_verified_at", "") or ""

    def save_last_verified_at(self, value: str) -> None:
        self.set("last_verified_at", value)

    def load_device_id(self) -> str:
        return self.get("device_id", "") or ""

    def save_device_id(self, value: str) -> None:
        self.set("device_id", value)
