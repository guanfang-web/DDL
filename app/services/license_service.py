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
    _SERVER_ERROR_MAP = {
        "private key missing": "授权服务未配置私钥",
        "public key missing": "授权服务未配置公钥",
        "admin token not configured": "授权服务尚未完成初始化",
        "invalid admin token": "授权服务管理员令牌无效",
        "invalid license token": "授权令牌无效",
        "product code mismatch": "产品编码不匹配",
        "license expired": "授权已过期",
        "license not found": "未找到该授权",
        "device limit reached": "该授权已达到设备数量上限",
        "token binding mismatch": "授权与当前设备不匹配",
        "invalid refresh token": "刷新凭证无效",
    }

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

    @staticmethod
    def _describe_status(status: str) -> str:
        return {
            "active": "已激活",
            "trial": "试用中",
            "expired": "已过期",
            "invalid": "无效",
            "revoked": "已停用",
        }.get(status, status)

    @staticmethod
    def _describe_edition(edition: str) -> str:
        return {
            "Trial": "试用版",
            "Invalid": "无效授权",
            "Pro": "专业版",
            "Standard": "标准版",
            "Enterprise": "企业版",
        }.get(edition, edition)

    @classmethod
    def _translate_server_detail(cls, detail: str) -> str:
        text = detail.strip()
        if text.startswith("license "):
            return f"授权状态异常：{cls._describe_status(text.split(' ', 1)[1])}"
        return cls._SERVER_ERROR_MAP.get(text, text)

    @classmethod
    def _humanize_request_error(cls, action: str, exc: Exception) -> str:
        if isinstance(exc, requests.Timeout):
            return f"{action}失败：请求超时，请稍后重试"
        if isinstance(exc, requests.ConnectionError):
            return f"{action}失败：无法连接授权服务器"
        if isinstance(exc, requests.HTTPError) and exc.response is not None:
            try:
                detail = str(exc.response.json().get("detail") or "").strip()
            except Exception:
                detail = ""
            if detail:
                return f"{action}失败：{cls._translate_server_detail(detail)}"
        return f"{action}失败：{exc}"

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
                    message=self.last_error or "授权令牌无效",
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
            return LicenseActivationResult(False, "请输入授权码", self.get_runtime_state())
        if not self.server_url:
            return LicenseActivationResult(False, "未配置 LICENSE_SERVER_URL", self.get_runtime_state())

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
            return LicenseActivationResult(False, self._humanize_request_error("激活", exc), self.get_runtime_state())

        token = str(data.get("license_token") or "")
        refresh_token = str(data.get("refresh_token") or "")
        if not token:
            return LicenseActivationResult(False, "激活失败：服务端未返回授权令牌", self.get_runtime_state())
        payload = self._verify_payload(token)
        if payload is None:
            return LicenseActivationResult(False, self.last_error or "激活失败：授权令牌无效", self.get_runtime_state())

        self.store.save_token(token)
        self.store.save_refresh_token(refresh_token)
        self.store.save_license_code(code)
        self.store.save_last_verified_at(datetime.now().isoformat(timespec="seconds"))
        runtime = self._runtime_from_payload(payload)
        return LicenseActivationResult(True, "授权已激活", runtime)

    def refresh(self) -> LicenseActivationResult:
        token = self.store.load_token()
        refresh_token = self.store.load_refresh_token()
        if not token:
            return LicenseActivationResult(False, "当前未保存授权信息", self.get_runtime_state())
        if not self.server_url:
            return LicenseActivationResult(False, "未配置 LICENSE_SERVER_URL", self.get_runtime_state())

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
            return LicenseActivationResult(False, self._humanize_request_error("刷新", exc), self.get_runtime_state())

        next_token = str(data.get("license_token") or "")
        next_refresh = str(data.get("refresh_token") or refresh_token)
        if not next_token:
            return LicenseActivationResult(False, "刷新失败：服务端未返回授权令牌", self.get_runtime_state())
        payload = self._verify_payload(next_token)
        if payload is None:
            return LicenseActivationResult(False, self.last_error or "刷新失败：授权令牌无效", self.get_runtime_state())

        self.store.save_token(next_token)
        self.store.save_refresh_token(next_refresh)
        self.store.save_last_verified_at(datetime.now().isoformat(timespec="seconds"))
        runtime = self._runtime_from_payload(payload)
        return LicenseActivationResult(True, "授权已刷新", runtime)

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
            return f"{self._describe_edition(runtime.edition)}已激活"
        if runtime.status == "trial":
            return f"试用剩余 {runtime.days_left} 天"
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
        message = f"{self._describe_edition(edition)}已激活"
        writable = status == "active"
        if status == "expired":
            message = "授权已过期"
            writable = False
        elif status != "active":
            message = f"授权状态异常：{self._describe_status(status)}"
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
            message=f"试用剩余 {days_left} 天" if active_trial else "试用已过期",
            expires_at=expires_at,
            days_left=days_left,
            is_activated=False,
            is_writable=active_trial or not self.enforce,
            feature_flags={"core", "llm", "review"},
        )

    def _verify_payload(self, token: str) -> dict[str, Any] | None:
        if not self.public_key_pem:
            self.last_error = "缺少 LICENSE_PUBLIC_KEY_PEM 或 LICENSE_PUBLIC_KEY_PATH"
            return None
        try:
            payload = verify_token(token, self.public_key_pem)
        except Exception as exc:
            self.last_error = str(exc)
            return None
        if str(payload.get("product_code") or "") != self.product_code:
            self.last_error = "授权令牌与产品不匹配"
            return None
        if str(payload.get("device_id") or "") != self.device_id:
            self.last_error = "授权令牌与当前设备不匹配"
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
