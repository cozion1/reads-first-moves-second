"""Quick check: talk to the hosted Cyberwave MCP server with the key from .env.
Usage: python mcp_check.py [tool_name] [json_args]
With no arguments: initialize, list tool names, call cw_list_workspaces."""
import json, sys, pathlib, urllib.request

ROOT = pathlib.Path(__file__).parent
KEY = next(l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text().splitlines()
           if l.startswith("CYBERWAVE_API_KEY="))
URL = "https://mcp.cyberwave.com/mcp"
session = None
_id = 0


def rpc(method, params=None, notify=False):
    global session, _id
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if not notify:
        _id += 1
        body["id"] = _id
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {KEY}")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json, text/event-stream")
    if session:
        req.add_header("Mcp-Session-Id", session)
    with urllib.request.urlopen(req, timeout=60) as r:
        session = r.headers.get("Mcp-Session-Id") or session
        raw = r.read().decode()
    if notify or not raw.strip():
        return None
    if raw.lstrip().startswith("{"):
        return json.loads(raw)
    data = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
    return json.loads(data[-1]) if data else raw


def call(name, args=None):
    res = rpc("tools/call", {"name": name, "arguments": args or {}})
    out = res.get("result", res) if isinstance(res, dict) else res
    if isinstance(out, dict) and "content" in out:
        import base64, time
        parts = []
        for i, c in enumerate(out["content"]):
            if c.get("type") == "image" and c.get("data"):
                p = ROOT / "state" / f"img_{name}_{int(time.time())}_{i}.png"
                p.parent.mkdir(exist_ok=True)
                p.write_bytes(base64.b64decode(c["data"]))
                parts.append(f"<image saved {p}>")
            else:
                parts.append(c.get("text", f"<{c.get('type')}>"))
        return "\n".join(parts)
    return json.dumps(out, indent=1)


if __name__ == "__main__":
    init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "bezen-check", "version": "0.1"}})
    print("server:", init.get("result", {}).get("serverInfo"))
    rpc("notifications/initialized", notify=True)
    if len(sys.argv) > 1 and sys.argv[1] == "schema":
        tools = {t["name"]: t for t in rpc("tools/list")["result"]["tools"]}
        for n in sys.argv[2:]:
            t = tools[n]
            print("==", n, "\n", t.get("description", "")[:1500], "\n", json.dumps(t["inputSchema"])[:3000])
    elif len(sys.argv) > 1:
        a = sys.argv[2] if len(sys.argv) > 2 else "{}"
        if a.startswith("@"):
            a = (ROOT / a[1:]).read_text(encoding="utf-8")
        print(call(sys.argv[1], json.loads(a)))
    else:
        tools = rpc("tools/list")["result"]["tools"]
        print(len(tools), "tools:", ", ".join(t["name"] for t in tools))
        print(call("cw_list_workspaces"))
