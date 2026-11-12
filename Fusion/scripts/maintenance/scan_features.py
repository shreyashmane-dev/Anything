import os
import re
import json
from pathlib import Path

ROOT = Path("D:/Freelancing/Fusion")

# 1. Inspect Backend API Routers
api_dir = ROOT / "backend" / "api"
api_endpoints = []
for f in api_dir.glob("*.py"):
    if f.name == "__init__.py":
        continue
    content = f.read_text(encoding="utf-8")
    router_prefix = ""
    prefix_match = re.search(r'APIRouter\(prefix="([^"]+)"', content)
    if prefix_match:
        router_prefix = prefix_match.group(1)
    
    routes = re.findall(r'@router\.(get|post|put|delete|patch)\("([^"]*)"', content)
    for method, path in routes:
        full_route = router_prefix + path
        api_endpoints.append({
            "module": f.name,
            "method": method.upper(),
            "path": full_route
        })

# 2. Inspect Specialists
spec_dir = ROOT / "backend" / "core" / "specialists"
specialists = []
for f in spec_dir.glob("*.py"):
    if f.name in {"__init__.py", "base.py"}:
        continue
    content = f.read_text(encoding="utf-8")
    classes = re.findall(r'class\s+([A-Za-z0-9_]+)\(BaseSpecialist\):', content)
    for c in classes:
        specialists.append({"file": f.name, "class": c})

# 3. Inspect Frontend Components
comp_dir = ROOT / "frontend" / "components"
components = []
for f in comp_dir.rglob("*.tsx"):
    components.append({
        "name": f.name,
        "path": f.relative_to(ROOT / "frontend").as_posix()
    })

# 4. Database Tables
schema_file = ROOT / "backend" / "core" / "database" / "schema.py"
schema_content = schema_file.read_text(encoding="utf-8")
tables = re.findall(r'CREATE TABLE IF NOT EXISTS\s+([a-zA-Z0-9_]+)', schema_content)

report_data = {
    "total_api_endpoints": len(api_endpoints),
    "api_endpoints": api_endpoints,
    "specialists": specialists,
    "components": components,
    "tables": tables
}

out_file = ROOT / "docs" / "reports" / "inventory_raw.json"
out_file.write_text(json.dumps(report_data, indent=2), encoding="utf-8")
print(f"Discovered {len(api_endpoints)} API endpoints, {len(specialists)} specialists, {len(components)} components, {len(tables)} tables.")

