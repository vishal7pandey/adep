"""DEXPI 1.3 / Proteus 4.1.1 XML export and import endpoints (ADE-14)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from src.dexpi import parse_dexpi_xml, serialize_to_dexpi_xml

logger = logging.getLogger(__name__)

router = APIRouter(tags=["dexpi"])


class DexpiExportRequest(BaseModel):
    extraction: dict[str, Any] = Field(
        ..., description="Extraction dict (pid-dexpi-digitizer schema or graph shape)"
    )
    drawing: str = ""
    raw: bool = Field(
        default=False,
        description="When true, respond with the XML document itself instead of JSON",
    )


class DexpiParseRequest(BaseModel):
    xml: str = Field(..., description="Proteus/DEXPI PlantModel XML document")


@router.post("/dexpi/export", response_model=None)
def export_dexpi(req: DexpiExportRequest) -> Response | dict[str, Any]:
    """Serialize an extraction to DEXPI 1.3 / Proteus 4.1.1 XML (ADE-14 AC1)."""
    try:
        xml = serialize_to_dexpi_xml(req.extraction, drawing=req.drawing)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    if req.raw:
        return Response(content=xml, media_type="application/xml")
    return {"dexpi_xml": xml}


@router.post("/dexpi/parse")
def parse_dexpi(req: DexpiParseRequest) -> dict[str, Any]:
    """Parse a Proteus/DEXPI PlantModel document into extraction categories."""
    try:
        return parse_dexpi_xml(req.xml)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
