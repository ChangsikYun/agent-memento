"""Tests for the MCP server (`memento serve`). Standard library only:

    python -m unittest discover -s tests -v

The server is driven end to end over in-memory streams — the same
newline-delimited JSON-RPC an MCP host sends on stdio — with no
network call.
"""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memento.mcp_server import TOOLS, handle_message, serve
from memento.store import MementoStore


def rpc(method, params=None, msg_id=1):
    msg = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def call(name, arguments=None, msg_id=1):
    return rpc("tools/call",
               {"name": name, "arguments": arguments or {}}, msg_id)


def result_text(response):
    return response["result"]["content"][0]["text"]


class TestMcpServer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = MementoStore(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_initialize_handshake(self):
        resp = handle_message(self.store, rpc("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "test-host", "version": "0"},
        }))
        self.assertEqual(resp["id"], 1)
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")
        self.assertIn("tools", resp["result"]["capabilities"])
        self.assertEqual(resp["result"]["serverInfo"]["name"],
                         "agent-memento")

    def test_initialized_notification_gets_no_reply(self):
        msg = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        self.assertIsNone(handle_message(self.store, msg))

    def test_ping(self):
        resp = handle_message(self.store, rpc("ping"))
        self.assertEqual(resp["result"], {})

    def test_tools_list(self):
        resp = handle_message(self.store, rpc("tools/list"))
        tools = resp["result"]["tools"]
        self.assertEqual(
            [t["name"] for t in tools],
            ["memento_remember", "memento_recall", "memento_log",
             "memento_checkpoint", "memento_context_pack"])
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])
        self.assertEqual(len(TOOLS), 5)

    def test_remember_recall_round_trip_shares_cli_files(self):
        resp = handle_message(self.store, call("memento_remember", {
            "text": "Deploy with npm run deploy, never npm publish",
            "kind": "gotcha", "tags": ["deploy"], "importance": 5}))
        self.assertFalse(resp["result"]["isError"])
        self.assertIn("Saved [gotcha]", result_text(resp))

        resp = handle_message(self.store, call(
            "memento_recall", {"query": "deploy"}))
        self.assertIn("npm run deploy", result_text(resp))

        # Same files as the CLI: a fresh store on the same folder —
        # what `memento recall` reads — sees the MCP-written memory.
        cli_side = MementoStore(Path(self._tmp.name))
        found = cli_side.recall("deploy")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].kind, "gotcha")
        self.assertTrue((Path(self._tmp.name) / ".memento"
                         / "memories.jsonl").exists())

    def test_recall_no_match_is_honest(self):
        resp = handle_message(self.store, call(
            "memento_recall", {"query": "nothing-saved-yet"}))
        self.assertFalse(resp["result"]["isError"])
        self.assertIn("No memories match", result_text(resp))

    def test_log_checkpoint_and_context_pack(self):
        handle_message(self.store, call("memento_remember", {
            "text": "Ship the marathon tracker", "kind": "goal"}))
        resp = handle_message(self.store, call("memento_log", {
            "text": "Chose local Markdown storage", "kind": "decision"}))
        self.assertIn("Logged [decision]", result_text(resp))

        resp = handle_message(self.store, call(
            "memento_checkpoint", {"title": "End of day"}))
        self.assertFalse(resp["result"]["isError"])
        checkpoint = (Path(self._tmp.name) / ".memento" / "checkpoint.md")
        self.assertIn("Ship the marathon tracker",
                      checkpoint.read_text(encoding="utf-8"))

        resp = handle_message(self.store, call("memento_context_pack", {}))
        pack = result_text(resp)
        self.assertIn("context pack", pack)
        self.assertIn("Ship the marathon tracker", pack)
        self.assertIn("Chose local Markdown storage", pack)

    def test_unknown_tool_is_a_jsonrpc_error(self):
        resp = handle_message(self.store, call("memento_explode", {}))
        self.assertEqual(resp["error"]["code"], -32602)
        self.assertIn("Unknown tool", resp["error"]["message"])

    def test_unknown_method_is_a_jsonrpc_error(self):
        resp = handle_message(self.store, rpc("resources/list"))
        self.assertEqual(resp["error"]["code"], -32601)

    def test_bad_arguments_are_tool_errors_not_crashes(self):
        for name, args in [
                ("memento_remember", {}),                       # missing text
                ("memento_remember", {"text": "x", "kind": "nope"}),
                ("memento_remember", {"text": "x", "tags": "deploy"}),
                ("memento_recall", {"query": "x", "limit": 0}),
                ("memento_log", {"text": "x", "kind": "nope"})]:
            resp = handle_message(self.store, call(name, args))
            self.assertTrue(resp["result"]["isError"], (name, args))

    def test_serve_over_stdio_streams_end_to_end(self):
        requests = [
            rpc("initialize", {"protocolVersion": "2024-11-05",
                               "capabilities": {},
                               "clientInfo": {"name": "t", "version": "0"}},
                msg_id=1),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            rpc("tools/list", msg_id=2),
            call("memento_remember",
                 {"text": "The user prefers short answers in Korean",
                  "kind": "preference"}, msg_id=3),
            call("memento_recall", {"query": "Korean"}, msg_id=4),
        ]
        infile = io.StringIO(
            "\n".join(json.dumps(r) for r in requests) + "\n")
        outfile = io.StringIO()
        self.assertEqual(serve(self.store, infile, outfile), 0)

        replies = [json.loads(line)
                   for line in outfile.getvalue().splitlines()]
        # The notification is not answered: 5 requests, 4 replies.
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        self.assertEqual(len(replies[1]["result"]["tools"]), 5)
        self.assertIn("short answers in Korean",
                      replies[3]["result"]["content"][0]["text"])

    def test_serve_survives_a_malformed_line(self):
        infile = io.StringIO("this is not json\n"
                             + json.dumps(rpc("ping", msg_id=7)) + "\n")
        outfile = io.StringIO()
        self.assertEqual(serve(self.store, infile, outfile), 0)
        replies = [json.loads(line)
                   for line in outfile.getvalue().splitlines()]
        self.assertEqual(replies[0]["error"]["code"], -32700)
        self.assertIsNone(replies[0]["id"])
        self.assertEqual(replies[1]["id"], 7)


if __name__ == "__main__":
    unittest.main()
