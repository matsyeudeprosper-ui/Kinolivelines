"""Static inventory only. Never imports or executes Kino application modules."""
import ast
import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
# Flag Windows absolute paths and UNC paths without emitting literal values.
ABS = re.compile(r"(?:[a-zA-Z]:[\\/]|\\\\[^\\])")
NETWORK = {"urlopen", "request", "connect", "create_connection", "post", "getaddrinfo", "sendmail", "send_message"}
PROCESS = {"Popen", "run", "startfile", "system", "CreateProcessWithLogonW", "order_send", "initialize"}
STARTUP = {"start", "serve_forever", "ThreadingHTTPServer", "HTTPServer", "listen", "bind"}


def name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return name(node.value) + "." + node.attr
    return ""


def inventory(path):
    tree = ast.parse(path.read_bytes(), filename=str(path))
    hits = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and ABS.search(node.value):
            hits.add((node.lineno, "absolute_path_literal"))
        if isinstance(node, ast.Call):
            tail = name(node.func).rsplit(".", 1)[-1]
            for group, values in (("possible_network_call", NETWORK), ("possible_process_or_trading_call", PROCESS),
                                  ("possible_service_start", STARTUP)):
                if tail in values:
                    hits.add((node.lineno, group))
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = ([x.name for x in node.names] if isinstance(node, ast.Import)
                       else [node.module or ""])
            if any(x.split(".")[0] in {"MetaTrader5", "winreg", "ctypes", "subprocess", "socket", "requests"} for x in modules):
                hits.add((node.lineno, "privileged_or_external_dependency"))
    return [{"line": n, "category": kind} for n, kind in sorted(hits)]


def main():
    files = [ROOT / "live" / "owl_app_server.py", *sorted((ROOT / "live" / "robots").glob("*.py"))]
    report, failures = {}, []
    for p in files:
        key = p.relative_to(ROOT).as_posix()
        try:
            hits = inventory(p)
        except (OSError, SyntaxError, UnicodeError) as e:
            failures.append({"file": key, "error_type": type(e).__name__})
            continue
        if hits:
            report[key] = hits
    totals = Counter(x["category"] for rows in report.values() for x in rows)
    result = {"scope": "static source inventory; no runtime safety certification",
              "files_examined": len(files), "files_flagged": len(report),
              "totals": dict(totals), "parse_failures": failures, "locations": report}
    target = ROOT / "kino_lab_runtime_audit.json"
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "locations"}, indent=2))
    print("Application server flags:", len(report.get("live/owl_app_server.py", [])))
    print("Requires review: dynamic paths, environment, subprocesses, startup order, local IPC, authentication and egress.")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
