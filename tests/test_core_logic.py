"""Core-logic unit tests. Run: python -m unittest discover -s tests -v

Uses only synthetic data (example.com nodes, fake tokens).
"""
import base64
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clash_clone import system_proxy  # noqa: E402
from clash_clone.builtin_subscription import (  # noqa: E402
    builtin_subscription_path, describe_builtin_subscription,
    has_existing_subscription, pending_builtin_subscription,
    read_builtin_subscription_url,
)
from clash_clone.config_builder import build_runtime_config, dump_config  # noqa: E402
from clash_clone.controller import MihomoClient  # noqa: E402
from clash_clone.core_manager import (CoreManager, diagnose_core_exit,
                                     find_core, port_in_use)  # noqa: E402
from clash_clone.storage import Settings, Storage  # noqa: E402
from clash_clone import theme  # noqa: E402
from clash_clone.subscription import (  # noqa: E402
    SubscriptionError, detect_format, extract_rules, fetch_subscription,
    human_bytes, mask_url, parse_subscription, parse_userinfo_header,
    split_rule,
)

SAMPLE_YAML = """
mixed-port: 7890
mode: rule
proxies:
  - name: HK-01
    type: ss
    server: hk.example.com
    port: 8388
    cipher: aes-128-gcm
    password: fake-password
  - name: JP-01
    type: vmess
    server: jp.example.com
    port: 443
    uuid: 00000000-0000-0000-0000-000000000000
    alterId: 0
    cipher: auto
  - name: INFO-ROW
    type: ss
    server: 0.0.0.0
    port: 1
    cipher: aes-128-gcm
    password: x
proxy-groups:
  - name: 节点选择
    type: select
    proxies: [HK-01, JP-01]
rules:
  - GEOIP,CN,DIRECT
  - MATCH,节点选择
"""


class TestSubscription(unittest.TestCase):
    def test_parse_yaml(self):
        info = parse_subscription(
            SAMPLE_YAML,
            "upload=1024; download=2048; total=107374182400; expire=1893456000",
            source_url="https://sub.example.com/link/abcdef1234567890?token=secrettoken123")
        self.assertEqual([p["name"] for p in info.proxies], ["HK-01", "JP-01"])  # placeholder dropped
        self.assertEqual(len(info.groups), 1)
        self.assertEqual(info.used, 3072)
        self.assertEqual(info.total, 107374182400)
        self.assertNotIn("secrettoken123", info.source_url_masked)
        self.assertNotIn("abcdef1234567890", info.source_url_masked)

    def test_detect_base64_nodes(self):
        links = "vmess://eyJ2IjoiMiJ9\nss://YWVzLTEyOC1nY206cHc@hk.example.com:8388#HK\n"
        encoded = base64.b64encode(links.encode()).decode()
        self.assertEqual(detect_format(encoded), "base64-nodes")
        with self.assertRaises(SubscriptionError) as ctx:
            parse_subscription(encoded)
        self.assertIn("Clash YAML", str(ctx.exception))

    def test_detect_yaml_and_unknown(self):
        self.assertEqual(detect_format(SAMPLE_YAML), "yaml")
        self.assertEqual(detect_format("hello world"), "unknown")
        with self.assertRaises(SubscriptionError):
            parse_subscription("hello world")

    def test_userinfo_and_mask_and_bytes(self):
        parsed = parse_userinfo_header("upload=1; download=2; total=3; expire=4; junk")
        self.assertEqual(parsed, {"upload": 1, "download": 2, "total": 3, "expire": 4})
        self.assertEqual(parse_userinfo_header(None)["total"], 0)
        self.assertEqual(mask_url("not a url"), "***")
        self.assertEqual(human_bytes(1536), "1.5 KB")


