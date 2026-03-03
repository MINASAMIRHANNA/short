#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import json
import subprocess
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SERVICE_ORDER = ["redis", "nautilus_oms", "pump_hunter_producer", "ai_gatekeeper"]
EXCLUDE_DIRS = {".git", ".venv", "venv", "site-packages", "node_modules", "dist", "build", "__pycache__"}

SERVICE_DESCRIPTIONS = {
    "redis": "In-memory queue backend used for watch/signal flow and service coordination.",
    "nautilus_oms": "Consumes ARM_ENTRY events and manages order lifecycle plus OMS health/reconciliation.",
    "pump_hunter_producer": "Streams market data, applies filters/scoring, and publishes watch/entry candidates.",
    "ai_gatekeeper": "Consumes watch events, scores with model/fallback logic, and publishes gated entry signals.",
}

# Canonical alias groups and precedence (left -> right).
ALIAS_GROUPS: dict[str, list[str]] = {
    "require_oi_on_arm": ["PUMP_REQUIRE_OI_ON_ARM", "REQUIRE_OI_ON_ARM"],
    "oi_enforce_stage": ["PUMP_OI_ENFORCE_STAGE", "OI_ENFORCE_STAGE"],
    "watch_score_threshold": ["GK_WATCH_SCORE_THRESHOLD", "WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"],
    "prob_threshold": ["GK_PROB_THRESHOLD", "AI_MIN_PUMP_PROB_ARM"],
    "strategy_id": ["OMS_STRATEGY_ID", "STRATEGY_ID", "NAUTILUS_STRATEGY_ID"],
    "repair_exits": ["OMS_REPAIR_EXITS", "EXIT_REPAIR_ENABLED"],
    "trigger_gap_ticks": ["PUMP_TRIGGER_GAP_TICKS", "TRIGGER_GAP_TICKS"],
    "min_entry_notional": ["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"],
    "min_oi_notional": ["PUMP_MIN_OI_NOTIONAL_USDT", "MIN_OI_USDT"],
    "arm_ttl": ["PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"],
    "entry_buffer_pct": ["PUMP_ENTRY_BUFFER_PCT", "ENTRY_BUFFER_PCT"],
    "max_entry_distance_pct": ["PUMP_ENTRY_MAX_DISTANCE_PCT", "MAX_ENTRY_DISTANCE_PCT"],
    "signal_mode": ["SIGNAL_MODE"],
}


def is_secret_name(name: str) -> bool:
    u = name.upper()
    return any(tok in u for tok in ("SECRET", "TOKEN", "PASSWORD", "PASS", "API_KEY", "PRIVATE", "ACCESS_KEY"))


def is_excluded(path: Path) -> bool:
    return any(part in EXCLUDE_DIRS for part in path.parts)


@dataclass(frozen=True)
class Ref:
    var: str
    file: str
    line: int
    snippet: str
    func: str | None
    default: str | None
    required: bool


SERVICE_FUNCTION_SCOPES: dict[str, dict[str, set[str] | None]] = {
    "redis": {},
    "nautilus_oms": {
        "oms/config.py": {"load_oms_config"},
        "oms/main.py": None,
    },
    "pump_hunter_producer": {
        "config.py": {"load_producer_config"},
        "pump_hunter_futures_ws.py": None,
    },
    "ai_gatekeeper": {
        "config.py": {"load_ai_gatekeeper_config"},
        "ai_gatekeeper.py": None,
        "ai_store.py": None,
    },
}


