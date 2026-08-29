from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from studio import ai_bridge, build_service, projects
from studio.ai_attachments import attachment_catalog_for_api, save_upload_bytes
from studio.config import SETTINGS
from studio.licensing import (
    ActivateRequest,
    CheckoutRequest,
    LicenseError,
    PREMIUM_FEATURES,
    SubscriptionStatusResponse,
    activate_license,
    create_checkout,
    require_premium,
    resolve_entitlement,
)
from studio.ai_config import AISettings, load_ai_settings, save_ai_settings_to_env
from studio.ai_connect_flow import (
    connect_catalog,
    finish_cursor_login,
    start_provider_login,
    validate_and_complete,
)
from studio.ai_oauth import poll_browser_login
from studio.assistant_connect import assistant_prompt, connect_manifest
from studio.setup_wizard import run_all_pending as wizard_run_all
from studio.setup_wizard import setup_status as wizard_status
from studio.toolchain_health import health_report, registry, repair_toolchain, run_recipe
from studio.toolchain_recipes import save_experiment_recipe
from studio import compliance
from studio.licensing.store import TRIAL_DAYS
from studio.models import (
    BuildRequest,
    ChatRequest,
    GuiSaveRequest,
    ProjectCreate,
    StatusResponse,
)

router = APIRouter()


def _dotnet_status() -> tuple[bool, str]:
    exe = SETTINGS.dotnet_root / "dotnet"
    if exe.is_file():
        return True, str(exe)
    which = shutil.which("dotnet")
    if which:
        return True, which
    return False, "Install .NET 8 SDK (Build → Install .NET SDK)"


@router.get("/status", response_model=StatusResponse)
async def status() -> StatusResponse:
    ready, msg = _dotnet_status()
    ent = await resolve_entitlement()
    disk = SETTINGS.disk_root
    ai = load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
    )
    return StatusResponse(
        ok=True,
        cursor_configured=ai_bridge.cursor_configured(),
        ai_configured=ai.configured(),
        ai_provider=ai.provider.value,
        projects_dir=str(SETTINGS.projects_dir),
        model=SETTINGS.default_model,
        default_rid=SETTINGS.default_rid,
        dotnet_ready=ready,
        dotnet_message=msg,
        disk_root=str(disk) if disk else "",
        subscription_active=ent.allows_premium(),
        subscription_tier=ent.tier.value,
        subscription_message=ent.message,
        checkout_available=True,
    )


@router.get("/subscription", response_model=SubscriptionStatusResponse)
async def subscription_status() -> SubscriptionStatusResponse:
    ent = await resolve_entitlement()
    return SubscriptionStatusResponse(
        entitlement=ent,
        trial_days=TRIAL_DAYS,
        premium_features=PREMIUM_FEATURES,
    )


@router.post("/subscription/checkout")
async def subscription_checkout(req: CheckoutRequest) -> dict:
    return await create_checkout(req)


@router.post("/subscription/activate")
async def subscription_activate(req: ActivateRequest) -> dict:
    try:
        ent = await activate_license(req)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return ent.model_dump()


@router.get("/assistant/connect")
async def assistant_connect() -> dict:
    ai = load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
    )
    return connect_manifest(ai)


@router.get("/assistant/prompt")
async def assistant_prompt_text() -> dict:
    ai = load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
    )
    return {"prompt": assistant_prompt(ai)}


@router.get("/ai/settings")
async def get_ai_settings() -> dict:
    ai = load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
    )
    return {
        "provider": ai.provider.value,
        "provider_label": ai.provider_label(),
        "api_key_set": bool(ai.api_key),
        "base_url": ai.base_url,
        "model": ai.model,
        "configured": ai.configured(),
    }


@router.post("/ai/settings")
async def set_ai_settings(body: dict) -> dict:
    current = load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
    )
    from studio.ai_config import AIProvider

    provider = AIProvider(body.get("provider", current.provider.value))
    updated = AISettings(
        provider=provider,
        api_key=str(body.get("api_key", current.api_key)),
        base_url=str(body.get("base_url", current.base_url)),
        model=str(body.get("model", current.model)),
        host=current.host,
        port=current.port,
        projects_dir=current.projects_dir,
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
    )
    save_ai_settings_to_env(updated)
    return {"ok": True, "configured": updated.configured(), "provider": updated.provider.value}


@router.get("/ai/connect/catalog")
async def ai_connect_catalog_route() -> dict:
    ai = load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
    )
    return connect_catalog(ai)


