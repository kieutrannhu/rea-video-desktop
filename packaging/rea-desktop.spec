# PyInstaller spec for the macOS app (onedir inside a .app). Build with scripts/build_mac.sh.
# -*- mode: python -*-
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is set by PyInstaller
sys.path.insert(0, str(ROOT / "backend"))
from rea_desktop import __version__  # noqa: E402

FFMPEG_BIN = ROOT / "packaging" / "build" / "ffmpeg" / "bin"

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

hiddenimports += collect_submodules("uvicorn") + ["keyring.backends.macOS"]
# the MCP SDK minus its own command-line tool (needs typer, not used by us)
hiddenimports += collect_submodules("mcp", filter=lambda name: not name.startswith("mcp.cli"))
# packages found through entry points / importlib.metadata at run time
for dist in ("keyring", "mcp", "fastapi", "pydantic", "rea-video", "rea-desktop", "videomd"):
    datas += copy_metadata(dist)

# ffmpeg / ffprobe built by packaging/build_ffmpeg_mac.sh, found at run time in <_MEIPASS>/ffmpeg
binaries += [(str(FFMPEG_BIN / "ffmpeg"), "ffmpeg"), (str(FFMPEG_BIN / "ffprobe"), "ffmpeg")]
datas += [(str(ROOT / "packaging" / "FFMPEG.md"), "ffmpeg")]
# the core's own license files travel with the app (Apache-2.0 requires it)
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
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="rea-desktop",
    console=False,  # a windowed app; `rea-desktop mcp` / `analyze` still work from a terminal
    target_arch="arm64",
    codesign_identity=None,  # ad-hoc signing (no Developer ID yet)
)
coll = COLLECT(exe, a.binaries, a.datas, name="rea-desktop")  # noqa: F821
app = BUNDLE(  # noqa: F821
    coll,
    name="rea-desktop.app",
    icon=str(ROOT / "packaging" / "rea-desktop.icns"),
    bundle_identifier="local.readesktop.app",
    version=__version__,
    info_plist={
        "CFBundleName": "rea-desktop",
        "CFBundleDisplayName": "rea-desktop",
        "CFBundleShortVersionString": __version__,
        "CFBundleVersion": __version__,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        # the window shows our own web UI on http://127.0.0.1:<port>
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "LSApplicationCategoryType": "public.app-category.video",
    },
)
