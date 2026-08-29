from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class WidgetKind(str, Enum):
    column = "StackPanel"
    row = "StackPanelH"
    text = "TextBlock"
    button = "Button"
    image = "Image"
    spacer = "Spacer"
    card = "Border"
    text_field = "TextBox"
    list = "ListView"
    sidebar = "NavigationView"
    toolbar = "CommandBar"


class GuiNode(BaseModel):
    id: str
    kind: WidgetKind
    props: dict[str, Any] = Field(default_factory=dict)
    children: list[GuiNode] = Field(default_factory=list)


class ScreenSpec(BaseModel):
    name: str = "Main"
    root: GuiNode


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    bundle_id: str = Field(
        default="local.piwindows.studio.app",
        pattern=r"^[a-z]+(\.[a-z][a-z0-9_]*)+$",
    )
    template: str = "avalonia-blank"
    app_label: str = "My Windows App"
    product_name: str | None = None


class ProjectInfo(BaseModel):
    name: str
    path: str
    bundle_id: str
    template: str
    app_label: str
    has_gui: bool = False
    product_name: str = ""


class GuiSaveRequest(BaseModel):
    screen: ScreenSpec


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20000)
    project: str | None = None
    attachment_ids: list[str] = Field(default_factory=list, max_length=8)


class BuildRequest(BaseModel):
    project: str
    task: str = "build"  # build | publish
    rid: str = "win-x64"  # win-x64 | win-arm64


class StatusResponse(BaseModel):
    ok: bool
    cursor_configured: bool
    ai_configured: bool = False
    ai_provider: str = "openai"
    projects_dir: str
    model: str
    default_rid: str
    dotnet_ready: bool = False
    dotnet_message: str = ""
    disk_root: str = ""
    subscription_active: bool = False
    subscription_tier: str = "free"
    subscription_message: str = ""
    checkout_available: bool = True
