"""真實 MCP 協定煙霧測試（本機 HTTP transport，無上游、無憑證）。

用暫時性的 127.0.0.1 埠啟動真正的 handcraft HTTP server，再以 JSON-RPC
走完 initialize -> notifications/initialized -> tools/list -> tools/call，
並驗證正常的錯誤處理（未知工具、壞 JSON、未授權）。所有工具呼叫都是
本地合成資料（echo、wrap_catalog），不會連線任何上游服務。
"""

import json
import threading
import unittest
import urllib.error
import urllib.request

import server_http

TEST_TOKEN = "r3-protocol-smoke-token"


class McpProtocolHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = server_http.HandcraftServerConfig(
            mcp_api_token=TEST_TOKEN,
            base_url="http://127.0.0.1",
        )
        cls.server = server_http.ThreadingHTTPServer(
            ("127.0.0.1", 0), server_http.MCPHTTPHandler, config=config
        )
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _post(self, payload, *, token=TEST_TOKEN, raw=None, headers=None):
        body = raw if raw is not None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/mcp", data=body, method="POST"
        )
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json, text/event-stream")
        if token is not None:
            request.add_header("Authorization", f"Bearer {token}")
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read(), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)

    def _rpc(self, method, params=None, req_id=1):
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        status, body, _ = self._post(payload)
        self.assertEqual(200, status, body.decode("utf-8", "replace"))
        return json.loads(body)

    def test_initialize_negotiates_requested_protocol_version(self):
        response = self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "r3-smoke", "version": "1.0"},
            },
        )
        result = response["result"]
        self.assertEqual("2025-11-25", result["protocolVersion"])
        self.assertIn("tools", result["capabilities"])
        self.assertTrue(result["serverInfo"]["name"])

    def test_initialized_notification_is_accepted_without_body(self):
        status, body, _ = self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(202, status)
        self.assertEqual(b"", body)

    def test_tools_list_returns_protocol_shaped_catalog(self):
        result = self._rpc("tools/list", {})["result"]
        tools = result["tools"]
        self.assertGreater(len(tools), 0)
        names = {tool["name"] for tool in tools}
        self.assertIn("echo", names)
        self.assertIn("wrap_catalog", names)
        for tool in tools:
            self.assertIsInstance(tool.get("name"), str)
            self.assertIsInstance(tool.get("description"), str)
            self.assertIsInstance(tool.get("inputSchema"), dict)

    def test_tools_call_echo_round_trip(self):
        result = self._rpc(
            "tools/call",
            {"name": "echo", "arguments": {"message": "protocol-smoke"}},
        )["result"]
        self.assertFalse(result.get("isError", False))
        self.assertEqual("text", result["content"][0]["type"])
        self.assertEqual("echo: protocol-smoke", result["content"][0]["text"])

    def test_tools_call_unknown_tool_returns_tool_level_error(self):
        result = self._rpc(
            "tools/call",
            {"name": "r3_no_such_tool", "arguments": {}},
        )["result"]
        self.assertTrue(result.get("isError"))
        self.assertIn("Unknown tool", result["content"][0]["text"])

    def test_invalid_json_is_rejected_with_parse_error(self):
        status, body, _ = self._post(None, raw=b"{not json")
        self.assertEqual(400, status)
        error = json.loads(body)["error"]
        self.assertEqual(-32700, error["code"])

    def test_missing_bearer_token_is_rejected(self):
        status, body, headers = self._post(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, token=None
        )
        self.assertEqual(401, status)
        self.assertEqual(b"Unauthorized", body)
        self.assertIn("WWW-Authenticate", headers)


if __name__ == "__main__":
    unittest.main()
