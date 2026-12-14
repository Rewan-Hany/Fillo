"""Run both local Fillo services from PyCharm. Stop with Ctrl+C."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

root = Path(__file__).resolve().parent
work = root.parent
venv = work / "venv/Scripts/python.exe"
api = "http://127.0.0.1:8017"
web = "http://127.0.0.1:3017"


def ready(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status == 200
    except OSError:
        return False


def main():
    if ready(web) and ready(api + "/api/config"):
        print("Fillo is already running at", web)
        webbrowser.open(web)
        return
    env = dict(os.environ, NEXT_PUBLIC_API=api, NEXT_TELEMETRY_DISABLED="1")
    if (work/"hf").is_dir():
        env["HF_HOME"] = str(work/"hf")
    if (work/"browsers").is_dir():
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(work/"browsers")
    children = []
    try:
        children.append(subprocess.Popen([str(venv) if venv.exists() else sys.executable,
            "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8017"],
            cwd=root/"backend",env=env))
        children.append(subprocess.Popen([shutil.which("node") or "node",
            "node_modules/next/dist/bin/next","dev","-H","127.0.0.1","-p","3017"],
            cwd=root/"frontend",env=env))
        opened = False
        while all(p.poll() is None for p in children):
            if not opened and ready(api+"/api/config") and ready(web):
                print("Fillo ready at",web,flush=True)
                if "--no-browser" not in sys.argv:
                    webbrowser.open(web)
                opened = True
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
