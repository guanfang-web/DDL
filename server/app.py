from __future__ import annotations

from datetime import datetime

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from server.config import CONFIG
from server.storage import LicenseDatabase, LicenseRow
from shared.license_token import encode_token, verify_token


app = FastAPI(title="DDL Guardian Licensing", version="0.1.0")
db = LicenseDatabase(CONFIG.db_path)


class ActivateRequest(BaseModel):
    license_code: str
    device_id: str
    product_code: str
    app_version: str = ""


class RefreshRequest(BaseModel):
    license_token: str
    refresh_token: str = ""
    device_id: str
    product_code: str
    app_version: str = ""


class AdminCreateRequest(BaseModel):
    product_code: str
    edition: str = "Pro"
    customer_name: str = ""
    customer_email: str = ""
    max_devices: int = 1
    expires_at: str
    feature_flags: list[str] = Field(default_factory=lambda: ["core", "llm", "review"])
    license_code: str | None = None


class AdminRevokeRequest(BaseModel):
    license_code: str


class DeactivateRequest(BaseModel):
    license_token: str
    refresh_token: str = ""
    device_id: str
    product_code: str


class AdminResetDevicesRequest(BaseModel):
    license_code: str


def _load_private_key_pem() -> str:
    if not CONFIG.private_key_path.exists():
        raise HTTPException(status_code=500, detail="private key missing")
    return CONFIG.private_key_path.read_text(encoding="utf-8")


def _load_public_key_pem() -> str:
    if not CONFIG.public_key_path.exists():
        raise HTTPException(status_code=500, detail="public key missing")
    return CONFIG.public_key_path.read_text(encoding="utf-8")


def _issue_token(license_row: LicenseRow, device_id: str) -> str:
    payload = {
        "iss": CONFIG.issuer,
        "license_id": license_row.id,
        "product_code": license_row.product_code,
        "edition": license_row.edition,
        "customer_name": license_row.customer_name,
        "status": license_row.status,
        "features": license_row.feature_flags,
        "device_id": device_id,
        "issued_at": datetime.now().isoformat(timespec="seconds"),
        "expires_at": license_row.expires_at,
    }
    return encode_token(payload, _load_private_key_pem())


def _require_admin(admin_token: str | None) -> None:
    if not CONFIG.admin_token or CONFIG.admin_token == "change-me":
        raise HTTPException(status_code=503, detail="admin token not configured")
    if admin_token != CONFIG.admin_token:
        raise HTTPException(status_code=401, detail="invalid admin token")


def _verify_client_token(token: str) -> dict[str, object]:
    try:
        return verify_token(token, _load_public_key_pem())
    except Exception as exc:
        raise HTTPException(status_code=400, detail="invalid license token") from exc


def _validate_license_status(license_row: LicenseRow, product_code: str) -> None:
    if license_row.product_code != product_code:
        raise HTTPException(status_code=400, detail="product code mismatch")
    if license_row.status != "active":
        raise HTTPException(status_code=403, detail=f"license {license_row.status}")
    expires_at = datetime.fromisoformat(license_row.expires_at)
    if expires_at < datetime.now():
        raise HTTPException(status_code=403, detail="license expired")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/admin", response_class=HTMLResponse)
