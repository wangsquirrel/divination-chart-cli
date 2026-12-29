"""Build the Core result and its metadata only when that view is requested."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from .views import CORE, VIEW_VERSION, Document, System, inventory, project


class ViewMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: System
    view: Literal["core"]
    view_version: Literal["1.1"]
    source_schema_version: str
    library_version: str
    available_sections: list[str]
    additional_details: list[str]
    saved_to: str | None = None


def core(report: Document, saved_to: str | None = None, replay: Document | None = None) -> Document:
    meta = ViewMeta(**inventory(report), view="core", view_version=VIEW_VERSION, saved_to=saved_to)
    result: Document = {"meta": meta.model_dump(exclude_none=True)}
    if replay is not None:
        result["replay"] = replay
    return result | project(report, CORE[meta.system])
