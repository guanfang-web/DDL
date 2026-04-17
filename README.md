# DDL Guardian

Desktop floating deadline manager for Windows.

## Core Features

- Floating panel + auto-collapse ball mode
- Quick add in-place (`title + ddl-text`)
- Edit due time in-place (`Edit` button on each open card)
- Daily review mode with one entry per day
- Top-K upgraded to **card list** (not table)
- Group-consistent color: same category uses same color chip
- Manual/after-add LLM regroup only
- Dynamic urgency bar per task
- Done list with fold/unfold section
- Countdown mode switch: `AUTO / MIN / HOUR / DAY`
- Loading animation for all LLM/network operations
- LLM-only group classification and strategy advice (no local heuristic fallback)
- Auto folder creation on D drive for each DDL event

## Install

```powershell
py -m pip install -r requirements.txt
```

## Configure

```powershell
copy .env.example .env
```

Required:

- `DMX_API_KEY`

Important options:

- `DMX_BASE_URL` (default: `https://www.dmxapi.cn`)
- `DMX_MODEL` (default: `gpt-4o-mini`)
- `TOP_K` (upcoming cards)
- `REVIEW_TOP_K` (review cards)
- `DONE_K` (done cards)
- `IDLE_BALL_SECONDS` (auto-collapse to ball)
- `LLM_INPUT_PRICE_PER_M_TOKENS` (default: `0.4`)
- `LLM_OUTPUT_PRICE_PER_M_TOKENS` (default: `2.4`)
- `ARTIFACT_ROOT_DIR` (default: `D:\DDL_Guardian`)
- `LICENSE_SERVER_URL` (default: `http://127.0.0.1:8787`)
- `LICENSE_PRODUCT_CODE` (default: `DDL-GUARDIAN-PRO`)
- `LICENSE_TRIAL_DAYS` (default: `14`)
- `LICENSE_ENFORCE` (`1` to require activation for write access)
- `LICENSE_PUBLIC_KEY_PATH` (default: `license_public.pem`)

## Run

```powershell
py -m app.main
```

## License Activation

The client now supports:

- trial mode with configurable trial days
- signed license token verification
- device-bound activation
- refresh from your own licensing server
- startup onboarding into authorization flow

Client flow:

1. Start the licensing server
2. Generate a public/private key pair
3. Put `license_public.pem` next to the client app, or set `LICENSE_PUBLIC_KEY_PEM`
4. Create a license on the server
5. Open the app tray menu and click `License`
6. Enter the license code and click `Activate`

Client UX:

- the commercial build opens with a license onboarding flow when no active license is found
- the floating app now includes a `Settings` page with workspace and license controls
- tray menu still includes a direct `License` entry

If `LICENSE_ENFORCE=1`, expired or missing licenses will block write actions such as:

- add/edit/delete DDL
- regroup
- plan generation
- review save/delete/LLM summarize

Server quick start:

```powershell
py -m pip install -r .\server\requirements.txt
py .\scripts\generate_license_keys.py
$env:LICENSE_ADMIN_TOKEN="replace-with-a-long-random-secret"
uvicorn server.app:app --host 0.0.0.0 --port 8787
```

Admin console:

- open `http://127.0.0.1:8787/admin`
- paste `LICENSE_ADMIN_TOKEN`
- create license codes from the web page
- view status, revoke, and reset activated devices

Create a license:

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

## Input Format

DDL text supports:

- `yy-mm-dd-hh`
- `mm-dd-hh` (current year)
- `dd-hh` (current year and month)

## Runtime Stats

Bottom-right stats show:

- total events count
- accumulated input tokens
- accumulated output tokens
- estimated total USD cost
- persisted across restarts (stored in SQLite)

Cost formula:

- `input_tokens / 1_000_000 * LLM_INPUT_PRICE_PER_M_TOKENS`
- `output_tokens / 1_000_000 * LLM_OUTPUT_PRICE_PER_M_TOKENS`

## Edit Due Time

1. Expand Top-K.
2. Click `Edit` on a card.
3. Update DDL text and click `Save`.
4. Click `Cancel` to exit edit mode.

## Folder Workflow

For each new DDL:

1. Create group folder under `ARTIFACT_ROOT_DIR`
2. Create event subfolder with date prefix + simplified title
3. Write `event_meta.txt`

When marked done:

- Add `.done` marker file
- Rename folder to `[DONE]_...` when possible

## LLM-Only Behavior

- Group classification, slug generation, and strategy generation all require successful LLM response.
- If LLM fails, the action is stopped and UI shows an error asking you to check:
  - `DMX_API_KEY`
  - `DMX_BASE_URL`
  - `DMX_MODEL`
  - network connectivity

## Build Standalone App (Double Click)

Option 1 (double click build):

- Run `build_app.bat`

Option 2 (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

Build output:

- one-file mode: `dist\DDLGuardian.exe`
- onedir mode: `powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1 -OneDir`

Distribution note:

- `.env` is no longer copied into `dist` by default
- `.env.example` and `license_public.pem` are copied next to the built app automatically if they exist in the project root
- keep `license_private.pem` only on your server
- only use `-IncludeEnvFile` for trusted local debug builds, never for customer-facing release artifacts

## Hotkeys (default)

- `Ctrl+Alt+D`: toggle ball/panel
- `Ctrl+Alt+F`: show/hide floating window
- `Ctrl+Alt+N`: focus quick add
- `Ctrl+Alt+Q`: quit