@router.post("/ai/connect/complete")
async def ai_connect_complete_route(body: dict) -> dict:
    result = await validate_and_complete(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
        provider=str(body.get("provider", "")),
        api_key=str(body.get("api_key", "")),
        base_url=str(body.get("base_url", "")),
        model=str(body.get("model", "")),
    )
    if result.get("status") != "ok":
        raise HTTPException(400, str(result.get("output") or "Connect failed"))
    return result


@router.post("/ai/connect/start")
async def ai_connect_start_route(body: dict) -> dict:
    result = await start_provider_login(str(body.get("provider", "")))
    if result.get("status") == "error":
        raise HTTPException(400, str(result.get("output") or "Could not start sign-in"))
    return result


@router.get("/ai/connect/poll")
async def ai_connect_poll_route(session_id: str) -> dict:
    return await poll_browser_login(session_id)


@router.post("/ai/connect/cursor/complete")
async def ai_connect_cursor_complete_route(body: dict) -> dict:
    result = await finish_cursor_login(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model=SETTINGS.default_model,
        session_id=str(body.get("session_id", "")),
    )
    if result.get("status") != "ok":
        raise HTTPException(400, str(result.get("output") or "Cursor sign-in not finished"))
    return result


@router.get("/setup/status")
async def setup_status_route() -> dict:
    return wizard_status()


@router.post("/setup/run")
async def setup_run_route() -> dict:
    return await asyncio.to_thread(wizard_run_all)


class ToolchainRepairBody(BaseModel):
    recipe_ids: list[str] | None = None
    include_warnings: bool = False


class ToolchainExperimentBody(BaseModel):
    name: str = Field(min_length=2, max_length=50, pattern=r"^[a-z][a-z0-9_-]+$")
    script: str = Field(min_length=1, max_length=40000)
    description: str = ""


@router.get("/toolchain/health")
async def toolchain_health_route() -> dict:
    return health_report()


@router.post("/toolchain/repair")
async def toolchain_repair_route(body: ToolchainRepairBody | None = None) -> dict:
    req = body or ToolchainRepairBody()
    return await asyncio.to_thread(
        repair_toolchain,
        recipe_ids=req.recipe_ids,
        include_warnings=req.include_warnings,
    )


@router.get("/toolchain/recipes")
async def toolchain_recipes_route() -> dict:
    from studio.toolchain_recipes import list_recipe_manifest

    return {"recipes": list_recipe_manifest(registry())}


@router.post("/toolchain/recipes/{recipe_id}/run")
async def toolchain_recipe_run_route(recipe_id: str) -> dict:
    return await asyncio.to_thread(lambda: run_recipe(registry(), recipe_id))


@router.post("/toolchain/experiments")
async def toolchain_experiment_route(body: ToolchainExperimentBody) -> dict:
    return save_experiment_recipe(
        name=body.name,
        script=body.script,
        description=body.description,
    )


class ComplianceProposalBody(BaseModel):
    title: str = Field(min_length=4, max_length=120)
    trigger: str = Field(min_length=10, max_length=2000)
    legal_basis: str = Field(min_length=10, max_length=4000)
    description: str = Field(min_length=10, max_length=8000)
    steps: list[str] = Field(min_length=1, max_length=20)
    recipe_script: str | None = Field(default=None, max_length=40000)
    author: str = "ai"


@router.get("/compliance/catalog")
async def compliance_catalog_route() -> dict:
    return compliance.catalog()


@router.get("/compliance/status")
async def compliance_status_route() -> dict:
    return compliance.status()


@router.post("/compliance/adapt")
async def compliance_adapt_route(body: dict) -> dict:
    strategy_id = str(body.get("strategy_id", "")).strip()
    if not strategy_id:
        return await asyncio.to_thread(compliance.auto_adapt)
    return await asyncio.to_thread(compliance.adapt, strategy_id)


@router.get("/compliance/proposals")
async def compliance_proposals_route() -> dict:
    from studio.compliance_core import list_proposals

    return {"proposals": list_proposals()}


@router.post("/compliance/proposals")
async def compliance_propose_route(body: ComplianceProposalBody) -> dict:
    from studio.compliance_core import save_proposal

    return save_proposal(
        title=body.title,
        trigger=body.trigger,
        legal_basis=body.legal_basis,
        description=body.description,
        steps=body.steps,
        recipe_script=body.recipe_script,
        author=body.author,
    )


