"""Ayoub Service & Diagnostic Tool — PyWebView desktop entry point."""

from __future__ import annotations

import sys
from pathlib import Path
import webview

from backend.bridge import BridgeAPI


def _frontend_index() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent
    return str((base / "frontend" / "index.html").resolve())


def main() -> None:
    api = BridgeAPI()
    window = webview.create_window(
        title="Ayoub Flash Tool — Android Service & Diagnostic Utility (AK Digital)",
        url=_frontend_index(),
        js_api=api,
        width=1360,
        height=840,
        min_size=(1060, 700),
        background_color="#060911",
    )
    api.attach_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()
