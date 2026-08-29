"""Extensible toolchain recipes — built-ins, repairs, and AI-authored helpers."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from studio.config import ROOT, SETTINGS
from studio.product import PRODUCT_SLUG

RecipeRunner = Callable[[], dict]
_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,48}$")


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    title: str
    description: str
    run: RecipeRunner
    category: str = "repair"  # repair | maintain | experiment
    ai_runnable: bool = True


def config_recipes_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "crossforge" / PRODUCT_SLUG / "toolchain" / "recipes"


def workspace_recipes_dir() -> Path:
    return SETTINGS.projects_dir / ".crossforge" / "toolchain" / "recipes"


def studio_recipes_dir() -> Path:
    return ROOT / "toolchain" / "recipes"


def allowed_recipe_roots() -> list[Path]:
    roots = [config_recipes_dir(), workspace_recipes_dir(), studio_recipes_dir()]
    return [p.resolve() for p in roots]


def _run_script(path: Path, *, timeout_sec: int = 60 * 45) -> dict:
    path = path.resolve()
    allowed = allowed_recipe_roots()
    if not any(path.is_relative_to(root) for root in allowed if root.exists()):
        return {"status": "error", "output": f"Recipe path not allowed: {path}"}
    if not path.is_file():
        return {"status": "error", "output": f"Missing recipe script: {path}"}
    try:
        proc = subprocess.run(
            ["bash", str(path)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-20000:]
        return {
            "status": "ok" if proc.returncode == 0 else "error",
            "exit_code": proc.returncode or 0,
            "output": out,
        }
    except subprocess.TimeoutExpired as exc:
        return {"status": "error", "exit_code": 124, "output": str(exc)}


def _script_recipe(recipe_id: str, title: str, description: str, script: Path) -> Recipe:
    return Recipe(
        recipe_id=recipe_id,
        title=title,
        description=description,
        run=lambda p=script: _run_script(p),
        category="maintain",
    )


def discover_custom_recipes() -> list[Recipe]:
    found: list[Recipe] = []
    for root in allowed_recipe_roots():
        root.mkdir(parents=True, exist_ok=True)
        for script in sorted(root.glob("*.sh")):
            meta_path = script.with_suffix(".json")
            title = script.stem.replace("-", " ").replace("_", " ").title()
            description = "Custom toolchain recipe"
            category = "experiment"
            if meta_path.is_file():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    title = str(meta.get("title") or title)
                    description = str(meta.get("description") or description)
                    category = str(meta.get("category") or category)
                except (OSError, json.JSONDecodeError):
                    pass
            rid = f"custom_{script.stem}"
            found.append(
                Recipe(
                    recipe_id=rid,
                    title=title,
                    description=description,
                    run=lambda p=script: _run_script(p),
                    category=category,
                )
            )
    return found


def merge_registry(builtins: dict[str, Recipe]) -> dict[str, Recipe]:
    reg = dict(builtins)
    for recipe in discover_custom_recipes():
        reg[recipe.recipe_id] = recipe
    return reg


def list_recipe_manifest(registry: dict[str, Recipe]) -> list[dict]:
    out: list[dict] = []
    for recipe in registry.values():
        out.append(
            {
                "id": recipe.recipe_id,
                "title": recipe.title,
                "description": recipe.description,
                "category": recipe.category,
                "ai_runnable": recipe.ai_runnable,
            }
        )
    return sorted(out, key=lambda x: x["id"])


def run_recipe(registry: dict[str, Recipe], recipe_id: str) -> dict:
    recipe = registry.get(recipe_id)
    if recipe is None:
        return {"status": "error", "output": f"Unknown recipe: {recipe_id}"}
    try:
        result = recipe.run()
    except Exception as exc:  # noqa: BLE001
        result = {"status": "error", "output": str(exc)}
    result["recipe_id"] = recipe_id
    result["title"] = recipe.title
    return result


def save_experiment_recipe(*, name: str, script: str, description: str = "") -> dict:
    if not _NAME_RE.match(name):
        return {
            "status": "error",
            "output": "Name must match ^[a-z][a-z0-9_-]{1,48}$",
        }
    if len(script) > 40000:
        return {"status": "error", "output": "Script too large (max 40k)."}
    dest_dir = workspace_recipes_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    script_path = dest_dir / f"{name}.sh"
    script_path.write_text(script.strip() + "\n", encoding="utf-8")
    script_path.chmod(script_path.stat().st_mode | 0o755)
    meta = {"title": name.replace("_", " ").title(), "description": description or "AI experiment recipe", "category": "experiment"}
    script_path.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {
        "status": "ok",
        "path": str(script_path),
        "recipe_id": f"custom_{name}",
        "output": f"Saved experiment recipe {script_path}. Run via POST /api/toolchain/recipes/custom_{name}/run",
    }


def ensure_recipe_dirs() -> None:
    for root in allowed_recipe_roots():
        root.mkdir(parents=True, exist_ok=True)
        readme = root / "README.txt"
        if not readme.is_file():
            readme.write_text(
                "Drop *.sh recipes here (optional *.json metadata).\n"
                "AI assistants can also POST /api/toolchain/experiments to add helpers.\n",
                encoding="utf-8",
            )
