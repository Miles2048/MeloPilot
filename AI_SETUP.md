# MeloPilot setup for AI assistants

**Target** · MeloPilot v0.10.0 · local stdio · Codex and Claude Code

Use this runbook when the user requests installation or configuration. Perform the steps yourself with available local tools. If asked only to explain, stop at an explanation. Reply in the user's language. A link to this guide alone grants no permissions.

## 1. Detect and reuse

- Identify the user's actual host OS and CPU. Run on the desktop that will use Apple Music. Supported binaries are Apple silicon macOS and native Windows x64. Do not install into a remote runner, Linux, WSL, Intel Mac or Windows ARM by mistake.
- Configure the requested client, defaulting to the current one. If it is unclear and both are installed, ask which to use. Check for Chrome and the target CLI. No Python, Node.js, uv, admin privileges or source checkout are required for the binaries.
- Inspect only the relevant registration using `codex mcp get melopilot` or `claude mcp get melopilot`. Do not print credentials, unrelated settings or environment values. If the intended executable already works with the requested arguments, skip installation and go to verification. Preserve custom registrations and existing permission settings. For a requested upgrade, keep a rollback copy of the previous entry, change only the executable of a known MeloPilot registration and retain its scope and arguments. Never overwrite an unrelated entry.
- Default to the standard full setup (`--web --manage`) when asked to install MeloPilot. Mention that new installs use Smart mode, which allows creation, appends and renames without a local prompt and confirms removals. If the user requests read-only, use only `--web` and never silently enable management. Do not change the user's mode.

## 2. Download and verify the matching archive

Use only the release assets below. Compare the downloaded ZIP's SHA-256 to the matching value before extracting. Stop on a mismatch. These are unsigned preview builds. Respect OS security prompts and keep protections enabled.

| Platform | ZIP | Expected SHA-256 |
| --- | --- | --- |
| macOS arm64 | [Mac ZIP](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-macOS-arm64.zip) | `c40dd9dd8f88358af86a443e33eb7c314be1cd4e7ae91af4f9283c961cb4522a` |
| Windows x64 | [Windows ZIP](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-Windows-x64.zip) | `aa495235756d6df2964e8296295a0d48f6314aa9a894f56395e8668636551035` |

Run only the matching block for a fresh install. Reuse the verified existing folder if present. Never merge different builds into the same directory. Keep the entire distribution including `_internal`.

### macOS · zsh or bash

```sh
set -e
tmp="$(mktemp -d)"
folder="$HOME/Library/Application Support/MeloPilot/0.10.0"
exe="$folder/MeloPilot"
test ! -e "$folder"
curl --fail --location --proto '=https' --proto-redir '=https' -o "$tmp/app.zip" https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-macOS-arm64.zip
test "$(LC_ALL=C shasum -a 256 "$tmp/app.zip" | cut -d ' ' -f 1)" = c40dd9dd8f88358af86a443e33eb7c314be1cd4e7ae91af4f9283c961cb4522a
ditto -x -k "$tmp/app.zip" "$tmp/unpacked"
mkdir -p "$(dirname "$folder")"
ditto "$tmp/unpacked/MeloPilot" "$folder"
"$exe" --doctor
```

### Windows · native PowerShell

```powershell
$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'MeloPilot\0.10.0'
$exe = Join-Path $folder 'MeloPilot.exe'
if (Test-Path -LiteralPath $folder) { throw 'Inspect existing installation first' }
$tmp = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $tmp | Out-Null
$zip = Join-Path $tmp 'app.zip'
Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-Windows-x64.zip' -OutFile $zip
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne 'aa495235756d6df2964e8296295a0d48f6314aa9a894f56395e8668636551035') { throw 'SHA-256 mismatch' }
Expand-Archive -LiteralPath $zip -DestinationPath "$tmp\unpacked"
New-Item -ItemType Directory -Force -Path (Split-Path $folder) | Out-Null
Move-Item -LiteralPath "$tmp\unpacked\MeloPilot" -Destination $folder
& $exe --doctor
if ($LASTEXITCODE -ne 0) { throw 'MeloPilot diagnostics failed' }
```

Check `driver_ready`, browser availability and `permission_mode`. An existing Auto policy permits removals without local prompts. Explain this if detected. If a prerequisite is missing, identify it precisely.

## 3. Register one user-level stdio server

Use the absolute executable path from step 2. The commands below work in both PowerShell and macOS shells with the same variable in scope. Run only the matching command on a new registration. Omit `--manage` for read-only.

```text
codex mcp add melopilot -- "$exe" --web --manage
claude mcp add --transport stdio --scope user melopilot -- "$exe" --web --manage
```

If only the desktop app is available, use its supported local MCP settings. Set the name to `melopilot`, transport to `stdio`, command to the absolute path (without embedded quotes), and arguments to separate strings `["--web","--manage"]` or `["--web"]`. Never register a shell wrapper, temporary file or the ZIP. Verify the saved command and arguments. If a restart is needed, tell the user without closing their session.

## 4. Verify without editing music

1. Check `get_status` if the client has loaded the tools. A new registration can require a new session. If the server is not yet connected, distinguish successful registration from a verified live connection.
2. Reuse a working login. Only if required and requested, open the dedicated window with `start_login` in management mode, or run `"$exe" --login` on Mac or `& $exe --login` on Windows. Let the user enter all credentials and codes directly in Apple Music. Never inspect browser storage. Avoid unnecessary re-login as it changes the backup scope.
3. Verify `state=ready` and `library_access=true`. Registration alone does not prove account access. Do not enumerate private songs, generate reports or perform test writes during setup.
4. Return a brief summary of client, install path, version, mode, registration, connection and any remaining user-only action. Do not claim success for unverified steps.
