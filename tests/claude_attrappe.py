"""Spielt für test_server.py das Claude-Programm: gleiche Aufrufe und Ausgaben, ohne Konto und ohne Internet."""
import json, subprocess, sys, time
sys.stdin.reconfigure(encoding="utf-8"); a = sys.argv; aus = lambda **e: (sys.stdout.buffer.write(json.dumps(e, ensure_ascii=False).encode() + b"\n"), sys.stdout.flush())
z = json.loads(sys.stdin.readline())
if z["type"] == "control_request":                                        # Modelle und Limits
    M = [{"value": "default", "resolvedModel": "claude-opus-5-6", "displayName": "Default (recommended)", "supportedEffortLevels": ["low", "high"]}, {"value": "opus", "resolvedModel": "claude-opus-5-6", "displayName": "Opus 5.6", "supportedEffortLevels": ["low", "high"]}, {"value": "claude-opus-5-5", "displayName": "Opus 5.5", "overflow": True}]
    U = {"rate_limits": {"limits": [{"kind": "session", "percent": 82, "resets_at": "2099-01-01T00:00:00+00:00"}, {"kind": "weekly_scoped", "percent": 16.4, "resets_at": None, "scope": {"model": {"display_name": "Fable"}}}]}}
    while z: aus(type="control_response", response={"subtype": "success", "request_id": z["request_id"], "response": {"models": M} if z["request"]["subtype"] == "initialize" else U}); z = json.loads(sys.stdin.readline() or "null")
    sys.exit()
t = z["message"]["content"][-1]["text"]; r = a[a.index("--resume") + 1] if "--resume" in a else "-"
aus(type="system", subtype="init", session_id="S1", mcp_servers=[{"name": "studio", "status": "connected"}])
if t.endswith("warte"): time.sleep(60)
def ruf(n, e):
    aus(type="assistant", message={"content": [{"type": "tool_use", "id": n, "name": "mcp__studio__" + n, "input": e}]})
    m = json.loads(a[a.index("--mcp-config") + 1])["mcpServers"]["studio"]; x = subprocess.run([m["command"], *m["args"]], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": n, "arguments": e}}), capture_output=True, text=True, encoding="utf-8")
    aus(type="user", message={"content": [{"type": "tool_result", "tool_use_id": n, "is_error": "isError" in x.stdout}]})
if "frag mich" in t: ruf("bild_schicken", {"titel": "So sieht es aus"}); ruf("frage_stellen", {"fragen": [{"frage": "Welche Wand?", "optionen": [{"titel": "2 mm"}, {"titel": "3 mm", "text": "stabiler"}]}]})
if "mach B 60" in t:
    e = {"notiz": "B auf 60", "params": [{"name": "B", "wert": "60"}]}; aus(type="assistant", message={"content": [{"type": "tool_use", "id": "t1", "name": "mcp__studio__projekt_aendern", "input": e}]})
    m = json.loads(a[a.index("--mcp-config") + 1])["mcpServers"]["studio"]; x = subprocess.run([m["command"], *m["args"]], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "projekt_aendern", "arguments": e}}), capture_output=True, text=True, encoding="utf-8")
    aus(type="user", message={"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": "isError" in x.stdout}]})
if "zeig anhang" in t: print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": json.dumps([{**b, "source": {**b["source"], "data": b["source"]["data"][:60]}} if "source" in b else b for b in z["message"]["content"]])}]}}), flush=True)
w = lambda n: a[a.index(n) + 1] if n in a else "-"; s = f"Fertig äöü resume={r} m={w('--model')} e={w('--effort')}"; aus(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": s[:5]}}); aus(type="assistant", message={"model": "claude-opus-5-6", "content": [{"type": "text", "text": s}]}); aus(type="result", is_error=False, session_id="S1", result=s)
