"""Windows ↔ desktop D.I.S.K bridge (python3 entry module).

CLI: python win_bridge.py <function> [args...]
Prints a JSON object on stdout.
Support dir: %LOCALAPPDATA%\\D.I.S.K (DISK_SUPPORT_DIR).
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

_runtime_root: Path | None = None
_ready = False


def _log(msg: str) -> None:
    print(f"[disk-bridge] {msg}", file=sys.stderr, flush=True)


def configure(runtime_root: str) -> dict[str, Any]:
    global _runtime_root, _ready
    root = Path(runtime_root).resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"runtime root missing: {root}"}

    os.environ["DISK_WINDOWS"] = "1"
    os.environ["DISK_DATA_ROOT"] = str(root)
    if not os.environ.get("DISK_SUPPORT_DIR"):
        local = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if local:
            os.environ["DISK_SUPPORT_DIR"] = str(Path(local) / "D.I.S.K")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    for mod in list(sys.modules):
        if mod == "src" or mod.startswith("src."):
            del sys.modules[mod]

    try:
        from src import config_loader as cl

        cl.ROOT = root
        cl.CONFIG_DIR = root / "config"
        support = Path(os.environ.get("DISK_SUPPORT_DIR") or os.environ.get("DISK_DATA_ROOT") or root)
        cl.DATA_DIR = support / "data"
        cl.REPORTS_DIR = support / "reports"
        cl.CHARTS_DIR = support / "charts"
        cl.MODELS_DIR = root / "models"
        cl.PROBE_OUTPUT = cl.DATA_DIR / "algorithm_probe.json"
        cl.ensure_dirs()
    except Exception as exc:
        return {"ok": False, "error": f"config_loader bind failed: {exc}", "trace": traceback.format_exc()}

    try:
        import sklearn

        sklearn_stub = bool(getattr(sklearn, "IS_STUB", False))
        inference = "sklearn-stub" if sklearn_stub else "sklearn"
    except Exception:
        sklearn_stub = True
        inference = "json-fallback"
    try:
        import numpy  # noqa: F401

        if (root / "models" / "disinfo_binary.portable.npz").is_file():
            inference = "portable-numpy"
    except Exception:
        pass

    _runtime_root = root
    _ready = True
    try:
        from src.host_profile import apply_host_environment, current_profile
        from src.accelerator import apply_runtime_environment

        apply_host_environment()
        apply_runtime_environment()
        host = current_profile().as_dict()
        host["label"] = current_profile().label
    except Exception:
        host = {"tier": "unknown", "is_pi": False, "label": "host profile unavailable"}

    version = _read(root / "VERSION") or "1.0.16"
    parity = _read(root / "WINDOWS_PARITY_VERSION") or _read(root / "MACOS_PARITY_VERSION") or version
    seed_info = _master_seed_summary(root)
    return {
        "ok": True,
        "root": str(root),
        "version": version,
        "parity": parity,
        "sklearn_stub": sklearn_stub,
        "inference_backend": inference,
        "python": sys.version.split()[0],
        "portable_models": bool(
            (root / "models" / "disinfo_binary.portable.npz").is_file()
            and (root / "models" / "operation_type.portable.npz").is_file()
        ),
        "master_seed": seed_info,
        "host": host,
    }


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _row(
    rid: str,
    title: str,
    subtitle: str = "",
    detail: str = "",
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": rid,
        "title": title,
        "subtitle": subtitle,
        "detail": detail,
    }
    payload.update(extra)
    return payload


def _json_load(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _chart_gallery(root: Path) -> list[dict[str, Any]]:
    from src.config_loader import CHARTS_DIR

    dirs = [CHARTS_DIR, root / "charts"]
    seen: set[str] = set()
    charts: list[dict[str, Any]] = []
    for folder in dirs:
        if not folder.is_dir():
            continue
        for p in sorted(folder.glob("*.png")):
            if p.name in seen:
                continue
            seen.add(p.name)
            charts.append({"path": str(p.resolve()), "title": p.stem.replace("_", " ").title()})
    return charts


def _master_seed_summary(root: Path) -> dict[str, Any]:
    manifest = root / "data" / "master_seed" / "manifest.json"
    if not manifest.is_file():
        return {"present": False}
    data = _json_load(manifest) or {}
    return {
        "present": True,
        "app_version": data.get("app_version", ""),
        "built_at": data.get("built_at", ""),
        "kind": data.get("kind", ""),
        "file_count": len(data.get("files") or []),
    }


def _snapshot_pipeline(root: Path) -> dict[str, Any]:
    from src.pipeline_presets import pipeline_config, preset_names, get_preset

    cfg = pipeline_config()
    preset = get_preset()
    mirrors = _json_load(root / "config" / "mirrors.yaml") or {}
    if isinstance(mirrors, str):
        mirrors = {}
    try:
        from src.config_loader import load_yaml

        mirrors = load_yaml("mirrors.yaml")
    except OSError:
        pass
    meta = mirrors.get("mirror_meta") or {}
    hosts = meta.get("hosts") or []
    mirror_rows = []
    for i, h in enumerate(hosts[:40]):
        if isinstance(h, dict):
            mirror_rows.append(
                _row(
                    f"mirror-{i}",
                    str(h.get("url", h.get("host", "mirror"))),
                    f"status={h.get('status', '—')} latency={h.get('latency_ms', '—')}",
                    json.dumps(h, default=str)[:2000],
                )
            )
        else:
            mirror_rows.append(_row(f"mirror-{i}", str(h), "mirror host"))
    if not mirror_rows:
        for i, url in enumerate((mirrors.get("mirrors") or [])[:40]):
            mirror_rows.append(_row(f"mirror-{i}", str(url), "configured mirror"))

    preset_rows = []
    for name in preset_names():
        p = get_preset(name)
        preset_rows.append(
            _row(
                f"preset-{name}",
                name.title(),
                str(p.get("description", "")),
                f"default={cfg.get('default_preset') == name}",
                badge="default" if cfg.get("default_preset") == name else "",
            )
        )

    return {
        "ok": True,
        "rows": preset_rows + mirror_rows,
        "metrics": {
            "default_preset": str(cfg.get("default_preset", preset.get("name", "standard"))),
            "mirror_updated": str(meta.get("last_updated", "never")),
            "mirror_count": str(len(mirrors.get("mirrors") or [])),
            "use_x_api": str(cfg.get("use_x_api", False)),
        },
        "summary": (
            f"Pipeline ready — default preset {cfg.get('default_preset', 'standard')}. "
            f"{len(mirrors.get('mirrors') or [])} mirrors configured."
        ),
    }


def _snapshot_security(root: Path) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    metrics: dict[str, str] = {}
    try:
        from src.vpn import get_status, is_enabled, kill_switch_enabled, load_vpn_config, theatre_geo_routing_enabled

        vpn_cfg = load_vpn_config()
        status = get_status(verify_ip=False)
        metrics["vpn_enabled"] = str(is_enabled())
        metrics["kill_switch"] = str(kill_switch_enabled())
        metrics["theatre_geo_routing"] = str(theatre_geo_routing_enabled())
        metrics["vpn_state"] = str(status.state if hasattr(status, "state") else status)
        rows.append(
            _row(
                "vpn",
                "VPN",
                f"enabled={is_enabled()} kill_switch={kill_switch_enabled()}",
                json.dumps({"config": vpn_cfg, "status": str(status)}, default=str)[:3000],
            )
        )
    except Exception as exc:
        rows.append(_row("vpn", "VPN", "unavailable", str(exc)))

    try:
        from src.proxy_pool import load_proxy_pool_config

        pool = load_proxy_pool_config()
        proxies = pool.get("proxies") or []
        metrics["proxy_count"] = str(len(proxies))
        for i, p in enumerate(proxies[:30]):
            if isinstance(p, dict):
                rows.append(
                    _row(
                        f"proxy-{i}",
                        str(p.get("host", p.get("url", "proxy"))),
                        f"country={p.get('country', '—')}",
                        json.dumps(p, default=str)[:1500],
                    )
                )
    except Exception as exc:
        rows.append(_row("proxy", "Proxy pool", "unavailable", str(exc)))

    return {
        "ok": True,
        "rows": rows or [_row("sec-0", "Security", "Configure VPN and proxies in Settings", "")],
        "metrics": metrics,
        "summary": "VPN, kill switch, and proxy pool for safe collection.",
    }


def _snapshot_algorithm(root: Path) -> dict[str, Any]:
    from src.config_loader import DATA_DIR

    probe = _json_load(DATA_DIR / "algorithm_probe.json") or {}
    if not probe:
        return {
            "ok": True,
            "rows": [_row("algo-0", "Algorithm probe", "No probe data yet", "Run Deep preset or Algorithm scan")],
            "metrics": {"state_media": "—", "bots": "—", "samples": "0"},
            "summary": "Search-rank visibility and suppression signals — run algorithm probe.",
        }
    amp = probe.get("amplification") or {}
    metrics = {
        "state_media": f"{amp.get('state_media_top_share', 0)}%",
        "bots": f"{amp.get('bot_top_share', 0)}%",
        "samples": str(probe.get("search_samples", 0)),
    }
    rows = []
    for i, r in enumerate((probe.get("keyword_dominance") or [])[:50]):
        rows.append(
            _row(
                f"dom-{i}",
                str(r.get("keyword", r.get("term", "keyword"))),
                f"share={r.get('share', r.get('top_share', '—'))}",
                json.dumps(r, default=str)[:2000],
            )
        )
    for i, r in enumerate((probe.get("suppression_signals") or [])[:30]):
        rows.append(
            _row(
                f"sup-{i}",
                str(r.get("signal", r.get("topic", "suppression"))),
                str(r.get("verdict", r.get("asymmetry", "")))[:120],
                json.dumps(r, default=str)[:2000],
            )
        )
    geo = probe.get("nato_geo_nation_diff") or {}
    for i, r in enumerate((geo.get("origin_matrix") or [])[:30]):
        rows.append(
            _row(
                f"geo-{i}",
                str(r.get("country", "nation")),
                f"RU={r.get('ru_share_pct')}% CN={r.get('cn_share_pct')}%",
                json.dumps(r, default=str)[:2000],
            )
        )
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "summary": f"Probe: {metrics['samples']} samples. State media top share {metrics['state_media']}.",
    }


def _snapshot_election(root: Path) -> dict[str, Any]:
    try:
        from src.election_manipulation_intel import load_election_view

        view = load_election_view("ALL") or {}
    except Exception:
        return _json_fallback_section("election", root)
    markers = view.get("map_markers") or []
    rows = []
    for i, m in enumerate(markers[:60]):
        rows.append(
            _row(
                f"em-{i}",
                str(m.get("label", m.get("country", "marker"))),
                str(m.get("verdict", m.get("boost_verdict", "")))[:100],
                json.dumps(m, default=str)[:2500],
                lat=m.get("lat"),
                lon=m.get("lon"),
            )
        )
    learn = view.get("learning") or {}
    metrics = {
        "nations": str(view.get("nations_scanned", 0)),
        "evidence": str(view.get("evidence_count", 0)),
        "boosted": str(view.get("boosted_parties", 0)),
        "platforms": str(view.get("platforms_with_signal", 0)),
        "learning": str(int(learn.get("research_phrases", 0) or 0) + int(learn.get("live_phrases", 0) or 0)),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "map_markers": markers,
        "summary": str(view.get("plain_english") or "Election manipulation — EU platform boost detection."),
    }


def _snapshot_propaganda(root: Path) -> dict[str, Any]:
    from src.config_loader import DATA_DIR

    summary_path = DATA_DIR / "anti_west_summary.json"
    summary = _json_load(summary_path) or {}
    rows = []
    campaigns = summary.get("campaigns") or summary.get("top_campaigns") or []
    if not campaigns:
        camp_csv = DATA_DIR / "anti_west_campaigns.csv"
        if camp_csv.is_file():
            try:
                import pandas as pd

                df = pd.read_csv(camp_csv)
                campaigns = df.to_dict(orient="records")
            except Exception:
                campaigns = []
    for i, c in enumerate(campaigns[:50]):
        if isinstance(c, dict):
            rows.append(
                _row(
                    f"prop-{i}",
                    str(c.get("campaign", c.get("name", "campaign")))[:80],
                    f"posts={c.get('post_count', c.get('posts', '—'))} origin={c.get('origin', '—')}",
                    json.dumps(c, default=str)[:2500],
                )
            )
    nato = summary.get("nato_breakdown") or {}
    platforms = nato.get("platform_breakdown") or summary.get("platform_breakdown") or {}
    for i, (plat, count) in enumerate(list(platforms.items())[:20]):
        rows.append(_row(f"plat-{i}", str(plat), f"post_count={count}", ""))
    metrics = {
        "campaigns": str(len(campaigns)),
        "posts": str(summary.get("post_count", summary.get("posts_scored", 0))),
        "state_accounts": str(summary.get("state_account_posts", 0)),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "summary": "Anti-West propaganda campaigns with archive date filtering.",
    }


def _snapshot_ai_feed(root: Path) -> dict[str, Any]:
    from src.config_loader import DATA_DIR

    summary = _json_load(DATA_DIR / "disinfo_ai_summary.json")
    feed_doc = _json_load(DATA_DIR / "disinfo_ai_feed.json") or {}
    if summary is None:
        summary = feed_doc
    summary = summary or {}
    feed = summary.get("feed") or feed_doc.get("feed") or []
    rows = []
    for i, op in enumerate(feed[:60]):
        origin = op.get("origin") or {}
        deep = (op.get("ollama_deep") or {}).get("narrative", "")
        rows.append(
            _row(
                f"ai-{i}",
                str(op.get("operation_id", f"op-{i}")),
                str(op.get("what", ""))[:120],
                f"target={ (op.get('target') or {}).get('label', '') }\n"
                f"origin={origin.get('nation_label', origin.get('nation', ''))}\n"
                f"confidence={op.get('confidence')} posts={op.get('post_count')}\n"
                f"deep={deep[:500]}",
                confidence=str(op.get("confidence", "")),
            )
        )
    metrics = {
        "operations": str(summary.get("operations_detected", len(feed))),
        "scored": str(summary.get("posts_scored", 0)),
        "high_conf": str(summary.get("high_confidence_posts", 0)),
        "model": str(summary.get("inference_backend", summary.get("model_type", "TF-IDF")))[:40],
        "accelerator": str(summary.get("accelerator", summary.get("inference_backend", "CPU"))),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "summary": f"AI feed: {metrics['operations']} operations, backend {metrics['model']}.",
    }


def _data_dir(root: Path) -> Path:
    return root / "data"


def _json_fallback_section(kind: str, root: Path) -> dict[str, Any]:
    """Load cached JSON artifacts without importing pandas/sklearn (Mac host python3)."""
    data = _data_dir(root)
    rows: list[dict[str, Any]] = []
    metrics: dict[str, str] = {}
    summary = "Loaded from cached desktop artifacts (lightweight JSON reader)."
    map_markers: list[dict[str, Any]] = []

    if kind in {"algorithm"}:
        probe = _json_load(data / "algorithm_probe.json") or {}
        amp = probe.get("amplification") or {}
        metrics = {
            "state_media": f"{amp.get('state_media_top_share', 0)}%",
            "bots": f"{amp.get('bot_top_share', 0)}%",
            "samples": str(probe.get("search_samples", 0)),
        }
        for i, r in enumerate((probe.get("keyword_dominance") or [])[:40]):
            rows.append(_row(f"dom-{i}", str(r.get("keyword", "keyword")), str(r.get("share", "")), json.dumps(r, default=str)[:2000]))
        summary = f"Algorithm probe (cached): {metrics.get('samples', 0)} samples."

    elif kind in {"ai_feed", "fimi"}:
        summary_doc = _json_load(data / "disinfo_ai_summary.json") or _json_load(data / "disinfo_ai_feed.json") or {}
        feed = summary_doc.get("feed") or []
        for i, op in enumerate(feed[:50]):
            rows.append(_row(f"ai-{i}", str(op.get("operation_id", i)), str(op.get("what", ""))[:120], json.dumps(op, default=str)[:2500]))
        metrics = {"operations": str(summary_doc.get("operations_detected", len(feed)))}

    elif kind == "election":
        view = _json_load(data / "election_manipulation" / "election_latest.json") or {}
        map_markers = view.get("map_markers") or []
        for i, m in enumerate(map_markers[:50]):
            rows.append(_row(f"em-{i}", str(m.get("label", m.get("country", "marker"))), str(m.get("verdict", ""))[:80], json.dumps(m, default=str)[:2000]))
        metrics = {"evidence": str(view.get("evidence_count", 0)), "boosted": str(view.get("boosted_parties", 0))}
        summary = str(view.get("plain_english") or summary)

    elif kind in {"theatre", "live", "map"}:
        theatre_dir = data / "nato_theatre"
        if theatre_dir.is_dir():
            for path in sorted(theatre_dir.glob("*_live.json"))[:40]:
                doc = _json_load(path) or {}
                for j, c in enumerate((doc.get("campaigns") or [])[:5]):
                    rows.append(_row(f"th-{path.stem}-{j}", str(c.get("title", "campaign"))[:80], path.stem, json.dumps(c, default=str)[:2000]))
                map_markers.extend(doc.get("map_markers") or [])
        metrics = {"campaigns": str(len(rows))}
        summary = "NATO theatre (cached live JSON per nation)."

    elif kind == "hybrid":
        view = _json_load(data / "hybrid_warfare" / "hybrid_latest.json") or {}
        for i, a in enumerate((view.get("catalog") or view.get("attacks") or [])[:40]):
            rows.append(_row(f"hw-{i}", str(a.get("attack_type", a.get("type", "attack"))), "", json.dumps(a, default=str)[:2000]))
        metrics = {"catalog": str(len(rows))}
        summary = str(view.get("plain_english") or summary)

    elif kind == "tension":
        view = _json_load(data / "tension_points" / "latest.json") or {}
        for i, g in enumerate((view.get("grievances") or [])[:50]):
            rows.append(_row(f"ten-{i}", str(g.get("theme", g.get("category", "grievance"))), str(g.get("post_count", "")), json.dumps(g, default=str)[:2000]))
        map_markers = view.get("map_markers") or []
        metrics = {"grievances": str(len(view.get("grievances") or []))}

    elif kind == "units":
        view = _json_load(data / "units_intel" / "latest.json") or {}
        for i, p in enumerate((view.get("posts") or [])[:50]):
            rows.append(_row(f"un-{i}", str(p.get("channel", "telegram"))[:60], str(p.get("summary", p.get("text", "")))[:120], json.dumps(p, default=str)[:2000]))
        map_markers = view.get("map_markers") or []

    elif kind == "propaganda":
        view = _json_load(data / "anti_west_summary.json") or {}
        for i, c in enumerate((view.get("campaigns") or view.get("top_campaigns") or [])[:40]):
            if isinstance(c, dict):
                rows.append(_row(f"pr-{i}", str(c.get("campaign", c.get("name", "campaign")))[:80], str(c.get("post_count", "")), json.dumps(c, default=str)[:2000]))

    elif kind == "clusters":
        import csv

        path = data / "timezone_clusters.csv"
        if path.is_file():
            with path.open(encoding="utf-8", newline="") as f:
                for i, r in enumerate(csv.DictReader(f)):
                    if i >= 80:
                        break
                    rows.append(_row(f"cl-{i}", r.get("username", "user"), r.get("classification", ""), json.dumps(r)[:2000]))
        metrics = {"accounts": str(len(rows))}

    elif kind in {"shadowfleet", "fleet"}:
        snap = _json_load(data / "shadow_fleet" / "vessels_live.json") or _json_load(data / "shadow_fleet" / "vessels_seed.json") or {}
        vessels = snap if isinstance(snap, list) else snap.get("vessels") or []
        for i, v in enumerate(vessels[:50]):
            if isinstance(v, dict):
                rows.append(_row(f"sf-{i}", str(v.get("name", "vessel")), str(v.get("flag", "")), json.dumps(v, default=str)[:2000]))
                if v.get("lat") is not None and v.get("lon") is not None:
                    map_markers.append({"lat": v.get("lat"), "lon": v.get("lon"), "label": v.get("name")})

    if not rows:
        rows = [_row(f"{kind}-cached", kind.replace("_", " ").title(), "No cached data", "Run a scan on desktop or Mac with full Python stack.")]
    return {"ok": True, "rows": rows, "metrics": metrics, "summary": summary, "map_markers": map_markers}


def _snapshot_theatre(root: Path) -> dict[str, Any]:
    try:
        from src.nato_theatre_scan import compile_theatre_view

        view = compile_theatre_view("ALL", prefer_live=False) or compile_theatre_view("FR", prefer_live=False) or {}
    except Exception:
        return _json_fallback_section("theatre", root)
    campaigns = view.get("campaigns") or []
    rows = []
    for i, c in enumerate(campaigns[:50]):
        rows.append(
            _row(
                f"th-{i}",
                str(c.get("title", c.get("campaign_id", "campaign")))[:80],
                f"origin={c.get('origin_nation', c.get('origin', '—'))} score={c.get('score', '—')}",
                json.dumps(c, default=str)[:3000],
            )
        )
    actors = view.get("political_actors") or view.get("actors") or []
    for i, a in enumerate(actors[:30]):
        rows.append(
            _row(
                f"actor-{i}",
                str(a.get("name", a.get("actor", "actor"))),
                f"tier={a.get('collusion_tier', '—')} archetype={a.get('colluder_archetype', '—')}",
                json.dumps(a, default=str)[:2500],
                handle=str(a.get("handle", a.get("username", a.get("id", "")))),
                badge="dossier",
            )
        )
    markers = view.get("map_markers") or []
    summary = view.get("summary") or view.get("plain_english") or {}
    if isinstance(summary, dict):
        summary_text = summary.get("headline") or json.dumps(summary)[:500]
    else:
        summary_text = str(summary)
    metrics = {
        "campaigns": str(len(campaigns)),
        "actors": str(len(actors)),
        "country": str(view.get("country_label", view.get("country", "ALL"))),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "map_markers": markers,
        "summary": summary_text or "NATO/EU theatre — colluder archetype + narrative parrot detection.",
    }


def _snapshot_clusters(root: Path) -> dict[str, Any]:
    try:
        from src.config_loader import DATA_DIR
        from src.pipeline_data import load_posts_dataframe
        import pandas as pd

        clusters_path = DATA_DIR / "timezone_clusters.csv"
        if not clusters_path.is_file():
            return {
                "ok": True,
                "rows": [_row("cl-0", "Clusters", "No cluster data", "Run pipeline with clustering enabled")],
                "metrics": {"tweets": "0", "accounts": "0", "bots": "0", "bot_pct": "0%"},
                "summary": "Bot vs human posting-time classification.",
            }
        clustered = pd.read_csv(clusters_path)
        df = load_posts_dataframe()
        n_users = int(clustered["username"].nunique()) if "username" in clustered.columns else len(clustered)
        n_bots = int((clustered["classification"] == "bot").sum()) if "classification" in clustered.columns else 0
        bot_pct = (100 * n_bots / n_users) if n_users else 0.0
        rows = []
        show = clustered.head(80)
        for i, (_, r) in enumerate(show.iterrows()):
            rows.append(
                _row(
                    f"cl-{i}",
                    str(r.get("username", "user")),
                    f"{r.get('classification', '—')} tz={r.get('timezone_offset', r.get('cluster', '—'))}",
                    r.to_json()[:2000],
                )
            )
        metrics = {
            "tweets": str(len(df)),
            "accounts": str(n_users),
            "bots": str(n_bots),
            "bot_pct": f"{bot_pct:.1f}%",
        }
        return {"ok": True, "rows": rows, "metrics": metrics, "summary": f"{n_users} accounts, {bot_pct:.1f}% bots."}
    except Exception:
        return _json_fallback_section("clusters", root)


def _snapshot_shadowfleet(root: Path, subtab: str = "fleet") -> dict[str, Any]:
    from src.shadow_fleet_tracker import load_vessel_snapshot

    snap = load_vessel_snapshot() or {}
    vessels = snap.get("vessels") or []
    rows = []
    for i, v in enumerate(vessels[:60]):
        rows.append(
            _row(
                f"sf-{i}",
                str(v.get("name", v.get("mmsi", "vessel"))),
                f"flag={v.get('flag', '—')} corridor={v.get('corridor', '—')}",
                json.dumps(v, default=str)[:2500],
                lat=v.get("lat"),
                lon=v.get("lon"),
            )
        )
    markers = [
        {"lat": v.get("lat"), "lon": v.get("lon"), "label": v.get("name"), "kind": "vessel"}
        for v in vessels
        if v.get("lat") is not None and v.get("lon") is not None
    ]
    if subtab == "components":
        comp_path = Path(os.environ.get("DISK_DATA_ROOT", ".")) / "data" / "western_components" / "latest.json"
        comp = _json_load(comp_path) or {}
        rows = []
        for i, item in enumerate((comp.get("items") or comp.get("exports") or [])[:50]):
            rows.append(
                _row(
                    f"wc-{i}",
                    str(item.get("component", item.get("name", "component"))),
                    str(item.get("destination", item.get("country", "")))[:100],
                    json.dumps(item, default=str)[:2500],
                )
            )
        return {
            "ok": True,
            "rows": rows,
            "metrics": {"components": str(len(rows))},
            "summary": "Western dual-use export diversion tracking.",
        }
    return {
        "ok": True,
        "rows": rows,
        "metrics": {"vessels": str(len(vessels)), "events": str(snap.get("event_count", 0))},
        "map_markers": markers,
        "summary": "Shadow fleet vessels and corridor tracking.",
    }


def _snapshot_hybrid(root: Path) -> dict[str, Any]:
    from src.config_loader import DATA_DIR

    latest = _json_load(DATA_DIR / "hybrid_warfare" / "latest.json") or {}
    catalog = latest.get("catalog") or latest.get("attacks") or []
    active = latest.get("active_operations") or latest.get("operations") or []
    rows = []
    for i, a in enumerate(catalog[:40]):
        rows.append(
            _row(
                f"hw-c-{i}",
                str(a.get("attack_type", a.get("type", "attack"))),
                str(a.get("description", ""))[:120],
                json.dumps(a, default=str)[:2500],
            )
        )
    for i, op in enumerate(active[:30]):
        rows.append(
            _row(
                f"hw-a-{i}",
                str(op.get("title", op.get("operation", "operation"))),
                f"level={op.get('task_ladder_level', op.get('level', '—'))}",
                json.dumps(op, default=str)[:2500],
            )
        )
    if not rows:
        rows = [_row("hw-0", "Hybrid warfare", "No scan yet", "Run hybrid scan (demo works offline)")]
    metrics = {
        "catalog": str(len(catalog)),
        "active": str(len(active)),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "summary": "Russian hybrid attacks across NATO — catalog + active operations.",
    }


def _snapshot_reports(root: Path) -> dict[str, Any]:
    from src.config_loader import REPORTS_DIR, CHARTS_DIR

    rows = []
    if REPORTS_DIR.is_dir():
        for i, p in enumerate(sorted(REPORTS_DIR.glob("*.md"))[:30]):
            rows.append(_row(f"rep-{i}", p.name, "markdown report", p.read_text(encoding="utf-8", errors="replace")[:4000]))
        for i, p in enumerate(sorted(REPORTS_DIR.glob("*.pdf"))[:20]):
            rows.append(_row(f"pdf-{i}", p.name, "PDF export", str(p)))
    charts = []
    if CHARTS_DIR.is_dir():
        for p in sorted(CHARTS_DIR.glob("*.png"))[:40]:
            charts.append({"path": str(p.name), "title": p.stem.replace("_", " ").title()})
    return {
        "ok": True,
        "rows": rows or [_row("rep-0", "Reports", "No exports yet", "Run pipeline with report stage enabled")],
        "metrics": {"reports": str(len(rows)), "charts": str(len(charts))},
        "charts": charts,
        "summary": "Period reports with Markdown/PDF export.",
    }


def _snapshot_tension(root: Path) -> dict[str, Any]:
    from src.tension_points import load_tension_view

    view = load_tension_view() or {}
    grievances = view.get("grievances") or []
    rows = []
    for i, g in enumerate(grievances[:50]):
        rows.append(
            _row(
                f"ten-{i}",
                str(g.get("theme", g.get("category", "grievance"))),
                f"posts={g.get('post_count', g.get('count', '—'))}",
                json.dumps(g, default=str)[:2500],
            )
        )
    markers = view.get("map_markers") or []
    metrics = {
        "grievances": str(len(grievances)),
        "channels": str(len(view.get("channels") or [])),
        "posts": str(view.get("post_count", 0)),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "map_markers": markers,
        "summary": "Russian domestic grievances (state media excluded on this tab).",
    }


def _snapshot_units(root: Path) -> dict[str, Any]:
    from src.config_loader import DATA_DIR

    latest = _json_load(DATA_DIR / "units_intel" / "latest.json") or {}
    posts = latest.get("posts") or []
    rows = []
    for i, p in enumerate(posts[:50]):
        rows.append(
            _row(
                f"un-{i}",
                str(p.get("channel", p.get("source", "telegram")))[:60],
                str(p.get("summary", p.get("text", "")))[:120],
                json.dumps(p, default=str)[:2500],
            )
        )
    markers = latest.get("map_markers") or []
    metrics = {
        "posts": str(len(posts)),
        "units": str(len(latest.get("units") or [])),
        "regions": str(len(latest.get("regions") or [])),
    }
    return {
        "ok": True,
        "rows": rows,
        "metrics": metrics,
        "map_markers": markers,
        "summary": "Conscription / unit movement intel from non-state Telegram.",
    }


def _snapshot_help(root: Path) -> dict[str, Any]:
    try:
        from src.app_help import HELP_TEXT

        text = HELP_TEXT
    except Exception:
        text = "D.I.S.K Help — embedded runtime help unavailable."
    sections = [s.strip() for s in text.split("\n## ") if s.strip()]
    rows = []
    for i, sec in enumerate(sections[:40]):
        first_line = sec.split("\n", 1)[0].strip("# ")
        rows.append(_row(f"help-{i}", first_line[:80], "help section", sec[:8000]))
    return {"ok": True, "rows": rows, "summary": text[:12000], "metrics": {"sections": str(len(rows))}}


def _snapshot_settings(root: Path) -> dict[str, Any]:
    from src.config_loader import APP_VERSION

    seed = _master_seed_summary(root)
    try:
        from src.api_settings import credential_statuses

        apis = credential_statuses()
    except Exception:
        apis = []
    rows = [
        _row("ver", "App version", APP_VERSION, ""),
        _row("seed", "Master seed", seed.get("app_version", "—"), json.dumps(seed, default=str)),
    ]
    for i, item in enumerate(apis[:20]):
        if isinstance(item, dict):
            rows.append(
                _row(
                    f"api-{i}",
                    str(item.get("label", item.get("name", "credential"))),
                    "configured" if item.get("configured") else "not set",
                    str(item.get("env_var", "")),
                )
            )
    return {
        "ok": True,
        "rows": rows,
        "metrics": {
            "version": APP_VERSION,
            "master_seed": seed.get("app_version", "—"),
            "seed_files": str(seed.get("file_count", 0)),
        },
        "summary": "API keys and AI accelerator preferences.",
    }


_SECTIONS: dict[str, Any] = {
    "pipeline": lambda r: _snapshot_pipeline(r),
    "security": lambda r: _snapshot_security(r),
    "algorithm": lambda r: _snapshot_algorithm(r),
    "election": lambda r: _snapshot_election(r),
    "propaganda": lambda r: _snapshot_propaganda(r),
    "ai_feed": lambda r: _snapshot_ai_feed(r),
    "theatre": lambda r: _snapshot_theatre(r),
    "clusters": lambda r: _snapshot_clusters(r),
    "shadowfleet": lambda r: _snapshot_shadowfleet(r, "fleet"),
    "western_components": lambda r: _snapshot_shadowfleet(r, "components"),
    "hybrid": lambda r: _snapshot_hybrid(r),
    "reports": lambda r: _snapshot_reports(r),
    "tension": lambda r: _snapshot_tension(r),
    "units": lambda r: _snapshot_units(r),
    "help": lambda r: _snapshot_help(r),
    "settings": lambda r: _snapshot_settings(r),
    # legacy aliases
    "live": lambda r: _snapshot_theatre(r),
    "map": lambda r: _snapshot_theatre(r),
    "fleet": lambda r: _snapshot_shadowfleet(r, "fleet"),
    "fimi": lambda r: _snapshot_ai_feed(r),
    "activity": lambda r: {"ok": True, "rows": [], "summary": "Activity log is maintained in the Mac shell."},
}


def section_snapshot(kind: str, subtab: str = "") -> dict[str, Any]:
    if not _ready or _runtime_root is None:
        cfg = configure(os.environ.get("DISK_DATA_ROOT", ""))
        if not cfg.get("ok"):
            return {"ok": False, "error": cfg.get("error"), "rows": []}
    assert _runtime_root is not None
    key = subtab or kind
    handler = _SECTIONS.get(key) or _SECTIONS.get(kind)
    if not handler:
        return {"ok": False, "error": f"unknown section: {kind}", "rows": []}
    try:
        out = handler(_runtime_root)
        out.setdefault("ok", True)
        out.setdefault("rows", [])
        out["section"] = kind
        if not out.get("charts"):
            out["charts"] = _chart_gallery(_runtime_root)
        return out
    except Exception as exc:
        fb = _json_fallback_section(key if key in _SECTIONS else kind, _runtime_root)
        if fb.get("rows"):
            fb["section"] = kind
            fb["warning"] = str(exc)
            return fb
        return {"ok": False, "error": str(exc), "trace": traceback.format_exc(), "rows": []}


def run_specialist(kind: str, demo: str = "true") -> dict[str, Any]:
    if not _ready:
        cfg = configure(os.environ.get("DISK_DATA_ROOT", ""))
        if not cfg.get("ok"):
            return cfg
    demo_flag = demo.lower() in {"1", "true", "yes"}
    try:
        if kind in {"theatre", "live"}:
            from src.nato_theatre_scan import run_live_theatre_scan

            result = run_live_theatre_scan("FR", demo=demo_flag)
        elif kind == "election":
            from src.election_manipulation_intel import run_election_manipulation_scan

            result = run_election_manipulation_scan("ALL", demo=demo_flag, teach=False)
        elif kind == "hybrid":
            from src.hybrid_warfare_intel import run_hybrid_warfare_scan

            result = run_hybrid_warfare_scan(demo=demo_flag, teach=False)
        elif kind == "tension":
            from src.tension_points import run_tension_scan

            result = run_tension_scan(demo=demo_flag)
        elif kind == "units":
            from src.units_intel import run_units_scan

            result = run_units_scan(demo=demo_flag)
        elif kind in {"shadowfleet", "fleet"}:
            from src.shadow_fleet_service import run_shadowfleet_scan

            result = run_shadowfleet_scan(demo=demo_flag)
        elif kind == "algorithm":
            from src.algorithm_probe import run_algorithm_probe

            result = run_algorithm_probe(demo=demo_flag)
        elif kind == "clusters":
            from src.timezone_cluster import run_clustering_from_archive

            result = run_clustering_from_archive()
        elif kind == "propaganda":
            from src.anti_west_analysis import run_anti_west_analysis

            result = run_anti_west_analysis(demo=demo_flag)
        elif kind in {"ai_feed", "fimi"}:
            from src.disinfo_ai.detector import run_disinfo_ai_analysis

            result = run_disinfo_ai_analysis(demo=demo_flag)
        else:
            return {"ok": False, "error": f"no specialist for {kind}"}
        return {"ok": True, "result": result, "section": kind}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "trace": traceback.format_exc(), "section": kind}


def preset_list() -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.pipeline_presets import get_preset, preset_names

        presets = []
        for name in preset_names():
            p = get_preset(name)
            presets.append({"name": name, "description": p.get("description", ""), "opts": p.get("opts", {})})
        return {"ok": True, "presets": presets, "default": get_preset().get("name", "standard")}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "presets": []}


def help_text() -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    return section_snapshot("help")


def run_pipeline(preset: str, skip_scrape: str = "true", demo: str = "false") -> dict[str, Any]:
    if not _ready:
        cfg = configure(os.environ.get("DISK_DATA_ROOT", ""))
        if not cfg.get("ok"):
            return cfg
    try:
        from src.pipeline_presets import run_smart_pipeline

        result = run_smart_pipeline(
            preset,
            demo=demo.lower() in {"1", "true", "yes"},
            skip_scrape=skip_scrape.lower() in {"1", "true", "yes"},
            refresh_mirrors=False,
        )
        return {"ok": True, "result": result, "preset": preset}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "trace": traceback.format_exc(), "preset": preset}


def run_watch_cycle(cycle: str = "1") -> dict[str, Any]:
    if not _ready:
        cfg = configure(os.environ.get("DISK_DATA_ROOT", ""))
        if not cfg.get("ok"):
            return cfg
    try:
        from src.pipeline_presets import run_watch_cycle as _watch

        result = _watch(cycle=int(cycle or "1"))
        return {"ok": True, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "trace": traceback.format_exc()}


def merge_seed() -> dict[str, Any]:
    if not _ready or _runtime_root is None:
        cfg = configure(os.environ.get("DISK_DATA_ROOT", ""))
        if not cfg.get("ok"):
            return cfg
    try:
        from src.data_snapshot import merge_seed_into_local
        from src.config_loader import DATA_DIR

        seed = (_runtime_root or Path(".")) / "data" / "master_seed"
        stats = merge_seed_into_local(seed_dir=seed, local_data=DATA_DIR)
        return {"ok": "error" not in stats, **stats}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "trace": traceback.format_exc()}


def load_dossier(handle: str) -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    handle = (handle or "").strip().lstrip("@")
    if not handle:
        return {"ok": False, "error": "handle required"}
    try:
        from src.config_loader import DATA_DIR
        from src.financial_records import load_financial_records

        financial = load_financial_records(handle)
    except Exception:
        financial = _json_load((_runtime_root or Path(".")) / "data" / "financial_records" / f"{handle}.json") or []
        if isinstance(financial, dict):
            financial = financial.get("records") or []

    evidence: list[dict[str, Any]] = []
    for base in (
        Path(os.environ.get("DISK_SUPPORT_DIR", "")) / "data",
        (_runtime_root or Path(".")) / "data",
        (_runtime_root or Path(".")) / "data" / "master_seed",
    ):
        ev_path = base / "dossier_evidence" / f"{handle}.jsonl"
        if ev_path.is_file():
            try:
                for line in ev_path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        evidence.append(json.loads(line))
            except (OSError, json.JSONDecodeError):
                pass
            break

    fin_probe = _json_load(Path(os.environ.get("DISK_SUPPORT_DIR", ".")) / "data" / "dossier_financial" / f"{handle}.json")
    if not fin_probe:
        fin_probe = _json_load((_runtime_root or Path(".")) / "data" / "dossier_financial" / f"{handle}.json") or {}

    body_parts = [f"# Dossier: @{handle}", ""]
    if financial:
        body_parts.append(f"## Financial records ({len(financial)})")
        for rec in financial[:40]:
            if isinstance(rec, dict):
                body_parts.append(
                    f"- {rec.get('date', '')} {rec.get('source', rec.get('type', ''))}: "
                    f"{rec.get('summary', rec.get('description', rec.get('title', '')))}"
                )
        body_parts.append("")
    if isinstance(fin_probe, dict) and fin_probe:
        body_parts.append("## Financial investigation")
        body_parts.append(json.dumps(fin_probe, default=str, indent=2)[:8000])
        body_parts.append("")
    if evidence:
        body_parts.append(f"## Evidence timeline ({len(evidence)})")
        for ev in evidence[:50]:
            body_parts.append(
                f"- {ev.get('date', ev.get('ts', ''))} {ev.get('platform', ev.get('source', ''))}: "
                f"{ev.get('text', ev.get('summary', ev.get('title', '')))[:300]}"
            )

    return {
        "ok": True,
        "handle": handle,
        "title": f"@{handle}",
        "financial_count": len(financial) if isinstance(financial, list) else 0,
        "evidence_count": len(evidence),
        "body": "\n".join(body_parts),
        "financial": financial[:40] if isinstance(financial, list) else [],
        "evidence": evidence[:50],
    }


def list_credentials() -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.api_settings import credential_statuses

        return {"ok": True, "credentials": credential_statuses()}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "credentials": []}


def save_credential(env_var: str, value: str = "") -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.api_settings import update_env_vars, reload_runtime_modules

        update_env_vars({env_var: value})
        reload_runtime_modules()
        return {"ok": True, "env_var": env_var, "configured": bool(value.strip())}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def accelerator_settings() -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.config_loader import load_yaml

        cfg = load_yaml("accelerator.yaml") or {}
        settings = {str(k): str(v) for k, v in cfg.items()}
        return {"ok": True, "settings": settings}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "settings": {}}


def save_accelerator(key: str, value: str) -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.config_loader import load_yaml, save_yaml

        cfg = load_yaml("accelerator.yaml") or {}
        lowered = value.lower()
        if lowered in {"true", "false"}:
            cfg[key] = lowered == "true"
        else:
            cfg[key] = value
        save_yaml("accelerator.yaml", cfg)
        return {"ok": True, "key": key, "value": value}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def cluster_status() -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.pi_cluster import bridge_status

        return bridge_status()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def cluster_save(
    enabled: str = "false",
    role: str = "coordinator",
    token: str = "",
    coordinator_host: str = "",
) -> dict[str, Any]:
    if not _ready:
        configure(os.environ.get("DISK_DATA_ROOT", ""))
    try:
        from src.pi_cluster import bridge_save

        return bridge_save(enabled, role, token, coordinator_host)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main() -> None:
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "usage: mac_bridge.py <fn> [args...]"}))
        sys.exit(2)
    fn = sys.argv[1]
    args = sys.argv[2:]
    if fn == "configure":
        out = configure(args[0] if args else os.environ.get("DISK_DATA_ROOT", ""))
    elif fn == "run_pipeline":
        if args and not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = run_pipeline(
            args[0] if args else "standard",
            args[1] if len(args) > 1 else "true",
            args[2] if len(args) > 2 else "false",
        )
    elif fn == "section_snapshot":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = section_snapshot(args[0] if args else "pipeline", args[1] if len(args) > 1 else "")
    elif fn == "run_specialist":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = run_specialist(args[0] if args else "theatre", args[1] if len(args) > 1 else "true")
    elif fn == "run_watch_cycle":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = run_watch_cycle(args[0] if args else "1")
    elif fn == "merge_seed":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = merge_seed()
    elif fn == "load_dossier":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = load_dossier(args[0] if args else "")
    elif fn == "list_credentials":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = list_credentials()
    elif fn == "save_credential":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = save_credential(args[0] if args else "", args[1] if len(args) > 1 else "")
    elif fn == "accelerator_settings":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = accelerator_settings()
    elif fn == "save_accelerator":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = save_accelerator(args[0] if args else "", args[1] if len(args) > 1 else "")
    elif fn == "cluster_status":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = cluster_status()
    elif fn == "cluster_save":
        if not _ready:
            configure(os.environ.get("DISK_DATA_ROOT", ""))
        out = cluster_save(
            args[0] if args else "false",
            args[1] if len(args) > 1 else "coordinator",
            args[2] if len(args) > 2 else "",
            args[3] if len(args) > 3 else "",
        )
    elif fn == "preset_list":
        out = preset_list()
    elif fn == "help_text":
        out = help_text()
    else:
        out = {"ok": False, "error": f"unknown function: {fn}"}
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
