"""Start the Streamlit server on guest loopback, and stop if the SSH pipe closes."""
from pathlib import Path
import os
import signal
import sys
import threading

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), str(BASE / "vendor")]

from streamlit.web import cli


def stop_on_eof():
    while os.read(0, 256):
        pass
    os.kill(os.getpid(), signal.SIGTERM)


if __name__ == "__main__":
    threading.Thread(target=stop_on_eof, daemon=True).start()
    sys.argv = [
        "streamlit", "run", str(BASE / "app.py"), "--global.developmentMode=false",
        "--server.address=127.0.0.1", "--server.port=" + os.environ["ORDER_WEB_PORT"], "--server.headless=true",
        "--server.fileWatcherType=none", "--server.maxUploadSize=5",
        "--browser.gatherUsageStats=false", "--client.toolbarMode=minimal",
        "--theme.base=light", "--theme.primaryColor=#23674E",
        "--theme.textColor=#192F29", "--theme.backgroundColor=#FCFBF8",
        "--theme.secondaryBackgroundColor=#F1F3EE",
    ]
    cli.main()