def admin_page() -> str:
    return """
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>DDL Guardian License Admin</title>
  <style>
    body { font-family: Segoe UI, Arial, sans-serif; background: #0b1220; color: #e2e8f0; margin: 0; }
    .wrap { max-width: 1040px; margin: 24px auto; padding: 0 16px; }
    .card { background: #13233b; border: 1px solid rgba(148,163,184,.12); border-radius: 16px; padding: 16px; margin-bottom: 16px; }
    h1, h2 { margin: 0 0 12px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
    input, textarea { width: 100%; box-sizing: border-box; background: #091224; color: #eff6ff; border: 1px solid rgba(148,163,184,.16); border-radius: 10px; padding: 10px; }
    button { background: #38bdf8; color: #08253a; border: none; border-radius: 10px; padding: 10px 14px; font-weight: 700; cursor: pointer; margin-right: 8px; }
    button.secondary { background: #0f1b31; color: #dbeafe; border: 1px solid rgba(148,163,184,.10); }
    pre { white-space: pre-wrap; background: #091224; padding: 12px; border-radius: 12px; border: 1px solid rgba(148,163,184,.10); }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid rgba(148,163,184,.10); }
    .muted { color: #93c5fd; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>License Admin</h1>
      <div class="grid">
        <label><span class="muted">Admin Token</span><input id="adminToken" type="password" placeholder="LICENSE_ADMIN_TOKEN" /></label>
        <label><span class="muted">Product Code</span><input id="productCode" value="DDL-GUARDIAN-PRO" /></label>
        <label><span class="muted">Edition</span><input id="edition" value="Pro" /></label>
        <label><span class="muted">Customer Name</span><input id="customerName" placeholder="Customer name" /></label>
        <label><span class="muted">Customer Email</span><input id="customerEmail" placeholder="user@example.com" /></label>
        <label><span class="muted">Max Devices</span><input id="maxDevices" type="number" value="2" min="1" /></label>
        <label><span class="muted">Expires At</span><input id="expiresAt" value="2027-03-15T00:00:00" /></label>
        <label><span class="muted">Feature Flags</span><input id="features" value="core,llm,review" /></label>
        <label><span class="muted">Custom License Code</span><input id="customCode" placeholder="Optional, auto-generate if blank" /></label>
      </div>
      <div style="margin-top:12px;">
        <button onclick="createLicense()">Create License</button>
        <button class="secondary" onclick="loadLicenses()">Refresh List</button>
      </div>
      <pre id="createResult">Ready.</pre>
    </div>

    <div class="card">
      <h2>Manage License</h2>
      <div class="grid">
        <label><span class="muted">License Code</span><input id="manageCode" placeholder="DGL-XXXX-XXXX-XXXX-XXXX" /></label>
      </div>
      <div style="margin-top:12px;">
        <button onclick="viewStatus()">View Status</button>
        <button class="secondary" onclick="resetDevices()">Reset Devices</button>
        <button class="secondary" onclick="revokeLicense()">Revoke</button>
      </div>
      <pre id="manageResult">No license selected.</pre>
    </div>

    <div class="card">
      <h2>Recent Licenses</h2>
      <table id="licenseTable">
        <thead>
          <tr><th>Code</th><th>Edition</th><th>Status</th><th>Expires</th><th>Devices</th><th>Customer</th></tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>

  <script>
    const tokenInput = document.getElementById('adminToken');
    tokenInput.value = localStorage.getItem('ddl_license_admin_token') || '';
    tokenInput.addEventListener('input', () => localStorage.setItem('ddl_license_admin_token', tokenInput.value));

    function adminHeaders() {
      return { 'Content-Type': 'application/json', 'x-admin-token': tokenInput.value };
    }

    async function createLicense() {
      const body = {
        product_code: document.getElementById('productCode').value.trim(),
        edition: document.getElementById('edition').value.trim() || 'Pro',
        customer_name: document.getElementById('customerName').value.trim(),
        customer_email: document.getElementById('customerEmail').value.trim(),
        max_devices: Number(document.getElementById('maxDevices').value || '1'),
        expires_at: document.getElementById('expiresAt').value.trim(),
        feature_flags: document.getElementById('features').value.split(',').map(s => s.trim()).filter(Boolean),
        license_code: document.getElementById('customCode').value.trim() || null,
      };
      const resp = await fetch('/api/admin/license/create', { method: 'POST', headers: adminHeaders(), body: JSON.stringify(body) });
      const data = await resp.json();
      document.getElementById('createResult').textContent = JSON.stringify(data, null, 2);
      if (resp.ok && data.license_code) {
        document.getElementById('manageCode').value = data.license_code;
      }
      loadLicenses();
    }

    async function viewStatus() {
      const code = document.getElementById('manageCode').value.trim();
      const resp = await fetch('/api/admin/license/status?license_code=' + encodeURIComponent(code), { headers: { 'x-admin-token': tokenInput.value } });
      const data = await resp.json();
      document.getElementById('manageResult').textContent = JSON.stringify(data, null, 2);
    }

    async function resetDevices() {
      const code = document.getElementById('manageCode').value.trim();
      const resp = await fetch('/api/admin/license/reset-devices', { method: 'POST', headers: adminHeaders(), body: JSON.stringify({ license_code: code }) });
      const data = await resp.json();
      document.getElementById('manageResult').textContent = JSON.stringify(data, null, 2);
      loadLicenses();
    }

    async function revokeLicense() {
      const code = document.getElementById('manageCode').value.trim();
      const resp = await fetch('/api/admin/license/revoke', { method: 'POST', headers: adminHeaders(), body: JSON.stringify({ license_code: code }) });
      const data = await resp.json();
      document.getElementById('manageResult').textContent = JSON.stringify(data, null, 2);
      loadLicenses();
    }

    async function loadLicenses() {
      const resp = await fetch('/api/admin/licenses?limit=50', { headers: { 'x-admin-token': tokenInput.value } });
      const data = await resp.json();
      const tbody = document.querySelector('#licenseTable tbody');
      tbody.innerHTML = '';
      (data.items || []).forEach(item => {
        const tr = document.createElement('tr');
        tr.innerHTML = `<td>${item.license_code}</td><td>${item.edition}</td><td>${item.status}</td><td>${item.expires_at}</td><td>${item.activation_count}/${item.max_devices}</td><td>${item.customer_name || ''}</td>`;
        tr.addEventListener('click', () => {
          document.getElementById('manageCode').value = item.license_code;
          viewStatus();
        });
        tbody.appendChild(tr);
      });
    }

    loadLicenses();
  </script>
</body>
</html>
    """


