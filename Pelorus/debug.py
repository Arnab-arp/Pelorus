import os, subprocess, sys, json
from pathlib import Path
from dotenv import load_dotenv

root = Path(__file__).resolve().parent
load_dotenv(root / ".env", override=True)

# Use the SAME launch command your MCPBridge uses:
# ARGS = [str(root / "src" / "mcp_server" / "server.py")]   # script mode
ARGS = ["-m", "src.mcp_server.server"]                  # module mode (if you applied that fix)

env = {**os.environ, "REPO_PATH": os.getenv("REPO_PATH", "")}
init = json.dumps({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {},
               "clientInfo": {"name": "dbg", "version": "0"}},
}) + "\n"

print("python:", sys.executable)
print("REPO_PATH:", env["REPO_PATH"])
p = subprocess.run([sys.executable, *ARGS], input=init, capture_output=True,
                   text=True, encoding="utf-8", errors="replace",
                   env=env, cwd=root, timeout=60)
print("exit code:", p.returncode)
print("--- STDOUT ---\n", p.stdout[:1500])
print("--- STDERR ---\n", p.stderr[:3000])