def _const_str(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    if isinstance(node, ast.Constant):
        if node.value is None:
            return None
        if isinstance(node.value, bool):
            return "1" if node.value else "0"
        return str(node.value)
    return None


def _const_str_list(node: ast.AST | None) -> list[str]:
    if isinstance(node, (ast.List, ast.Tuple)):
        out: list[str] = []
        for elt in node.elts:
            s = _const_str(elt)
            if s:
                out.append(s)
        return out
    return []


def _attr_chain(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _attr_chain(node.value)
        if not base:
            return None
        return f"{base}.{node.attr}"
    return None


def _resolve_module(root: Path, current_file: Path, module: str | None, level: int) -> list[Path]:
    rel = current_file.relative_to(root)
    parent_parts = list(rel.parts[:-1])

    if level > 0:
        up = max(0, level - 1)
        if up <= len(parent_parts):
            base_parts = parent_parts[: len(parent_parts) - up]
        else:
            base_parts = []
    else:
        base_parts = []

    mod_parts: list[str] = []
    if module:
        mod_parts = [p for p in module.split(".") if p]

    path_parts = base_parts + mod_parts
    cands: list[Path] = []

    if path_parts:
        file_cand = root.joinpath(*path_parts).with_suffix(".py")
        init_cand = root.joinpath(*path_parts, "__init__.py")
        cands.extend([file_cand, init_cand])
    else:
        init_cand = root.joinpath(*base_parts, "__init__.py") if base_parts else root / "__init__.py"
        cands.append(init_cand)

    return [p for p in cands if p.exists() and p.is_file() and not is_excluded(p)]


def extract_refs_and_imports(path: Path, repo_root: Path) -> tuple[list[Ref], list[tuple[str | None, int, list[str]]]]:
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    tree = ast.parse(src, filename=str(path))
    refs: list[Ref] = []
    imports: list[tuple[str | None, int, list[str]]] = []

    class V(ast.NodeVisitor):
        def __init__(self) -> None:
            self.fn_stack: list[str] = []

        def _add(self, var: str, node: ast.AST, default: str | None, required: bool) -> None:
            if not var:
                return
            line = getattr(node, "lineno", 0) or 0
            snippet = lines[line - 1].strip() if 1 <= line <= len(lines) else ""
            refs.append(
                Ref(
                    var=var,
                    file=str(path.relative_to(repo_root)),
                    line=line,
                    snippet=snippet,
                    func=self.fn_stack[-1] if self.fn_stack else None,
                    default=default,
                    required=required,
                )
            )

        def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
            self.fn_stack.append(node.name)
            self.generic_visit(node)
            self.fn_stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> Any:
            self.fn_stack.append(node.name)
            self.generic_visit(node)
            self.fn_stack.pop()

        def visit_Import(self, node: ast.Import) -> Any:
            for n in node.names:
                imports.append((n.name, 0, []))
            self.generic_visit(node)

        def visit_ImportFrom(self, node: ast.ImportFrom) -> Any:
            imports.append((node.module, node.level, [n.name for n in node.names]))
            self.generic_visit(node)

        def visit_Subscript(self, node: ast.Subscript) -> Any:
            if _attr_chain(node.value) == "os.environ":
                key = _const_str(node.slice)
                if key:
                    self._add(key, node, default=None, required=True)
            self.generic_visit(node)

        def visit_Call(self, node: ast.Call) -> Any:
            fn = _attr_chain(node.func)
            if fn in {"env_bool", "env_int", "env_float"}:
                if node.args:
                    key = _const_str(node.args[0])
                    if key:
                        default = _const_str(node.args[1]) if len(node.args) > 1 else None
                        self._add(key, node, default=default, required=False)
            elif fn in {"env_int_any", "env_float_any"}:
                keys = _const_str_list(node.args[0] if node.args else None)
                default = _const_str(node.args[1]) if len(node.args) > 1 else None
                for key in keys:
                    self._add(key, node, default=default, required=False)
            elif fn == "os.getenv":
                if node.args:
                    key = _const_str(node.args[0])
                    if key:
                        default = _const_str(node.args[1]) if len(node.args) > 1 else None
                        self._add(key, node, default=default, required=False)
            elif fn == "os.environ.get":
                if node.args:
                    key = _const_str(node.args[0])
                    if key:
                        default = _const_str(node.args[1]) if len(node.args) > 1 else None
                        self._add(key, node, default=default, required=False)

            for kw in node.keywords:
                if kw.arg == "envvar":
                    one = _const_str(kw.value)
                    if one:
                        self._add(one, kw.value, default=None, required=False)
                    many = _const_str_list(kw.value)
                    for item in many:
                        self._add(item, kw.value, default=None, required=False)

            self.generic_visit(node)

    V().visit(tree)
    return refs, imports


def load_compose(compose_file: str, repo_root: Path) -> dict[str, Any]:
    cmd = ["docker", "compose", "-f", compose_file, "config", "--format", "json"]
    proc = subprocess.run(cmd, cwd=repo_root, text=True, capture_output=True, check=True)
    return json.loads(proc.stdout)


def service_scan_plan(service: str, spec: dict[str, Any], repo_root: Path) -> tuple[str, Path | None, Path | None, list[Path]]:
    build = spec.get("build")
    if isinstance(build, str):
        context = (repo_root / build).resolve()
        dockerfile = context / "Dockerfile"
    elif isinstance(build, dict):
        context = Path(str(build.get("context", repo_root))).resolve()
        dockerfile_name = str(build.get("dockerfile", "Dockerfile"))
        dockerfile = (context / dockerfile_name).resolve() if not Path(dockerfile_name).is_absolute() else Path(dockerfile_name)
    else:
        context = None
        dockerfile = None

    if context is None or not context.exists() or not context.is_dir():
        fallback = repo_root / service
        if fallback.exists() and fallback.is_dir():
            seeds = sorted([p for p in fallback.rglob("*.py") if p.is_file() and not is_excluded(p)])
            return "fallback", fallback.resolve(), None, seeds
        return "unknown", None, None, []

    seeds: set[Path] = set()

    # Seed from command entrypoint.
    command = spec.get("command") or []
    if isinstance(command, list) and command:
        if command[0] in {"python", "python3"}:
            if len(command) >= 3 and command[1] == "-m":
                mod_file = context.joinpath(*command[2].split(".")).with_suffix(".py")
                if mod_file.exists() and mod_file.is_file():
                    seeds.add(mod_file.resolve())
            elif len(command) >= 2:
                script = context / command[1]
                if script.exists() and script.is_file():
                    seeds.add(script.resolve())

    if not seeds:
        for py in context.rglob("*.py"):
            if py.is_file() and not is_excluded(py):
                seeds.add(py.resolve())

    return "build_context", context, dockerfile, sorted(seeds)


def scan_service_code(root: Path, seed_files: list[Path], repo_root: Path) -> list[Ref]:
    visited: set[Path] = set()
    q: deque[Path] = deque()
    refs: list[Ref] = []

    for s in sorted(seed_files):
        if s.exists() and s.is_file() and not is_excluded(s) and root in s.parents:
            q.append(s)

    while q:
        file = q.popleft()
        if file in visited:
            continue
        visited.add(file)
        try:
            file_refs, imports = extract_refs_and_imports(file, repo_root)
        except Exception:
            continue
        refs.extend(file_refs)

        for module, level, names in imports:
            for cand in _resolve_module(root, file, module, level):
                if cand not in visited:
                    q.append(cand)

            # Handle "from x import y" where y may be a module path.
            if module:
                for n in names:
                    if n == "*":
                        continue
                    mod = f"{module}.{n}"
                    for cand in _resolve_module(root, file, mod, 0):
                        if cand not in visited:
                            q.append(cand)

    return refs


def unique_used_in(refs: list[Ref]) -> list[dict[str, Any]]:
    seen: set[tuple[str, int, str]] = set()
    out: list[dict[str, Any]] = []
    for r in sorted(refs, key=lambda x: (x.file, x.line, x.snippet)):
        k = (r.file, r.line, r.snippet)
        if k in seen:
            continue
        seen.add(k)
        out.append({"file": r.file, "line": r.line, "snippet": r.snippet})
    return out


def build_manifest(compose: dict[str, Any], compose_file: str, repo_root: Path) -> dict[str, Any]:
    services = compose.get("services", {})

    alias_by_var: dict[str, set[str]] = defaultdict(set)
    group_by_var: dict[str, set[str]] = defaultdict(set)
    for group, vars_ in ALIAS_GROUPS.items():
        for v in vars_:
            group_by_var[v].add(group)
        for i, v in enumerate(vars_):
            for j, o in enumerate(vars_):
                if i != j:
                    alias_by_var[v].add(o)

    checks = {
        "used_in_code_but_missing_in_compose": {},
        "present_in_compose_but_unused_in_code": {},
        "conflicting_alias_values": [],
    }
    manifest_services: dict[str, Any] = {}

    for svc in SERVICE_ORDER:
        if svc not in services:
            continue
        spec = services[svc]
        mode, scan_root, dockerfile, seeds = service_scan_plan(svc, spec, repo_root)

        env = spec.get("environment") or {}
        compose_env_keys = set(env.keys())
        compose_env_values = {k: str(v) for k, v in env.items()}

        refs: list[Ref] = []
        if mode in {"build_context", "fallback"} and scan_root is not None:
            refs = scan_service_code(scan_root, seeds, repo_root)

        scoped_refs: list[Ref] = []
        fn_scopes = SERVICE_FUNCTION_SCOPES.get(svc, {})
        for r in refs:
            allowed = fn_scopes.get(r.file)
            if allowed is None and r.file in fn_scopes:
                scoped_refs.append(r)
                continue
            if allowed is None and r.file not in fn_scopes:
                # Keep refs from non-scoped files discovered via imports.
                scoped_refs.append(r)
                continue
            if r.func in allowed:
                scoped_refs.append(r)
        refs = scoped_refs

        refs_by_var: dict[str, list[Ref]] = defaultdict(list)
        for r in refs:
            refs_by_var[r.var].append(r)

        code_vars = set(refs_by_var.keys())
        required_code_vars = {v for v, rs in refs_by_var.items() if any(r.required for r in rs)}
        if mode == "unknown":
            all_vars = sorted(compose_env_keys)
        else:
            all_vars = sorted(code_vars | compose_env_keys)

        vars_payload: dict[str, Any] = {}
        for var in all_vars:
            var_refs = refs_by_var.get(var, [])
            defaults = [r.default for r in var_refs if r.default is not None]
            default = defaults[0] if defaults else None
            secret = is_secret_name(var)
            required = any(r.required for r in var_refs) or (secret and (default is None or default == ""))
            from_code: bool | str = "unknown" if mode == "unknown" else (var in code_vars)

            vars_payload[var] = {
                "required": bool(required),
                "default": default,
                "secret": bool(secret),
                "aliases": sorted(alias_by_var.get(var, set())),
                "alias_group": sorted(group_by_var.get(var, set())),
                "used_in": unique_used_in(var_refs),
                "from_compose": var in compose_env_keys,
                "from_code": from_code,
            }

        if mode == "unknown":
            missing = []
            unused = []
        else:
            missing = []
            for v in sorted(required_code_vars):
                if v in compose_env_keys:
                    continue
                aliases = set(alias_by_var.get(v, set()))
                if aliases and any(a in compose_env_keys for a in aliases):
                    continue
                missing.append(v)
            unused = sorted(v for v in compose_env_keys if v not in code_vars)

        checks["used_in_code_but_missing_in_compose"][svc] = missing
        checks["present_in_compose_but_unused_in_code"][svc] = unused

        service_conflicts: list[dict[str, Any]] = []
        for group, vars_ in sorted(ALIAS_GROUPS.items()):
            present = [v for v in vars_ if v in compose_env_values]
            if len(present) < 2:
                continue
            vals = {compose_env_values[v] for v in present}
            if len(vals) <= 1:
                continue

            safe_values = {
                v: ("<redacted>" if is_secret_name(v) else compose_env_values[v])
                for v in present
            }
            conflict = {
                "service": svc,
                "group": group,
                "values": safe_values,
                "precedence": vars_,
                "note": "Different alias values detected; precedence is left-to-right.",
            }
            service_conflicts.append(conflict)
            checks["conflicting_alias_values"].append(conflict)

        manifest_services[svc] = {
            "description": SERVICE_DESCRIPTIONS.get(svc, ""),
            "scan_mode": mode,
            "scan_root": str(scan_root) if scan_root else None,
            "dockerfile": str(dockerfile) if dockerfile else None,
            "seed_files": [str(p.relative_to(repo_root)) for p in sorted(seeds) if p.exists()],
            "conflicts": service_conflicts,
            "vars": dict(sorted(vars_payload.items())),
        }

    # Unique-var summary to reduce inflated per-service duplicates.
    required_vars: set[str] = set()
    optional_vars: set[str] = set()
    secret_vars: set[str] = set()
    missing_vars: set[tuple[str, str]] = set()
    unused_vars: set[tuple[str, str]] = set()

    compose_global: set[str] = set()
    code_global: set[str] = set()
    for svc, payload in manifest_services.items():
        compose_global.update(payload["vars"].keys())
        for var, spec in payload["vars"].items():
            if spec["secret"]:
                secret_vars.add(var)
            if spec["required"]:
                required_vars.add(var)
            else:
                optional_vars.add(var)
            if spec["from_code"] is True:
                code_global.add(var)
        for var in checks["used_in_code_but_missing_in_compose"].get(svc, []):
            missing_vars.add((svc, var))
        for var in checks["present_in_compose_but_unused_in_code"].get(svc, []):
            unused_vars.add((svc, var))

    summary = {
        "services": len(manifest_services),
        "required": len(required_vars),
        "optional": len(optional_vars),
        "secrets": len(secret_vars),
        "missing": len(missing_vars),
        "unused": len(sorted(compose_global - code_global)),
        "conflicts": len(checks["conflicting_alias_values"]),
    }

    aliases_payload = [
        {"group": group, "precedence": vars_, "canonical": vars_[0], "aliases": vars_[1:]}
        for group, vars_ in sorted(ALIAS_GROUPS.items())
    ]

    return {
        "compose_file": compose_file,
        "services": manifest_services,
        "aliases": aliases_payload,
        "checks": checks,
        "summary": summary,
    }


def write_manifest(out_dir: Path, manifest: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_matrix(out_dir: Path, manifest: dict[str, Any]) -> None:
    services = manifest["services"]
    all_vars = sorted({v for svc in services.values() for v in svc["vars"].keys()})

    lines = [
        "# Environment Matrix",
        "",
        "| ENV var | services | required? | secret? | default | alias_group | aliases | notes |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for var in all_vars:
        svc_names = sorted([name for name, spec in services.items() if var in spec["vars"]])
        specs = [services[s]["vars"][var] for s in svc_names]
        req = any(bool(s["required"]) for s in specs)
        sec = any(bool(s["secret"]) for s in specs)

        defaults = sorted({str(s["default"]) for s in specs if s["default"] is not None})
        default = defaults[0] if len(defaults) == 1 else ("mixed" if defaults else "")
        groups = sorted({g for s in specs for g in s.get("alias_group", [])})
        aliases = sorted({a for s in specs for a in s.get("aliases", [])})

        notes: list[str] = []
        missing_svcs = [
            s
            for s in svc_names
            if services[s]["vars"][var]["from_code"] is True and not services[s]["vars"][var]["from_compose"]
        ]
        unused_svcs = [
            s
            for s in svc_names
            if services[s]["vars"][var]["from_code"] is True and services[s]["vars"][var]["from_compose"] and not services[s]["vars"][var]["used_in"]
        ]
        unknown_svcs = [s for s in svc_names if services[s]["vars"][var]["from_code"] == "unknown"]

        if missing_svcs:
            notes.append("missing_in_compose:" + ",".join(missing_svcs))
        if unused_svcs:
            notes.append("unused_in_code:" + ",".join(unused_svcs))
        if unknown_svcs:
            notes.append("code_scan_unknown:" + ",".join(unknown_svcs))

        lines.append(
            "| {var} | {services} | {req} | {sec} | {default} | {groups} | {aliases} | {notes} |".format(
                var=var,
                services=", ".join(svc_names),
                req="yes" if req else "no",
                sec="yes" if sec else "no",
                default=default,
                groups=", ".join(groups),
                aliases=", ".join(aliases),
                notes="; ".join(notes),
            )
        )

    (out_dir / "ENV_MATRIX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _var_line(var: str, spec: dict[str, Any]) -> str:
    default = spec["default"] if spec["default"] is not None else "<none>"
    aliases = ", ".join(f"`{a}`" for a in spec.get("aliases", [])) if spec.get("aliases") else ""
    groups = ", ".join(spec.get("alias_group", [])) if spec.get("alias_group") else ""
    parts = [
        f"- `{var}`",
        f"required={'yes' if spec['required'] else 'no'}",
        f"compose={'yes' if spec['from_compose'] else 'no'}",
        f"code={spec['from_code']}",
        f"default={default}",
    ]
    if groups:
        parts.append(f"alias_group={groups}")
    if aliases:
        parts.append(f"aliases={aliases}")
    return " ".join(parts)


def _example_block(payload: dict[str, Any], shared: set[str]) -> str:
    lines: list[str] = []
    for var in sorted(payload["vars"].keys()):
        spec = payload["vars"][var]
        if spec["secret"]:
            val = "CHANGEME"
        elif spec["default"] is not None:
            val = str(spec["default"])
        else:
            val = ""
        tags: list[str] = []
        if var in shared:
            tags.append("shared")
        if spec.get("alias_group"):
            tags.append("alias_group:" + ",".join(spec["alias_group"]))
        comment = f"  # {'; '.join(tags)}" if tags else ""
        lines.append(f"{var}={val}{comment}")
    return "\n".join(lines)


def write_service_docs(out_dir: Path, manifest: dict[str, Any]) -> None:
    services_dir = out_dir / "services"
    services_dir.mkdir(parents=True, exist_ok=True)

    services = manifest["services"]
    var_usage_count: dict[str, int] = defaultdict(int)
    for payload in services.values():
        for var, spec in payload["vars"].items():
            if spec["from_code"] is True:
                var_usage_count[var] += 1

    for svc in SERVICE_ORDER:
        if svc not in services:
            continue
        payload = services[svc]
        vars_map = payload["vars"]
        shared_vars = {v for v in vars_map.keys() if var_usage_count.get(v, 0) > 1}

        required_vars = sorted([v for v, s in vars_map.items() if s["required"]])
        optional_vars = sorted([v for v, s in vars_map.items() if not s["required"]])
        secret_vars = sorted([v for v, s in vars_map.items() if s["secret"]])

        alias_items: list[str] = []
        for alias in manifest["aliases"]:
            present = any(v in vars_map for v in alias["precedence"])
            if not present:
                continue
            chain = " -> ".join(f"`{v}`" for v in alias["precedence"])
            alias_items.append(f"- `{alias['group']}`: {chain} (precedence left-to-right)")

        used_in_lines: list[str] = []
        for var in sorted(vars_map.keys()):
            spec = vars_map[var]
            if spec["from_code"] is not True:
                continue
            for ref in spec["used_in"]:
                used_in_lines.append(f"- `{var}`: `{ref['file']}:{ref['line']}` `{ref['snippet']}`")

        conflict_lines: list[str] = []
        for c in sorted(payload.get("conflicts", []), key=lambda x: x["group"]):
            vals = ", ".join(f"`{k}`={v!r}" for k, v in sorted(c["values"].items()))
            prec = " -> ".join(f"`{v}`" for v in c["precedence"])
            conflict_lines.append(f"- group=`{c['group']}` values: {vals}; precedence: {prec}")

        lines = [
            f"# {svc}",
            "",
            payload.get("description", ""),
            "",
            f"Scan mode: `{payload.get('scan_mode')}`",
            f"Scan root: `{payload.get('scan_root')}`",
            "",
            "## Required vars",
        ]
        lines.extend([_var_line(v, vars_map[v]) for v in required_vars] or ["- None"])

        lines.extend(["", "## Optional vars"])
        lines.extend([_var_line(v, vars_map[v]) for v in optional_vars] or ["- None"])

        lines.extend(["", "## Secrets"])
        lines.extend([f"- `{v}`" for v in secret_vars] or ["- None"])

        lines.extend(["", "## Legacy aliases"])
        lines.extend(alias_items or ["- None"])

        lines.extend(["", "## Conflicts"])
        lines.extend(conflict_lines or ["- None"])

        lines.extend(["", "## Where used"])
        lines.extend(used_in_lines or ["- No code references detected."])

        lines.extend(["", "## Example env block", "```env", _example_block(payload, shared_vars), "```"])

        lines.extend(["", "## Shared vars"])
        lines.extend([f"- `{v}`" for v in sorted(shared_vars)] or ["- None"])

        (services_dir / f"{svc}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_templates(repo_root: Path, manifest: dict[str, Any]) -> None:
    tdir = repo_root / "env" / "templates"
    tdir.mkdir(parents=True, exist_ok=True)
    services = manifest["services"]

    var_usage_count: dict[str, int] = defaultdict(int)
    for payload in services.values():
        for var, spec in payload["vars"].items():
            if spec["from_code"] is True:
                var_usage_count[var] += 1

    for svc in SERVICE_ORDER:
        if svc not in services:
            continue
        payload = services[svc]
        lines = [f"# {svc} environment template", "# Generated by scripts/env_audit.py", ""]

        for var in sorted(payload["vars"].keys()):
            spec = payload["vars"][var]
            tags: list[str] = []
            if var_usage_count.get(var, 0) > 1:
                tags.append("shared")
            if spec["secret"]:
                tags.append("secret")
            if spec.get("alias_group"):
                tags.append("alias_group:" + ",".join(spec["alias_group"]))
            comment = f"  # {'; '.join(tags)}" if tags else ""

            if spec["secret"]:
                val = "CHANGEME"
            elif spec["default"] is not None:
                val = str(spec["default"])
            else:
                val = ""
            lines.append(f"{var}={val}{comment}")

        (tdir / f"{svc}.env.example").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate per-service env manifest/docs/templates.")
    parser.add_argument("--compose", default="docker-compose.yml", help="Compose file path")
    parser.add_argument("--out", default="docs/env", help="Output docs directory")
    args = parser.parse_args()

    repo_root = Path.cwd()
    compose = load_compose(args.compose, repo_root)
    manifest = build_manifest(compose, args.compose, repo_root)

    out_dir = (repo_root / args.out).resolve()
    write_manifest(out_dir, manifest)
    write_matrix(out_dir, manifest)
    write_service_docs(out_dir, manifest)
    write_templates(repo_root, manifest)

    s = manifest["summary"]
    print(
        "env_audit summary "
        f"required={s['required']} optional={s['optional']} secrets={s['secrets']} "
        f"missing={s['missing']} unused={s['unused']} conflicts={s['conflicts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
