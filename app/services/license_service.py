from __future__ import annotations

import hashlib
import platform
import socket
import uuid
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

import requests

from app.models import LicenseActivationResult, LicenseRuntimeState
from app.storage.license_store import LicenseStore
from shared.license_token import verify_token

try:
    import winreg  # type: ignore
except Exception:  # pragma: no cover - non-Windows fallback
    winreg = None


class LicenseService:
    def __init__(
        self,
        *,
        store: LicenseStore,
        server_url: str,
        product_code: str,
        public_key_pem: str,
        trial_days: int,
        enforce: bool,
        app_version: str,
    ) -> None:
        self.store = store
        self.server_url = server_url.rstrip("/")
        self.product_code = product_code
        self.public_key_pem = public_key_pem.strip()
        self.trial_days = max(0, int(trial_days))
        self.enforce = bool(enforce)
        self.app_version = app_version
        self.last_error = ""
        self.device_id = self._ensure_device_id()

    def ensure_trial_started(self) -> None:
        if self.store.load_trial_started_at():
            return
        self.store.save_trial_started_at(datetime.now().isoformat(timespec="seconds"))

    def get_runtime_state(self) -> LicenseRuntimeState:
        token = self.store.load_token()
        if token and self.public_key_pem:
            payload = self._verify_payload(token)
            if payload is not None:
                return self._runtime_from_payload(payload)
            if self.enforce:
                return LicenseRuntimeState(
                    status="invalid",
                    edition="Invalid",
                    message=self.last_error or "License token invalid",
                    expires_at=None,
                    days_left=None,
                    is_activated=False,
                    is_writable=False,
                    feature_flags=set(),
                )

        return self._trial_runtime()

    def activate(self, license_code: str) -> LicenseActivationResult:
        code = license_code.strip()
        if not code:
            return LicenseActivationResult(False, "License code required", self.get_runtime_state())
        if not self.server_url:
            return LicenseActivationResult(False, "LICENSE_SERVER_URL missing", self.get_runtime_state())

        body = {
            "license_code": code,
            "device_id": self.device_id,
            "product_code": self.product_code,
            "app_version": self.app_version,
        }
        try:
            resp = requests.post(f"{self.server_url}/api/license/activate", json=body, timeout=12)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            self.last_error = str(exc)
            return LicenseActivationResult(False, f"Activation failed: {exc}", self.get_runtime_state())

        token = str(data.get("license_token") or "")
        refresh_token = str(data.get("refresh_token") or "")
        if not token:
            return LicenseActivationResult(False, "Activation failed: token missing", self.get_runtime_state())
        payload = self._verify_payload(token)
        if payload is None:
            return LicenseActivationResult(False, self.last_error or "Activation token invalid", self.get_runtime_state())

        self.store.save_token(token)
        self.store.save_refresh_token(refresh_token)
        self.store.save_license_code(code)
        self.store.save_last_verified_at(datetime.now().isoformat(timespec="seconds"))
        runtime = self._runtime_from_payload(payload)
        return LicenseActivationResult(True, "License activated", runtime)

    def refresh(self) -> LicenseActivationResult:
        token = self.store.load_token()
        refresh_token = self.store.load_refresh_token()
        if not token:
            return LicenseActivationResult(False, "No license token stored", self.get_runtime_state())
        if not self.server_url:
            return LicenseActivationResult(False, "LICENSE_SERVER_URL missing", self.get_runtime_state())

        body = {
            "license_token": token,
            "refresh_token": refresh_token,
            "device_id": self.device_id,
            "product_code": self.product_code,
            "app_version": self.app_version,
        }
        try:
            resp = requests.post(f"{self.server_url}/api/license/refresh", json=body, timeout=12)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            self.last_error = str(exc)
            return LicenseActivationResult(False, f"Refresh failed: {exc}", self.get_runtime_state())

        next_token = str(data.get("license_token") or "")
        next_refresh = str(data.get("refresh_token") or refresh_token)
        if not next_token:
            return LicenseActivationResult(False, "Refresh failed: token missing", self.get_runtime_state())
        payload = self._verify_payload(next_token)
        if payload is None:
            return LicenseActivationResult(False, self.last_error or "Refresh token invalid", self.get_runtime_state())

        self.store.save_token(next_token)
        self.store.save_refresh_token(next_refresh)
        self.store.save_last_verified_at(datetime.now().isoformat(timespec="seconds"))
        runtime = self._runtime_from_payload(payload)
        return LicenseActivationResult(True, "License refreshed", runtime)

    def should_prompt_activation(self) -> bool:
        runtime = self.get_runtime_state()
        return runtime.status in {"expired", "invalid"} or (runtime.status == "trial" and runtime.days_left == 0)

    def can_write(self) -> bool:
        return self.get_runtime_state().is_writable

    def has_feature(self, feature_name: str) -> bool:
        runtime = self.get_runtime_state()
        return feature_name in runtime.feature_flags

    def status_text(self) -> str:
        runtime = self.get_runtime_state()
        if runtime.status == "active":
            return f"{runtime.edition} active"
        if runtime.status == "trial":
            return f"Trial {runtime.days_left}d left"
        return runtime.message

    def saved_license_code(self) -> str:
        return self.store.load_license_code()

    def _runtime_from_payload(self, payload: dict[str, Any]) -> LicenseRuntimeState:
        edition = str(payload.get("edition") or "Pro")
        status = str(payload.get("status") or "active")
        expires_at = self._parse_dt(payload.get("expires_at"))
        now = datetime.now()
        if expires_at and expires_at < now:
            status = "expired"
        features = {str(item) for item in payload.get("features", []) if str(item).strip()}
        days_left = None
        if expires_at is not None:
            days_left = max(0, (expires_at - now).days)
        message = f"{edition} active"
        writable = status == "active"
        if status == "expired":
            message = "License expired"
            writable = False
        elif status != "active":
            message = f"License {status}"
            writable = False
        return LicenseRuntimeState(
            status=status,
            edition=edition,
            message=message,
            expires_at=expires_at,
            days_left=days_left,
            is_activated=status == "active",
            is_writable=writable,
            feature_flags=features,
        )

    def _trial_runtime(self) -> LicenseRuntimeState:
        self.ensure_trial_started()
        started = self._parse_dt(self.store.load_trial_started_at())
        if started is None:
            started = datetime.now()
        expires_at = started + timedelta(days=self.trial_days)
        days_left = max(0, (expires_at - datetime.now()).days)
        active_trial = days_left > 0 or datetime.now() < expires_at
        status = "trial" if active_trial else "expired"
        return LicenseRuntimeState(
            status=status,
            edition="Trial",
            message=f"Trial {days_left}d left" if active_trial else "Trial expired",
            expires_at=expires_at,
            days_left=days_left,
            is_activated=False,
            is_writable=active_trial or not self.enforce,
            feature_flags={"core", "llm", "review"},
        )

    def _verify_payload(self, token: str) -> dict[str, Any] | None:
        if not self.public_key_pem:
            self.last_error = "LICENSE_PUBLIC_KEY_PEM or LICENSE_PUBLIC_KEY_PATH missing"
            return None
        try:
            payload = verify_token(token, self.public_key_pem)
        except Exception as exc:
            self.last_error = str(exc)
            return None
        if str(payload.get("product_code") or "") != self.product_code:
            self.last_error = "token product code mismatch"
            return None
        if str(payload.get("device_id") or "") != self.device_id:
            self.last_error = "token device mismatch"
            return None
        self.last_error = ""
        return payload

    def _ensure_device_id(self) -> str:
        existing = self.store.load_device_id()
        if existing:
            return existing
        device_id = self._compute_device_id()
        self.store.save_device_id(device_id)
        return device_id

    @staticmethod
    def _compute_device_id() -> str:
        parts = [
            platform.system(),
            platform.release(),
            socket.gethostname(),
            str(uuid.getnode()),
        ]
        if winreg is not None:
            try:
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography")
                machine_guid = winreg.QueryValueEx(key, "MachineGuid")[0]
                parts.append(str(machine_guid))
            except Exception:
                pass
        digest = hashlib.sha256("|".join(parts).encode("utf-8", errors="ignore")).hexdigest()
        return digest[:24]

    @staticmethod
    def _parse_dt(value: Any) -> datetime | None:
        text = str(value or "").strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return None

    def snapshot(self) -> dict[str, Any]:
        return asdict(self.get_runtime_state())