class _SubHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = SAMPLE_YAML.encode()
        self.send_response(200)
        self.send_header("subscription-userinfo",
                         "upload=100; download=200; total=1000; expire=1893456000")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestFetchSubscription(unittest.TestCase):
    def test_fetch_and_parse(self):
        server = HTTPServer(("127.0.0.1", 0), _SubHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            body, userinfo = fetch_subscription(
                f"http://127.0.0.1:{server.server_address[1]}/sub?token=fake")
            info = parse_subscription(body, userinfo)
            self.assertEqual(len(info.proxies), 2)
            self.assertEqual(info.used, 300)
        finally:
            server.shutdown(); server.server_close()

    def test_rejects_non_http(self):
        with self.assertRaises(SubscriptionError):
            fetch_subscription("ftp://example.com/sub")


class TestConfigBuilder(unittest.TestCase):
    def test_merge_settings_win(self):
        info = parse_subscription(SAMPLE_YAML)
        settings = Settings(mixed_port=17890, controller_port=19090,
                            controller_secret="s3cret", mode="global")
        config = build_runtime_config(info.config, settings)
        self.assertEqual(config["mixed-port"], 17890)
        self.assertEqual(config["external-controller"], "127.0.0.1:19090")
        self.assertEqual(config["secret"], "s3cret")
        self.assertEqual(config["mode"], "global")
        self.assertEqual(len(config["proxies"]), 2)  # placeholder filtered
        self.assertIn("MATCH,节点选择", config["rules"])
        self.assertIn("HK-01", dump_config(config))

    def test_defaults_without_groups_or_rules(self):
        config = build_runtime_config(
            {"proxies": [{"name": "A", "type": "ss", "server": "a.example.com", "port": 1}]},
            Settings(mode="bogus"))
        self.assertEqual(config["mode"], "rule")
        self.assertEqual(config["proxy-groups"][0]["name"], "节点选择")
        self.assertEqual(config["rules"], ["MATCH,节点选择"])
        empty = build_runtime_config(None, Settings())
        self.assertEqual(empty["rules"], ["MATCH,DIRECT"])


class _MockCoreHandler(BaseHTTPRequestHandler):
    seen = []

    def _reply(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        type(self).seen.append(("GET", self.path, self.headers.get("Authorization")))
        if self.path == "/version":
            self._reply({"version": "v1.0.0-mock", "meta": True})
        elif "/delay" in self.path:
            self._reply({"delay": 123})
        elif self.path == "/connections":
            self._reply({"uploadTotal": 10, "downloadTotal": 20, "connections": []})
        elif self.path == "/proxies":
            self._reply({"proxies": {"节点选择": {"type": "Selector", "now": "HK-01"}}})
        else:
            self._reply({})

    def do_PATCH(self):
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length) or b"{}")
        type(self).seen.append(("PATCH", self.path, payload))
        self._reply({})

    def do_PUT(self):
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length) or b"{}")
        type(self).seen.append(("PUT", self.path, payload))
        self._reply({})

    def log_message(self, *args):
        pass


class TestController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _MockCoreHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close()

    def test_api_calls(self):
        _MockCoreHandler.seen.clear()
        client = MihomoClient(port=self.port, secret="tok")
        self.assertEqual(client.version()["version"], "v1.0.0-mock")
        self.assertTrue(client.is_alive())
        client.set_mode("global")
        client.select_proxy("节点选择", "HK-01")
        self.assertEqual(client.proxy_delay("HK-01"), 123)
        self.assertEqual(client.get_connections()["downloadTotal"], 20)
        seen = _MockCoreHandler.seen
        self.assertIn(("PATCH", "/configs", {"mode": "global"}), seen)
        put_paths = [path for method, path, _ in seen if method == "PUT"]
        self.assertTrue(any(path.startswith("/proxies/%") for path in put_paths),
                        f"group name must be URL-quoted: {put_paths}")
        auth = [a for method, path, a in seen if path == "/version"]
        self.assertTrue(auth and all(a == "Bearer tok" for a in auth))


class TestSystemProxyPlan(unittest.TestCase):
    def test_enable_plan(self):
        plan = system_proxy.plan_enable(7890)
        self.assertEqual(plan["ProxyEnable"], 1)
        self.assertEqual(plan["ProxyServer"], "127.0.0.1:7890")
        self.assertIn("<local>", plan["ProxyOverride"])
        self.assertIsNone(plan["AutoConfigURL"])

    def test_restore_plan(self):
        previous = {"ProxyEnable": 1, "ProxyServer": "10.0.0.1:8080",
                    "ProxyOverride": "<local>", "AutoConfigURL": None}
        self.assertEqual(system_proxy.plan_restore(previous)["ProxyServer"], "10.0.0.1:8080")
        empty = system_proxy.plan_restore(None)
        self.assertEqual(empty["ProxyEnable"], 0)
        self.assertIsNone(empty["ProxyServer"])

    def test_non_windows_degrades(self):
        if system_proxy.is_windows():
            self.skipTest("running on Windows")
        ok, message, _ = system_proxy.enable(7890)
        self.assertFalse(ok)
        self.assertIn("Windows", message)
        ok, _ = system_proxy.disable()
        self.assertFalse(ok)


