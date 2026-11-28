"""Evidence document routes: printable report, upload, download and push."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.ext.asyncio import AsyncSession

from app import config
from app.clients.snipeit import SnipeItClient, SnipeItError
from app.dependencies import current_user, get_session, get_snipeit_client
from app.domain.errors import HandoverError
from app.dto.handover import DocumentOut, FormPrintOut, HandoverDetail
from app.routers.http_errors import (
    handover_detail,
    handover_http_error,
    snipeit_http_error,
)
from app.services.documents import DocumentService
from app.services.forms import FormService
from app.services.pdf_render import docx_to_pdf

router = APIRouter(prefix="/api/handovers", tags=["documents"])

_TEMPLATES = Path(__file__).resolve().parents[2] / "templates"
_environment = Environment(
    loader=FileSystemLoader(str(_TEMPLATES)),
    autoescape=select_autoescape(["html"]),
)


def _service(session: AsyncSession) -> DocumentService:
    return DocumentService(
        session,
        documents_dir=config.DOCUMENTS_DIR,
        max_bytes=config.DOCUMENT_MAX_BYTES,
    )


@router.get("/{handover_id}/report", response_class=HTMLResponse)
async def printable_report(
    handover_id: uuid.UUID,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    service = _service(session)
    try:
        data = await service.report_data(handover_id)
    except HandoverError as exc:
        raise handover_http_error(exc) from exc

    template = _environment.get_template("handover_report.html")
    return HTMLResponse(
        template.render(handover=data.handover, payload=data.payload)
    )


@router.get("/{handover_id}/form")
async def download_form(
    handover_id: uuid.UUID,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    format: str = Query(default="docx", pattern="^(docx|pdf)$"),
) -> Response:
    service = FormService(session, forms_dir=config.FORMS_DIR)
    try:
        form = await service.generate(
            handover_id,
            actor=user["email"],
            fallback_engineer_name=user.get("name") or "",
        )
    except HandoverError as exc:
        raise handover_http_error(exc) from exc
    headers = {"X-Form-Hardware": "missing" if form.hardware_missing else "present"}
    if format == "pdf":
        pdf = docx_to_pdf(form.content)
        if pdf is None:
            raise HTTPException(503, "PDF printing is not available on this server")
        return Response(
            content=pdf, media_type="application/pdf",
            headers={**headers, "Content-Disposition": f'inline; filename="{Path(form.filename).stem}.pdf"'},
        )
    return Response(
        content=form.content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={**headers, "Content-Disposition": f'attachment; filename="{form.filename}"'},
    )


@router.post("/{handover_id}/print", response_model=FormPrintOut)
async def print_form(
    handover_id: uuid.UUID,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> FormPrintOut:
    """Send the filled form to the fixed printer configured on the server."""
    service = FormService(session, forms_dir=config.FORMS_DIR)
    try:
        printed = await service.print_form(
            handover_id,
            actor=user["email"],
            fallback_engineer_name=user.get("name") or "",
        )
    except HandoverError as exc:
        raise handover_http_error(exc) from exc
    return FormPrintOut(
        printer=printed.printer,
        filename=printed.form.filename,
        template=printed.form.template,
        hardware_missing=printed.form.hardware_missing,
    )


@router.post("/{handover_id}/document", response_model=DocumentOut)
async def upload_document(
    handover_id: uuid.UUID,
    file: UploadFile = File(...),
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> DocumentOut:
    service = _service(session)
    try:
        document = await service.store(
            handover_id, file, actor=user["email"]
        )
    except HandoverError as exc:
        raise handover_http_error(exc) from exc
    return DocumentOut.model_validate(document)


@router.post("/{handover_id}/signed-paper", response_model=HandoverDetail)
async def upload_signed_paper(
    handover_id: uuid.UUID,
    file: UploadFile = File(...),
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    client: SnipeItClient = Depends(get_snipeit_client),
) -> HandoverDetail:
    service = _service(session)
    try:
        view = await service.store_signed_paper(
            handover_id, file, actor=user["email"], client=client
        )
    except HandoverError as exc:
        raise handover_http_error(exc) from exc
    except SnipeItError as exc:
        raise snipeit_http_error(exc) from exc
    return handover_detail(view)


@router.get("/{handover_id}/document")
async def download_document(
    handover_id: uuid.UUID,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> FileResponse:
    service = _service(session)
    try:
        document = await service.latest(handover_id)
        path = service.file_path(document)
    except HandoverError as exc:
        raise handover_http_error(exc) from exc
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.original_name,
    )


@router.post("/{handover_id}/document/push", response_model=HandoverDetail)
async def push_document(
    handover_id: uuid.UUID,
    user: dict = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    client: SnipeItClient = Depends(get_snipeit_client),
) -> HandoverDetail:
    service = _service(session)
    try:
        view = await service.push(
            handover_id, actor=user["email"], client=client
        )
    except HandoverError as exc:
        raise handover_http_error(exc) from exc
    except SnipeItError as exc:
        raise snipeit_http_error(exc) from exc
    return handover_detail(view)