@router.post("/compliance/approve/{proposal_id}")
async def compliance_approve_route(proposal_id: str) -> dict:
    from studio.compliance_core import approve_proposal

    return approve_proposal(proposal_id)


@router.get("/legal")
async def legal_manifest_route() -> dict:
    from studio.legal_info import legal_manifest

    return legal_manifest()


@router.get("/projects")
def list_projects() -> list[dict]:
    return [p.model_dump() for p in projects.list_projects()]


@router.get("/projects/{name}")
def get_project(name: str) -> dict:
    try:
        return projects.get_project(name).model_dump()
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/projects")
async def create_project(req: ProjectCreate) -> dict:
    ent = await resolve_entitlement()
    try:
        require_premium(ent)
    except LicenseError as exc:
        raise HTTPException(402, str(exc)) from exc
    try:
        return projects.create_project(req).model_dump()
    except (FileExistsError, FileNotFoundError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/gui/{name}")
def save_gui(name: str, body: GuiSaveRequest) -> dict:
    from studio.codegen import write_axaml_from_gui

    info = projects.get_project(name)
    dest = Path(info.path)
    (dest / ".wps").mkdir(parents=True, exist_ok=True)
    (dest / ".wps" / "gui.json").write_text(body.screen.model_dump_json(indent=2), encoding="utf-8")
    out = write_axaml_from_gui(dest, body.screen)
    return {"ok": True, "path": str(out)}


@router.post("/toolchain/dotnet/install")
async def install_dotnet() -> dict:
    """Install the pinned .NET SDK into toolchain/dotnet (Pi cross-build support)."""
    script = Path(__file__).resolve().parents[1] / "scripts" / "install-dotnet.sh"
    if not script.is_file():
        raise HTTPException(500, f"Missing {script}")

    def _run() -> dict:
        import subprocess

        proc = subprocess.run(
            ["bash", str(script)],
            capture_output=True,
            text=True,
            check=False,
        )
        ready, msg = _dotnet_status()
        return {
            "ok": proc.returncode == 0 and ready,
            "exit_code": proc.returncode,
            "dotnet_ready": ready,
            "dotnet_message": msg,
            "output": ((proc.stdout or "") + (proc.stderr or ""))[-12000:],
        }

    return await asyncio.to_thread(_run)


@router.post("/build")
async def build(req: BuildRequest) -> dict:
    ent = await resolve_entitlement()
    try:
        require_premium(ent)
    except LicenseError as exc:
        raise HTTPException(402, str(exc)) from exc
    return await asyncio.to_thread(
        build_service.run_build_sync, req.project, req.task, req.rid
    )


@router.get("/chat/attachments")
async def chat_attachments_catalog(project: str | None = None) -> dict:
    cwd = None
    if project:
        try:
            cwd = projects.get_project(project).path
        except FileNotFoundError:
            cwd = None
    return attachment_catalog_for_api(cwd)


@router.post("/chat/attachments")
async def chat_attachments_upload(
    file: UploadFile = File(...),
    project: str | None = None,
) -> dict:
    ent = await resolve_entitlement()
    try:
        require_premium(ent)
    except LicenseError as exc:
        raise HTTPException(402, str(exc)) from exc
    cwd = None
    if project:
        try:
            cwd = projects.get_project(project).path
        except FileNotFoundError:
            cwd = None
    data = await file.read()
    result = save_upload_bytes(
        data=data,
        filename=file.filename or "upload.bin",
        mime=file.content_type,
        project_cwd=cwd,
    )
    if result.get("status") != "ok":
        raise HTTPException(400, str(result.get("output") or "Upload failed"))
    return result


@router.post("/chat")
async def chat(req: ChatRequest) -> StreamingResponse:
    ent = await resolve_entitlement()
    try:
        require_premium(ent)
    except LicenseError as exc:
        async def paywall():
            yield f'data: {{"type":"error","text":"{str(exc).replace(chr(34), chr(39))}","status":"payment_required"}}\n\n'

        return StreamingResponse(paywall(), media_type="text/event-stream")
    cwd = None
    if req.project:
        try:
            cwd = projects.get_project(req.project).path
        except FileNotFoundError:
            cwd = None

    async def events():
        async for ev in ai_bridge.stream_chat(
            req.message, cwd, attachment_ids=req.attachment_ids
        ):
            yield f"data: {ev}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
