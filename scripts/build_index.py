#!/usr/bin/env python3
"""Validate source plugin files and build the exteraGram schema-1 catalog."""
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METADATA = ("id", "name", "version", "description", "author", "icon",
            "app_version", "sdk_version", "requirements", "category")
REQUIRED = ("id", "name", "version")

def metadata(path):
    blob = path.read_bytes()
    if not blob or len(blob) > 2 * 1024 * 1024:
        raise ValueError(f"{path.name}: file is empty or exceeds 2 MiB")
    source = blob.decode("utf-8")
    parsed = ast.parse(source, filename=str(path))
    compile(parsed, str(path), "exec")
    out = {}
    keys = {f"__{key}__": key for key in METADATA}
    for node in parsed.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id in keys:
                key = keys[target.id]
                if key in out:
                    raise ValueError(f"{path.name}: duplicate {key}")
                out[key] = ast.literal_eval(value)
    if any(not isinstance(out.get(key), str) or not out[key].strip() for key in REQUIRED):
        raise ValueError(f"{path.name}: missing required string metadata")
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{1,31}", out["id"]):
        raise ValueError(f"{path.name}: invalid plugin id")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", out["version"]):
        raise ValueError(f"{path.name}: invalid version (expected x.y.z)")
    categories = out.get("category")
    if isinstance(categories, str):
        categories = [categories]
    if not isinstance(categories, list) or not 1 <= len(categories) <= 3 or any(
        not isinstance(category, str) or not category for category in categories
    ):
        raise ValueError(f"{path.name}: expected one to three catalog categories")
    out.update(file=path.relative_to(ROOT).as_posix(),
               sha256=hashlib.sha256(blob).hexdigest(), size=len(blob))
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--release", help="Require all plugin versions to equal this v-prefixed tag.")
    args = parser.parse_args()
    paths = sorted((ROOT / "plugins").glob("*.plugin"))
    names = {"batch_download.plugin", "media_organizer.plugin", "ayu_cache_first_playback.plugin",
             "ayu_forward_guard.plugin", "ayu_traffic_monitor.plugin", "ayu_video_cover_info.plugin"}
    if {p.name for p in paths} != names:
        parser.error(f"expected exactly {', '.join(sorted(names))}")
    entries = [metadata(p) for p in paths]
    if len({p["id"] for p in entries}) != len(entries):
        parser.error("duplicate plugin IDs")
    if args.release and {f"v{p['version']}" for p in entries} != {args.release}:
        parser.error("tag does not match all plugin versions")
    content = json.dumps({"schema": 1, "name": "AyuGram Plugins",
                          "description": "Independent plugins for AyuGram Android",
                          "plugins": entries}, ensure_ascii=False, indent=2) + "\n"
    target = ROOT / "extera-plugins.json"
    if args.check:
        if not target.is_file() or target.read_text(encoding="utf-8") != content:
            parser.error("outdated index; run python scripts/build_index.py")
    else:
        target.write_text(content, encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