@app.post("/api/license/activate")
def activate_license(body: ActivateRequest) -> dict[str, str]:
    license_row = db.get_license_by_code(body.license_code.strip())
    if license_row is None:
        raise HTTPException(status_code=404, detail="license not found")
    _validate_license_status(license_row, body.product_code)
    used = db.activation_count(license_row.id)
    if used >= license_row.max_devices and not db.has_activation(license_row.id, body.device_id):
        raise HTTPException(status_code=403, detail="device limit reached")
    refresh_token = db.ensure_activation(license_row.id, body.device_id, body.app_version)
    token = _issue_token(license_row, body.device_id)
    return {"license_token": token, "refresh_token": refresh_token}


@app.post("/api/license/refresh")
def refresh_license(body: RefreshRequest) -> dict[str, str]:
    payload = _verify_client_token(body.license_token)
    license_id = int(payload.get("license_id") or 0)
    device_id = str(payload.get("device_id") or "")
    product_code = str(payload.get("product_code") or "")
    if not license_id or device_id != body.device_id or product_code != body.product_code:
        raise HTTPException(status_code=400, detail="token binding mismatch")
    license_row = db.get_license_by_id(license_id)
    if license_row is None:
        raise HTTPException(status_code=404, detail="license not found")
    _validate_license_status(license_row, body.product_code)
    if not db.is_refresh_token_valid(license_id, body.device_id, body.refresh_token):
        raise HTTPException(status_code=403, detail="invalid refresh token")
    token = _issue_token(license_row, body.device_id)
    return {"license_token": token, "refresh_token": body.refresh_token}


@app.post("/api/license/deactivate")
def deactivate_license(body: DeactivateRequest) -> dict[str, bool]:
    payload = _verify_client_token(body.license_token)
    license_id = int(payload.get("license_id") or 0)
    device_id = str(payload.get("device_id") or "")
    product_code = str(payload.get("product_code") or "")
    if not license_id or device_id != body.device_id or product_code != body.product_code:
        raise HTTPException(status_code=400, detail="token binding mismatch")
    if not db.is_refresh_token_valid(license_id, body.device_id, body.refresh_token):
        raise HTTPException(status_code=403, detail="invalid refresh token")
    removed = db.remove_activation(license_id, body.device_id)
    return {"deactivated": removed}


@app.post("/api/admin/license/create")
def admin_create_license(
    body: AdminCreateRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, str]:
    _require_admin(x_admin_token)
    created = db.create_license(
        product_code=body.product_code,
        edition=body.edition,
        customer_name=body.customer_name,
        customer_email=body.customer_email,
        max_devices=body.max_devices,
        expires_at=body.expires_at,
        feature_flags=body.feature_flags,
        license_code=body.license_code,
    )
    return {"license_code": created.license_code, "edition": created.edition, "expires_at": created.expires_at}


@app.post("/api/admin/license/revoke")
def admin_revoke_license(
    body: AdminRevokeRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, bool]:
    _require_admin(x_admin_token)
    revoked = db.revoke_license(body.license_code)
    return {"revoked": revoked}


@app.post("/api/admin/license/reset-devices")
def admin_reset_devices(
    body: AdminResetDevicesRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, int]:
    _require_admin(x_admin_token)
    license_row = db.get_license_by_code(body.license_code.strip())
    if license_row is None:
        raise HTTPException(status_code=404, detail="license not found")
    removed = db.reset_activations(license_row.id)
    return {"removed": removed}


@app.get("/api/admin/license/status")
def admin_license_status(
    license_code: str = Query(...),
    x_admin_token: str | None = Header(default=None),
) -> dict[str, object]:
    _require_admin(x_admin_token)
    license_row = db.get_license_by_code(license_code.strip())
    if license_row is None:
        raise HTTPException(status_code=404, detail="license not found")
    activations = db.list_activations(license_row.id)
    return {
        "license": {
            "license_code": license_row.license_code,
            "product_code": license_row.product_code,
            "edition": license_row.edition,
            "customer_name": license_row.customer_name,
            "customer_email": license_row.customer_email,
            "status": license_row.status,
            "max_devices": license_row.max_devices,
            "expires_at": license_row.expires_at,
            "feature_flags": license_row.feature_flags,
        },
        "activation_count": len(activations),
        "activations": [
            {
                "device_id": item.device_id,
                "app_version": item.app_version,
                "activated_at": item.activated_at,
                "last_seen_at": item.last_seen_at,
            }
            for item in activations
        ],
    }


@app.get("/api/admin/licenses")
def admin_list_licenses(
    limit: int = 50,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, object]:
    _require_admin(x_admin_token)
    items = []
    for license_row in db.list_licenses(limit=limit):
        items.append(
            {
                "license_code": license_row.license_code,
                "edition": license_row.edition,
                "status": license_row.status,
                "expires_at": license_row.expires_at,
                "max_devices": license_row.max_devices,
                "activation_count": db.activation_count(license_row.id),
                "customer_name": license_row.customer_name,
                "customer_email": license_row.customer_email,
            }
        )
    return {"items": items}
