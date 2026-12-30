"""Windows-only GUI smoke test (pywinauto / UIA), per windows_desktop_e2e skill.

Usage on Windows after build.bat:
    pip install pywinauto
    set APP_PATH=dist\\SnowMiu\\SnowMiu.exe
    python tests\\windows_e2e_smoke.py

Checks the exe actually launches, the main window appears, sidebar
navigation switches pages, and key controls exist by accessible name.
Not run in CI here - this project is built/tested headless on Linux and
the Windows真机 run is the owner's final verification step.
"""
import os
import subprocess
import sys
import tempfile
import time


def main() -> int:
    if not sys.platform.startswith("win"):
        print("SKIP: Windows only")
        return 0
    app_path = os.environ.get("APP_PATH", r"dist\SnowMiu\SnowMiu.exe")
    if not os.path.exists(app_path):
        print(f"FAIL: APP_PATH not found: {app_path}")
        return 1
    from pywinauto import Application  # imported lazily, Windows only

    env = os.environ.copy()
    env["QT_ACCESSIBILITY"] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        env["CLASH_CLONE_DATA_DIR"] = tmp  # filesystem isolation (Tier 1)
        proc = subprocess.Popen([app_path], env=env)
        try:
            app = Application(backend="uia").connect(process=proc.pid, timeout=20)
            window = app.window(title_re="雪缪代理 SnowMiu")
            window.wait("visible", timeout=20)
            print("OK: main window visible:", window.window_text())
            for auto_id in ("nav_0_首页", "nav_1_代理", "nav_7_设置"):
                control = window.child_window(auto_id=auto_id)
                control.wait("visible", timeout=10)
                print(f"OK: control present: {auto_id}")
            window.child_window(auto_id="nav_1_代理").click_input()
            window.child_window(auto_id="proxy_search").wait("visible", timeout=10)
            print("OK: proxy page reachable")
            window.child_window(auto_id="nav_2_订阅").click_input()
            window.child_window(auto_id="subscription_input").wait("visible", timeout=10)
            print("OK: subscription page reachable")
            time.sleep(0.5)
            window.close()
            proc.wait(timeout=10)
            print("OK: clean exit")
            return 0
        finally:
            if proc.poll() is None:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
