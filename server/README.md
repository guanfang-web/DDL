# Licensing Server

Minimal FastAPI licensing service for `DDL Guardian`.

## Install

```powershell
py -m pip install -r .\server\requirements.txt
```

## Generate Keys

```powershell
py .\scripts\generate_license_keys.py
```

This creates:

- `license_private.pem`
- `license_public.pem`

By default the server reads these two files from the repository root. Copy `license_public.pem`
next to the client app or configure `LICENSE_PUBLIC_KEY_PATH`.

## Run

```powershell
$env:LICENSE_ADMIN_TOKEN="replace-with-a-long-random-secret"
uvicorn server.app:app --host 0.0.0.0 --port 8787
```

## Admin Console

After deployment, open:

```text
http://YOUR_HOST:8787/admin
```

Use the admin token to:

- create new license codes
- inspect activation status
- revoke a license
- reset device bindings

## Create License

```powershell
$headers = @{ "x-admin-token" = "replace-with-a-long-random-secret" }
$body = @{
  product_code = "DDL-GUARDIAN-PRO"
  edition = "Pro"
  customer_name = "Test User"
  customer_email = "user@example.com"
  max_devices = 2
  expires_at = "2027-03-15T00:00:00"
  feature_flags = @("core", "llm", "review")
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8787/api/admin/license/create `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $body
```

## Useful Admin APIs

- `GET /api/admin/licenses`
- `GET /api/admin/license/status?license_code=...`
- `POST /api/admin/license/revoke`
- `POST /api/admin/license/reset-devices`
