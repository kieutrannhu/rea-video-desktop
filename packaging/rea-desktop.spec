# PyInstaller spec for the app, onedir.
#   macOS (Apple Silicon): rea-desktop.app, built by scripts/build_mac.sh
#   Windows (x64): folder rea-desktop/ with rea-desktop.exe (window) + rea-desktop-cli.exe (console, for
#   `mcp` / `analyze`), built by scripts/build_windows.ps1
# -*- mode: python -*-
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is set by PyInstaller
sys.path.insert(0, str(ROOT / "backend"))
from packaging.version import Version  # noqa: E402

from rea_desktop import __version__  # noqa: E402

IS_WIN = sys.platform == "win32"
# macOS: built by packaging/build_ffmpeg_mac.sh. Windows: gyan.dev release fetched by scripts/build_windows.ps1
FFMPEG_BIN = ROOT / "packaging" / "build" / ("ffmpeg-win" if IS_WIN else "ffmpeg") / "bin"
EXE_SUFFIX = ".exe" if IS_WIN else ""

datas, binaries, hiddenimports = [], [], []

# our package: templates, static files, i18n, licenses; lazily imported modules
datas += collect_data_files("rea_desktop")
hiddenimports += collect_submodules("rea_desktop")

# the analysis core and what it loads lazily or as data
for pkg in ("rea_video", "videomd", "rapidocr_onnxruntime", "sherpa_onnx", "onnxruntime"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

hiddenimports += collect_submodules("uvicorn")
if IS_WIN:
    hiddenimports += ["keyring.backends.Windows", "win32ctypes.core"]
    # pywebview picks its Windows backend at run time; WebView2 DLLs come from the webview / clr hooks
    hiddenimports += ["webview.platforms.winforms", "webview.platforms.edgechromium", "clr"]
else:
    hiddenimports += ["keyring.backends.macOS"]
# the MCP SDK minus its own command-line tool (needs typer, not used by us)
hiddenimports += collect_submodules("mcp", filter=lambda name: not name.startswith("mcp.cli"))
# packages found through entry points / importlib.metadata at run time
for dist in ("keyring", "mcp", "fastapi", "pydantic", "rea-video", "rea-desktop", "videomd"):
    datas += copy_metadata(dist)

# ffmpeg / ffprobe, found at run time in <_MEIPASS>/ffmpeg (core/proc.py)
binaries += [(str(FFMPEG_BIN / f"ffmpeg{EXE_SUFFIX}"), "ffmpeg"), (str(FFMPEG_BIN / f"ffprobe{EXE_SUFFIX}"), "ffmpeg")]
if IS_WIN:
    datas += [(str(ROOT / "packaging" / "FFMPEG_WINDOWS.md"), "ffmpeg"),
              (str(FFMPEG_BIN.parent / "LICENSE"), "ffmpeg")]
else:
    datas += [(str(ROOT / "packaging" / "FFMPEG.md"), "ffmpeg")]
# the core's own license files travel with the app (Apache-2.0 requires it)
datas += [(str(ROOT / "LICENSE"), "licenses/rea-desktop"), (str(ROOT / "NOTICE"), "licenses/rea-desktop")]
datas += [(str(ROOT / "vendor" / "rea-video" / "LICENSE"), "licenses/rea-video"),
          (str(ROOT / "vendor" / "rea-video" / "NOTICE"), "licenses/rea-video")]

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "backend")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "playwright", "pyright"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821


def make_exe(name, console):
    return EXE(  # noqa: F821
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        console=console,
        target_arch=None if IS_WIN else "arm64",
        codesign_identity=None,  # macOS: ad-hoc signing (no Developer ID yet)
        icon=str(ROOT / "packaging" / "rea-desktop.ico") if IS_WIN else None,
    )


if IS_WIN:
    # Two programs, one folder: a GUI program has no stdin/stdout on Windows, and MCP talks over them.
    gui = make_exe("rea-desktop", console=False)
    cli = make_exe("rea-desktop-cli", console=True)
    coll = COLLECT(gui, cli, a.binaries, a.datas, name="rea-desktop")  # noqa: F821
else:
    # a windowed app; `rea-desktop mcp` / `analyze` still work from a terminal on macOS
    coll = COLLECT(make_exe("rea-desktop", console=False), a.binaries, a.datas, name="rea-desktop")  # noqa: F821
    app = BUNDLE(  # noqa: F821
        coll,
        name="rea-desktop.app",
        icon=str(ROOT / "packaging" / "rea-desktop.icns"),
        bundle_identifier="local.readesktop.app",
        version=__version__,
        info_plist={
            "CFBundleName": "rea-desktop",
            "CFBundleDisplayName": "rea-desktop",
            # macOS wants digits only here (0.2.0rc1 -> 0.2.0); the app shows the full version itself
            "CFBundleShortVersionString": Version(__version__).base_version,
            "CFBundleVersion": Version(__version__).base_version,
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            # the window shows our own web UI on http://127.0.0.1:<port>
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
            "LSApplicationCategoryType": "public.app-category.video",
        },
    )
