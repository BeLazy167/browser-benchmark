"""A minimal MCP client over stdio: start a server, do the handshake, call tools.

    python3 adapters/mcp_session.py npx @playwright/mcp --headless     # prints the server's tool names
"""
import json
import subprocess
import sys


class StdioClient:
    def __init__(self, command):
        self.server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.count = 0
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "browser-benchmark", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, message):
        self.server.stdin.write(json.dumps(message) + "\n")
        self.server.stdin.flush()

    def request(self, method, params=None):
        self.count += 1
        self.send({"jsonrpc": "2.0", "id": self.count, "method": method, **({"params": params} if params is not None else {})})
        while True:
            line = self.server.stdout.readline()
            if not line:
                raise RuntimeError("the MCP server closed its output")
            try:
                reply = json.loads(line)
            except ValueError:
                continue  # a server that prints a log line on stdout
            if reply.get("id") == self.count:
                return reply

    def call(self, name, arguments=None):
        """Returns (text, is_error): the text an agent would read from the tool result."""
        reply = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in reply:
            return json.dumps(reply["error"]), True
        result = reply["result"]
        text = "\n".join(part.get("text", "") for part in result.get("content", []) if part.get("type") == "text")
        return text, bool(result.get("isError"))

    def tools(self):
        return self.request("tools/list")["result"]["tools"]

    def stop(self):
        self.server.terminate()
        self.server.wait(timeout=20)


if __name__ == "__main__":
    client = StdioClient(sys.argv[1:])
    for tool in client.tools():
        print(tool["name"], json.dumps(list((tool.get("inputSchema") or {}).get("properties", {}))))
    client.stop()
