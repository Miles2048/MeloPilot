# MeloPilot

[简体中文](README_CN.md) · **English**

## Let Codex or Claude Code set it up

**[AI setup guide](https://github.com/Miles2048/MeloPilot/blob/main/AI_SETUP.md)** · Copy this prompt into your AI client.

```text
Read the guide below and set up MeloPilot for my current AI client on this computer. Detect the platform, verify the download and reuse existing settings. If needed, open the sign-in window for me. Verify access without editing playlists.
https://raw.githubusercontent.com/Miles2048/MeloPilot/main/AI_SETUP.md
```

**[Windows x64](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-Windows-x64.zip)** · **[macOS Apple silicon](https://github.com/Miles2048/MeloPilot/releases/download/v0.10.0/MeloPilot-0.10.0-macOS-arm64.zip)** · [v0.10.0 Release](https://github.com/Miles2048/MeloPilot/releases/tag/v0.10.0)

Explore your Apple Music collection, turn it into a personal music journal, and manage playlists from Codex or Claude Code. MeloPilot runs locally as an MCP server. Your AI client writes the commentary and picks songs. MeloPilot retrieves the music data, matches recordings in your storefront, and verifies requested edits.

[Windows x64](#windows-x64-preview) · [Mac quick start](#mac-quick-start) · [Playlist controls](#playlist-controls) · [Build and test](#build-and-test)

## Personal Music Journal 2.0

> Make a portrait of my saved music and playlists. Skip my test playlists. Write me a letter about the songs I keep coming back to, map out a few moods, and make a separate poster. Leave my playlists unchanged.

A soundtrack with hundreds of tracks can dominate a library chart. The songs you pick for a road trip might tell another story. The full portrait puts these collections side by side, with separate counts for each.

| Feature | What to explore |
| --- | --- |
| Album collage | Up to nine Apple artwork thumbnails embedded in an offline HTML file. Switch between light and dark themes. |
| Letter and mood map | Read a personal interpretation of specific songs. Follow a mood to its playlists and expand their track samples. |
| Two views | Compare artists, genres and release decades. If one album title accounts for at least 25% and three tracks, and other music remains, switch to a view without it. |
| Collection calendar | See additions and removals between the final snapshots of recorded months. The first month sets a baseline. |
| Shareable poster | Ask for a separate SVG with a short music profile and totals. Playlist names and track lists stay out of the poster. Review the text before sharing. |

For a smaller report, name one playlist, select several, or ask for just your saved library. Try “Give each playlist five new songs with Apple Music links. Just show the report.” Generating a report does not edit playlists.

**How the numbers work.** Album names and artist credits are grouped as supplied. Genre tags may overlap. Recording codes, catalog IDs or library IDs help merge repeats. Saved songs and playlist entries overlap, so their totals should not be added. The journal uses collection data. It cannot infer actual play counts or listening time. Up to 13 months of local snapshots are retained, with gaps left unfilled.

<details>
<summary>MCP report parameters</summary>

Use `prepare_music_report` with scope `portrait`, `library`, `all_playlists` or `selected`. Pass `exclude_ids` for a portrait or all playlists, or `playlist_ids` for a selection. A full portrait syncs the library. Use `force_refresh` for fresh playlist tracks or `use_saved_library` for a previous library snapshot in library mode.

Call `generate_music_report` on the same connection within 30 minutes. Supply a title and letter, optional group notes, a short `personality`, and up to six `moods` with label, description and comma-separated one-based group numbers in groups. Set `share_poster` to true to save an SVG. Set `include_artwork` to false to skip Apple image requests. The renderer falls back to generated artwork. The client can provide up to ten recommendation IDs overall or per group.

</details>

## Windows x64 preview

Download the Windows x64 ZIP above for Windows 10 or 11 and extract it once into a permanent user folder. Keep `_internal` alongside `MeloPilot.exe`. The portable build includes the runtime. It is unsigned. Keep Windows security protections enabled.

1. Install Chrome. Run `01-register.cmd` once for each installed Codex or Claude Code CLI. Alternatively set the MCP command to the absolute path of `MeloPilot.exe`, with separate arguments `--web` and `--manage`. Use just `--web` for read-only access.
2. Run `02-login.cmd` and sign in yourself in the dedicated Chrome window. Restart your client and request `get_status`.
3. Use `03-mode.cmd` to review permissions. The default Smart policy prompts on removal. Windows confirmations default to No and expire after 45 seconds.
4. Private data lives in `%USERPROFILE%\.config\melopilot`. Reports and exported backups are in `MeloPilot Reports` and `MeloPilot Backups` under your user folder.

For a local build use Python 3.13 x64, uv and PowerShell 7. Run `./packaging/windows/build.ps1` from a clean checkout. CI tests offline and checks the extracted EXE without signing in. Real account playback and editing are not part of this test.

## Mac quick start

You need an Apple silicon Mac, Chrome, an Apple Music account with library access and a local MCP client. The ZIP bundles the runtime. No separate Python, Node.js or Playwright installation is needed. This preview has no Apple Developer ID signature or notarization. macOS may block it. Keep system protections enabled.

1. Download and extract `MeloPilot-0.10.0-macOS-arm64.zip` from the release assets. Keep the `_internal` directory. GitHub's source archives do not include the executable.
2. Run `01-安装.command` to install. Choose Codex or Claude Code if the corresponding CLI is available. Run `02-登录.command` to sign in personally in the dedicated Chrome window.
3. Restart your client and ask “Check MeloPilot status and list my playlists.” Look for `ready` and `library_access=true`. Use `03-权限模式.command` to change permissions.

**Upgrading or registering manually.** The installer preserves existing registrations. Set the executable to `~/Library/Application Support/MeloPilot/0.10.0/MeloPilot`, expanding the home directory, and pass `--web` and `--manage` as separate arguments. Restart and check the version with `get_status`. For read-only queries use only `--web`. The full journal and backup tools require management mode.

## Playlist controls

Search by partial name, inspect tracks, compare recordings across 2–25 playlists, or match up to ten title and artist pairs at once. Ask for a preview before applying any edit.

| Local mode | Create, append, rename | Remove a track |
| --- | --- | --- |
| Safe | Confirm | Confirm |
| Smart (default) | Automatic | Confirm |
| Auto | Automatic | Automatic |

Client permission prompts are separate. Auto mode allows connected management clients to make supported edits. Only connect clients you trust. Whole-playlist deletion and deleting songs from the library are unavailable.

- **Sync** with `sync_music_cache`. Unchanged playlists can be reused for up to 24 hours. Library sync scans every page and updates changed records locally. Backup and write checks always read live data.
- **Back up** with `backup_playlist`. Existing playlists are also backed up before edits. List and inspect snapshots with `list_playlist_backups` and `get_playlist_backup`. Export JSON or CSV to `~/MeloPilot Backups`. Exports contain metadata only and cannot be imported directly.
- **Undo** the latest verified edit with `undo_playlist_change`. Batch appends are undone one verified tail track at a time. A removed middle track can be appended with permission or restored in order in a new copy. Restoring a copy requires a nonempty snapshot with unique, mapped catalog IDs.
- **Verify** planned edits with `apply_playlist_change` and `get_operation`. For uncertain outcomes, reuse the original plan ID and check history with `list_operations` or `recover_operations`. Avoid resubmitting the change.

## Privacy

HTML and SVG files are saved under `~/MeloPilot Reports`. They can be viewed offline. Live queries and matching require internet access. Your AI client receives the requested metadata and samples under its own data policies. The dedicated browser profile, cache, snapshots and operation history in `~/.config/melopilot/` are private. Keep them out of shared folders. A new login changes the scope of accessible backups. Export important lists first.

## Build and test

Use Python 3.13 and uv. The offline tests need no Apple Music login.

```sh
export UV_CACHE_DIR="$PWD/.uv-cache"
uv sync --frozen --python 3.13
.venv/bin/python -m unittest discover
.venv/bin/python regression.py --preview
.venv/bin/python probe.py
packaging/macos/build.sh
```

The default server uses offline fixtures. Web mode exposes 10 read-only tools and management mode exposes 28 tools. The Apple silicon build writes the ZIP and SHA-256 file to `dist/`.

Derived from [davenadkarni/apple-music-mcp](https://github.com/davenadkarni/apple-music-mcp/tree/db7d89fc70978fc3851b50f08336fe423b0e78bb) under the [MIT license](LICENSE).
