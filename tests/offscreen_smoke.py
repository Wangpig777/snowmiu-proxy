"""Headless GUI smoke test: build the real main window offscreen, seed a
synthetic subscription, switch all eight pages, grab screenshots.

Run: QT_QPA_PLATFORM=offscreen python tests/offscreen_smoke.py [out_dir] [theme] [prefix]
theme: light | dark | skillmanager   prefix: screenshot file prefix
"""
import math
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SAMPLE = """
proxies:
  - {name: HK-01 香港, type: ss, server: hk.example.com, port: 8388, cipher: aes-128-gcm, password: fake}
  - {name: HK-02 香港, type: trojan, server: hk2.example.com, port: 443, password: fake}
  - {name: JP-01 日本, type: vmess, server: jp.example.com, port: 443, uuid: 00000000-0000-0000-0000-000000000000, alterId: 0, cipher: auto}
  - {name: JP-02 日本, type: hysteria2, server: jp2.example.com, port: 443, password: fake}
  - {name: US-01 美国, type: vless, server: us.example.com, port: 443, uuid: 00000000-0000-0000-0000-000000000000}
  - {name: SG-01 新加坡, type: trojan, server: sg.example.com, port: 443, password: fake}
  - {name: TW-01 台湾, type: ss, server: tw.example.com, port: 8388, cipher: aes-128-gcm, password: fake}
  - {name: KR-01 韩国, type: vmess, server: kr.example.com, port: 443, uuid: 00000000-0000-0000-0000-000000000000, alterId: 0, cipher: auto}
proxy-groups:
  - {name: 节点选择, type: select, proxies: [自动选择, HK-01 香港, HK-02 香港, JP-01 日本, JP-02 日本, US-01 美国, SG-01 新加坡, TW-01 台湾, KR-01 韩国]}
  - {name: 自动选择, type: url-test, proxies: [HK-01 香港, JP-01 日本, SG-01 新加坡], url: 'https://www.gstatic.com/generate_204', interval: 300}
  - {name: ChatGPT, type: select, proxies: [节点选择, US-01 美国, JP-01 日本, SG-01 新加坡]}
  - {name: 漏网之鱼, type: select, proxies: [节点选择, DIRECT]}
rules:
  - DOMAIN-SUFFIX,google.com,节点选择
  - DOMAIN-SUFFIX,youtube.com,节点选择
  - DOMAIN-SUFFIX,openai.com,ChatGPT
  - DOMAIN-SUFFIX,baidu.com,DIRECT
  - GEOIP,CN,DIRECT
  - MATCH,漏网之鱼
"""


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
    theme_mode = sys.argv[2] if len(sys.argv) > 2 else "light"
    prefix = sys.argv[3] if len(sys.argv) > 3 else "v2"
    out_dir.mkdir(parents=True, exist_ok=True)
    data_dir = Path(tempfile.mkdtemp())
    os.environ["CLASH_CLONE_DATA_DIR"] = str(data_dir)

    from PySide6.QtWidgets import QApplication

    from clash_clone.main_window import MainWindow
    from clash_clone.storage import Storage

    storage = Storage(data_dir)
    storage.save_profile(SAMPLE, {
        "upload": 5_000_000_000, "download": 25_000_000_000,
        "total": 100_000_000_000, "expire": 1893456000,
        "source_url_masked": "https://sub.example.com/***?token=***",
        "node_count": 8,
    })
    settings = storage.load_settings()
    settings.theme_mode = theme_mode
    settings.mode = "rule"
    settings.selected_group = "节点选择"
    settings.selected_node = "HK-01 香港"
    settings.subscription_name = "演示订阅"
    settings.subscription_updated_at = int(time.time()) - 180
    storage.save_settings(settings)

    app = QApplication([])
    window = MainWindow(storage=storage)
    window.delays = {"HK-01 香港": 58, "HK-02 香港": 63, "JP-01 日本": 86,
                     "JP-02 日本": 112, "US-01 美国": 168, "SG-01 新加坡": 74,
                     "TW-01 台湾": 66, "KR-01 韩国": 240}
    window.test_results = {"Google": 82, "YouTube": 96, "GitHub": 121,
                           "ChatGPT": 143}
    window._up_history = [abs(math.sin(i / 4)) * 2_000_000 for i in range(40)]
    window._down_history = [abs(math.cos(i / 5)) * 8_000_000 for i in range(40)]
    window._refresh_all()
    window.show()
    app.processEvents()

    names = ["home", "proxy", "subscription", "connections", "rules",
             "logs", "test", "settings"]
    assert window.pages.count() == 8, window.pages.count()
    for index, name in enumerate(names):
        window.pages.setCurrentIndex(index)
        app.processEvents()
        pixmap = window.grab()
        path = out_dir / f"{prefix}-{name}.png"
        assert pixmap.save(str(path)), f"failed to save {path}"
        print(f"OK page={name} screenshot={path} "
              f"size={pixmap.width()}x{pixmap.height()}")

    window.pages.setCurrentIndex(1)
    app.processEvents()
    assert window.node_card_count >= 4, window.node_card_count
    window.pages.setCurrentIndex(4)
    app.processEvents()
    assert window.rules_table.rowCount() == 6, window.rules_table.rowCount()
    window.pages.setCurrentIndex(0)
    app.processEvents()
    assert window.core_banner.isVisible(), "core-missing banner should show"
    print(f"OK assertions: 8 pages, {window.node_card_count} node cards, "
          "6 rules, core-missing banner visible")
    window.close()
    app.processEvents()
    print("OFFSCREEN_SMOKE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