class TestStorageAndCoreFind(unittest.TestCase):
    def test_roundtrip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp))
            settings = Settings(mixed_port=12345, subscription_url="https://x.example.com/?t=1")
            storage.save_settings(settings)
            loaded = storage.load_settings()
            self.assertEqual(loaded.mixed_port, 12345)
            storage.save_profile(SAMPLE_YAML, {"node_count": 2})
            self.assertIn("HK-01", storage.load_profile_text())
            self.assertEqual(storage.load_profile_meta()["node_count"], 2)

    def test_find_core(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            core_dir = Path(tmp) / "core"
            core_dir.mkdir()
            fake = core_dir / "mihomo.exe"
            fake.write_bytes(b"MZ")
            self.assertEqual(find_core("", extra_dirs=[core_dir]), fake)
            self.assertEqual(find_core(str(fake)), fake)
            self.assertIsNone(find_core(str(Path(tmp) / "missing.exe"),
                                        extra_dirs=[Path(tmp) / "nope"]))


class TestCoreManagerLifecycle(unittest.TestCase):
    # The fake core is a POSIX shell script; Windows cannot exec it
    # (WinError 193). Real mihomo.exe lifecycle uses the same code path.
    @unittest.skipUnless(sys.platform != "win32",
                         "fake core is a POSIX shell script")
    def test_start_stop_fake_core(self):
        import os
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "mihomo"
            fake.write_text("#!/bin/sh\necho fake-core-started\nsleep 30\n")
            os.chmod(fake, 0o755)
            manager = CoreManager()
            process = manager.start(fake, Path(tmp), Path(tmp) / "config.yaml")
            self.assertTrue(manager.running)
            line = process.stdout.readline()
            self.assertIn("fake-core-started", line)
            started = time.time()
            manager.stop(timeout=3)
            self.assertFalse(manager.running)
            self.assertLess(time.time() - started, 10)


class TestRulesAndTunAndTheme(unittest.TestCase):
    def test_rules_parsed_and_split(self):
        info = parse_subscription(SAMPLE_YAML)
        self.assertEqual(info.rules, ["GEOIP,CN,DIRECT", "MATCH,节点选择"])
        self.assertEqual(split_rule("DOMAIN-SUFFIX,example.com,DIRECT"),
                         ("DOMAIN-SUFFIX", "example.com", "DIRECT"))
        self.assertEqual(split_rule("MATCH,节点选择"), ("MATCH", "", "节点选择"))
        self.assertEqual(split_rule("IP-CIDR,10.0.0.0/8,DIRECT,no-resolve"),
                         ("IP-CIDR", "10.0.0.0/8", "DIRECT"))
        self.assertEqual(extract_rules(None), [])
        self.assertEqual(extract_rules({"rules": [" A,B,C ", "", 3]}),
                         ["A,B,C", "3"])

    def test_tun_and_ipv6_and_log_level_in_config(self):
        off = build_runtime_config(None, Settings())
        self.assertFalse(off["tun"]["enable"])
        self.assertTrue(off["ipv6"])
        on = build_runtime_config(
            None, Settings(tun_enabled=True, ipv6=False,
                           log_level="warning", unified_delay=False))
        self.assertTrue(on["tun"]["enable"])
        self.assertEqual(on["tun"]["stack"], "mixed")
        self.assertTrue(on["tun"]["auto-route"])
        self.assertFalse(on["ipv6"])
        self.assertEqual(on["log-level"], "warning")
        self.assertFalse(on["unified-delay"])
        bogus = build_runtime_config(None, Settings(log_level="bogus"))
        self.assertEqual(bogus["log-level"], "info")

    def test_default_theme_is_skillmanager_and_palettes(self):
        self.assertEqual(Settings().theme_mode, "skillmanager")
        self.assertEqual(Settings().mixed_port, 7897)
        self.assertEqual(theme.palette("light")["primary"], "#007AFF")
        self.assertEqual(theme.palette("dark")["bg"], "#2E303D")
        skill = theme.palette("skillmanager")
        self.assertEqual(skill["primary"], "#5B5BF5")
        self.assertTrue(skill["wallpaper"])
        self.assertIn("#007AFF", theme.build_qss(theme.LIGHT))


class TestBuiltinSubscription(unittest.TestCase):
    FAKE_URL = "https://example.com/sub?token=fake"

    def _seed(self, tmp, text):
        path = Path(tmp) / "data" / "default-subscription.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_first_start_imports_seed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "appdata")
            path = self._seed(tmp, f"# 个人包内置订阅\n\n{self.FAKE_URL}\n")
            self.assertEqual(read_builtin_subscription_url(path), self.FAKE_URL)
            self.assertFalse(has_existing_subscription(storage, Settings()))
            self.assertEqual(
                pending_builtin_subscription(storage, Settings(), path),
                self.FAKE_URL)

    def test_existing_subscription_not_overwritten(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "appdata")
            path = self._seed(tmp, self.FAKE_URL)
            manual = Settings(
                subscription_url="https://manual.example.com/sub?token=mine")
            self.assertTrue(has_existing_subscription(storage, manual))
            self.assertIsNone(
                pending_builtin_subscription(storage, manual, path))
            # A saved profile alone (local-file import) also counts.
            storage.save_profile(SAMPLE_YAML, {"node_count": 2})
            self.assertTrue(has_existing_subscription(storage, Settings()))
            self.assertIsNone(
                pending_builtin_subscription(storage, Settings(), path))

    def test_missing_or_empty_file_is_noop(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "appdata")
            missing = Path(tmp) / "data" / "default-subscription.txt"
            self.assertIsNone(read_builtin_subscription_url(missing))
            self.assertIsNone(
                pending_builtin_subscription(storage, Settings(), missing))
            for text in ("", "\n\n", "# only a comment\n", "not-a-url\n",
                         "ftp://example.com/sub\n"):
                path = self._seed(tmp, text)
                self.assertIsNone(read_builtin_subscription_url(path), text)
                self.assertIsNone(
                    pending_builtin_subscription(storage, Settings(), path))

    def test_already_imported_once_never_reimports(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "appdata")
            path = self._seed(tmp, self.FAKE_URL)
            done = Settings(builtin_subscription_imported=True)
            self.assertIsNone(
                pending_builtin_subscription(storage, done, path))
            # The flag survives a settings round-trip (delete stays deleted).
            storage.save_settings(done)
            self.assertTrue(
                storage.load_settings().builtin_subscription_imported)

    def test_masked_description_and_default_path(self):
        described = describe_builtin_subscription(self.FAKE_URL)
        self.assertNotIn("fake", described)
        self.assertIn("token=***", described)
        self.assertEqual(
            builtin_subscription_path(Path("/opt/SnowMiu")),
            Path("/opt/SnowMiu/data/default-subscription.txt"))


if __name__ == "__main__":
    unittest.main()


class TestCoreFailureDiagnosis(unittest.TestCase):
    def test_port_in_use_detects_listener(self):
        import socket
        with socket.socket() as srv:
            srv.bind(("127.0.0.1", 0)); srv.listen(1)
            port = srv.getsockname()[1]
            self.assertTrue(port_in_use(port))
        self.assertFalse(port_in_use(port))

    def test_diagnose_port_occupied(self):
        msg = diagnose_core_exit(
            ["level=fatal msg=Start mixed(http+socks) server error: "
             "listen tcp 127.0.0.1:7897: bind: address already in use"], 1)
        self.assertIn("端口被占用", msg)
        self.assertIn("Clash Verge", msg)

    def test_diagnose_config_and_fallback(self):
        self.assertIn("配置解析失败",
                      diagnose_core_exit(["yaml: unmarshal errors"], 1))
        self.assertIn("退出码 2", diagnose_core_exit(["boom"], 2))
