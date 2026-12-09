"""
Regenerate medipick-common/contracts/openapi*.json from the two FastAPI apps.

    python medipick-common/scripts/generate_openapi.py

Run with an interpreter that has both backends' requirements installed. Each app is imported
in its own subprocess (both are packages named `app`). Output:
  contracts/openapi.customer.json  — medipick-customer-backend (port 8000)
  contracts/openapi.pharmacy.json  — medipick-pharmacy-backend (port 8002)
  contracts/openapi.json           — both merged; each operation is tagged with its service
Never edit these files by hand.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_BACKEND = ROOT / "medipick-common" / "backend"
CONTRACTS = ROOT / "medipick-common" / "contracts"
SERVICES = {
    "customer": (ROOT / "medipick-customer-backend", "http://localhost:8000"),
    "pharmacy": (ROOT / "medipick-pharmacy-backend", "http://localhost:8002"),
}
DUMP = (
    "import json, sys; import app.main as m; "
    "api = getattr(m, 'fastapi_app', None) or m.app; "  # customer wraps FastAPI in Socket.IO
    "json.dump(api.openapi(), sys.stdout)"
)


def spec_for(service_dir: Path) -> dict:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(COMMON_BACKEND), str(service_dir)]),
           "APP_ENV": os.environ.get("APP_ENV", "development")}
    out = subprocess.run([sys.executable, "-c", DUMP], cwd=service_dir, env=env,
                         capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


def write(name: str, data: dict) -> None:
    (CONTRACTS / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    merged: dict = {
        "openapi": "3.1.0",
        "info": {
            "title": "MediPick Platform API",
            "version": "1.0.0",
            "description": "Generated from medipick-customer-backend and medipick-pharmacy-backend. "
                           "Operations are tagged `service:customer` or `service:pharmacy`; "
                           "call each on its own server.",
        },
        "servers": [{"url": url, "description": name} for name, (_, url) in SERVICES.items()],
        "paths": {},
        "components": {"schemas": {}},
    }
    shared_paths: list[str] = []
    for name, (service_dir, _) in SERVICES.items():
        spec = spec_for(service_dir)
        write(f"openapi.{name}.json", spec)
        for path, ops in spec.get("paths", {}).items():
            slot = merged["paths"].setdefault(path, {})
            for method, op in ops.items():
                if method in slot:
                    shared_paths.append(f"{method.upper()} {path}")
                    continue  # the customer backend's operation stays (it is listed first)
                op = dict(op)
                op["tags"] = [*op.get("tags", []), f"service:{name}"]
                slot[method] = op
        for schema, body in spec.get("components", {}).get("schemas", {}).items():
            merged["components"]["schemas"].setdefault(schema, body)
        print(f"{name}: {len(spec.get('paths', {}))} paths")
    write("openapi.json", merged)
    if shared_paths:
        print("Served by both backends (see the per-service files):")
        for p in shared_paths:
            print("  ", p)


if __name__ == "__main__":
    main()
