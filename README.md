**English** · [Tiếng Việt](README.vi.md)

# rea-desktop

A desktop app for macOS (Apple silicon) and Windows that reverse-engineers how a video was made. Drop in a
video and rea-desktop tells you, shot by shot, whether it is live action, AI-generated, 3D, a code render or a
screen capture. It writes a prompt to recreate each shot, separates voice / music / sound effects, extracts
subtitles, and suggests a remake plan.

It also works as an **MCP server**, so Claude (Desktop or Code) and Codex can analyze videos, look at each
shot and write the prompts for you.

The analysis engine is the open-source [rea-video](https://github.com/JuneYaooo/rea-video) (Apache-2.0),
pinned in `vendor/rea-video`.

![Analyze screen](docs/images/analyze-en.png)

## Privacy

Everything runs on your computer. Videos, frames and audio never leave it, unless you turn on the optional
VLM in Settings and enter your own API key: then frames and short clips of the videos you analyze with VLM are
sent to that service. The only other network use is the one-time download of the analysis models (about
450 MB, from github.com and modelscope.cn, checked with SHA-256) and the update check (asks GitHub which
version is the newest; can be turned off in Settings). No telemetry: the usage reporting built into
onnxruntime, a library the analysis uses, is switched off (see [docs/07-security.md](docs/07-security.md), in
Vietnamese).

## Install

> Download the installers from the [latest release](https://github.com/kieutrannhu/rea-video-desktop/releases/latest).

| | |
|---|---|
| macOS 12+ on Apple silicon (M1 or newer) | `rea-desktop-<version>-mac-arm64.dmg`: drag the app into Applications |
| Windows 10 / 11 (64-bit) | `rea-desktop-setup-<version>-windows-x64.exe`: no administrator rights needed |

The installers are **not code-signed**, so the first launch shows a warning:

- **macOS:** open the app once, click *Done*, then go to *System Settings → Privacy & Security* and click
  *Open Anyway*.
- **Windows:** on "Windows protected your PC", click *More info → Run anyway*.

On first start the app downloads its analysis models (about 450 MB, once). After that it works offline.
The app is in English by default; switch to Vietnamese in *Settings → Language*.

## Updates

From version 0.2.0 the app checks GitHub for a new version when it opens and once a day (it only asks which
version is the newest). A notice appears in the sidebar; open it and click **Update**. The app downloads
the installer, checks its signature, closes, installs and opens again. Your analyses, settings and AI
connections are kept. *Settings → Updates* turns the check off, installs updates automatically when you
close the app, or offers test versions.

## Use it with Claude or Codex (MCP)

Open **Connect AI** in the app and click **Connect** for Claude Desktop, Claude Code or Codex. The app adds
only its own `rea-desktop` entry, keeps a backup of the old config file and leaves your other MCP servers
alone. Restart the AI app, then ask, for example:

> Use rea-desktop to analyze the video ~/Downloads/my-video.mp4, then look at each shot and write a prompt for every shot.

Claude analyzes the video, looks at the key frames of each shot and sends back its judgment and prompts; the
Result screen of the app shows them right away. Analyses also run while the app window is closed.

![Connect AI screen](docs/images/connect-en.png)

## Build from source

Requirements: [uv](https://docs.astral.sh/uv/) (installs Python 3.12 if needed) and, for development,
ffmpeg on the PATH (`brew install ffmpeg` / `winget install Gyan.FFmpeg`). The installers bundle their own
ffmpeg.

```bash
uv sync                     # set up the environment
uv run rea-desktop          # open the app window
uv run rea-desktop info     # versions and data folders
uv run rea-desktop analyze ~/Downloads/video.mp4   # analyze in the terminal (Ctrl+C cancels)
uv run rea-desktop mcp      # MCP server over stdio (for Claude / Codex)
```

`analyze` options: `--force` (analyze again a video that already has a result), `--vlm` (use the VLM set in
the `REA_VLM_*` variables: sends frames out and is billed), `--json`. Exit codes: 0 done, 1 failed, 2 bad
arguments, 130 cancelled. Set `REA_DESKTOP_DATA_DIR` to try things without touching your real history.

### Checks

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest -q                           # fast tests
uv run pytest -m slow -q                   # runs the real core on sample videos, incl. MCP over stdio (~6 min)
uv run pytest -m e2e -q -p no:playwright   # Playwright drives Chrome through every screen, light + dark
```

### Installers

- macOS: `bash scripts/build_mac.sh` → `packaging/dist/rea-desktop-<version>-mac-arm64.dmg`. ffmpeg is built
  from the official sources (GPL build with libx264); details in `packaging/FFMPEG.md`.
- Windows: `scripts/build_windows.ps1` on a Windows PC; see [docs/build-windows.md](docs/build-windows.md).
- GitHub Actions: `build-mac` and `build-windows` build and check each installer (Actions tab → *Run
  workflow*). Pushing a version tag (`git tag v0.2.0 && git push origin v0.2.0`) runs `release`, which builds
  both and creates a **draft** release with the installers, `SHA256SUMS` and its signature
  (`SHA256SUMS.sig`, checked by the in-app updater); it reaches users only after someone clicks *Publish
  release*. Tags with a suffix (`v0.3.0-rc.1`) become pre-releases, offered only to users who turn on test
  versions. The full process is in [docs/09-release.md](docs/09-release.md) (in Vietnamese).

## Project layout

```
backend/rea_desktop/   the app (adapters, core, web, mcp, desktop.py, cli.py)
  web/i18n/            all UI text: en.json and vi.json
vendor/rea-video/      analysis core (never edited; see vendor/UPSTREAM.md, vendor/PATCHES.md)
packaging/             PyInstaller spec, installers, ffmpeg notes
tests/                 pytest
docs/                  requirements, architecture, data, UX, security, test report, release and
                       maintenance guides, project status (in Vietnamese)
```

## License

rea-desktop is licensed under the [Apache License 2.0](LICENSE) (see also [NOTICE](NOTICE)). Third-party
components:

- rea-video: Apache-2.0 (`vendor/rea-video/LICENSE`, `vendor/rea-video/NOTICE`).
- ffmpeg (bundled in the installers): GPL; AI models and Python packages: see
  [THIRD_PARTY_NOTICES.md](backend/rea_desktop/licenses/THIRD_PARTY_NOTICES.md), also shown in the app under
  *Settings → About*.
