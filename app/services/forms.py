"""Locate handover form templates by Snipe-IT company name."""

from __future__ import annotations

import asyncio
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app import config
from app.domain.company_rules import normalize_company
from app.domain.errors import FormPrintFailed, FormTemplateNotFound
from app.domain.form_fill import fill_form
from app.domain.stages import Operation, StageStatus
from app.services import printing
from app.services.handovers import HandoverService


def find_template(forms_dir: Path, company: str | None) -> Path | None:
    """Return the DOCX template whose filename matches the company."""
    normalized = normalize_company(company)
    if not normalized:
        return None
    if not forms_dir.is_dir():
        return None
    for path in sorted(forms_dir.glob("*.docx")):
        if normalize_company(path.stem) == normalized:
            return path
    return None


@dataclass(frozen=True)
class GeneratedForm:
    """A filled Word form and its download metadata."""

    content: bytes
    filename: str
    template: str
    engineer_name: str
    hardware_missing: bool = False


@dataclass(frozen=True)
class PrintedForm:
    """A filled Word form accepted by the server print queue."""

    form: GeneratedForm
    printer: str


class FormService:
    """Generate, print and record the handover form operation."""

    def __init__(self, session: AsyncSession, *, forms_dir: Path | str):
        self._session = session
        self._core = HandoverService(session)
        self._forms_dir = Path(forms_dir)

    async def _build(
        self,
        handover_id,
        *,
        actor: str,
        fallback_engineer_name: str = "",
    ) -> tuple[Path, GeneratedForm]:
        """Fill the company template without recording the operation."""
        handover = await self._core.get(handover_id, with_details=True)
        company = handover.device_company
        template = find_template(self._forms_dir, company)
        if template is None:
            reason = f"No form template for {company or 'unknown company'}"
            await self._core.record_operation(
                handover_id,
                Operation.REPORT_PRINTED,
                status=StageStatus.FAILED,
                reason=reason,
                detail={},
                actor=actor,
                input_checks=False,
            )
            await self._session.commit()
            raise FormTemplateNotFound(reason)

        engineer_name = handover.engineer_name or fallback_engineer_name
        latest_report = await self._core.latest_agent_report(handover_id)
        report = latest_report.payload if latest_report else {}
        manufacturer = str(report.get("manufacturer") or "").strip()
        model = str(report.get("model") or handover.device_model or "").strip()
        if manufacturer and not model.casefold().startswith(manufacturer.casefold()):
            model = f"{manufacturer} {model}".strip()
        processor = str(report.get("cpu") or "").strip()
        if processor and report.get("cpu_cores"):
            processor += f" ({report['cpu_cores']} cores)"
        ram = f"{round(float(report['ram_gb']))} GB" if report.get("ram_gb") is not None else ""
        disks = []
        for disk in report.get("disks") or []:
            if disk.get("size_gb") is not None:
                disks.append(f"{round(float(disk['size_gb']))} GB {disk.get('type') or ''}".strip())
        hardware = {
            "processor": processor, "ram": ram, "disk": " + ".join(disks),
            "model": model, "serial": handover.device_serial,
        }
        technician_code = (handover.engineer_email or "").partition("@")[0]
        content = fill_form(
            template.read_bytes(),
            engineer=engineer_name,
            hardware=hardware,
            technician=engineer_name,
            technician_code=technician_code,
            date=datetime.now().strftime("%d / %m / %Y"),
        )
        filename = f"{company or 'handover'}-{handover.device_serial}.docx"
        return template, GeneratedForm(
            content=content,
            filename=filename,
            template=template.stem,
            engineer_name=engineer_name,
            hardware_missing=latest_report is None,
        )

    async def generate(
        self,
        handover_id,
        *,
        actor: str,
        fallback_engineer_name: str = "",
    ) -> GeneratedForm:
        template, form = await self._build(
            handover_id, actor=actor, fallback_engineer_name=fallback_engineer_name
        )
        await self._core.record_operation(
            handover_id,
            Operation.REPORT_PRINTED,
            status=StageStatus.PASSED,
            reason=None,
            detail={"template": template.stem, "engineer": form.engineer_name},
            actor=actor,
            input_checks=False,
        )
        return form

    async def print_form(
        self,
        handover_id,
        *,
        actor: str,
        fallback_engineer_name: str = "",
        printer: str | None = None,
    ) -> PrintedForm:
        """Send the filled form to the fixed server printer."""
        template, form = await self._build(
            handover_id, actor=actor, fallback_engineer_name=fallback_engineer_name
        )
        target = (printer or config.PRINT_PRINTER or "").strip()
        path = self._write_temp_docx(handover_id, form.content)
        try:
            await asyncio.to_thread(printing.print_docx, path, target)
        except printing.PrintingError as exc:
            reason = str(exc)
            await self._core.record_operation(
                handover_id,
                Operation.REPORT_PRINTED,
                status=StageStatus.FAILED,
                reason=reason,
                detail={"printer": target or None},
                actor=actor,
                input_checks=False,
            )
            await self._session.commit()
            raise FormPrintFailed(reason) from exc
        finally:
            self._remove(path)

        await self._core.record_operation(
            handover_id,
            Operation.REPORT_PRINTED,
            status=StageStatus.PASSED,
            reason=None,
            detail={
                "template": template.stem,
                "engineer": form.engineer_name,
                "printer": target,
            },
            actor=actor,
            input_checks=False,
        )
        return PrintedForm(form=form, printer=target)

    def _write_temp_docx(self, handover_id, content: bytes) -> Path:
        directory = Path(config.PRINT_OUTPUT_DIR)
        directory.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            prefix=f"handover-{handover_id}-",
            suffix=".docx",
            dir=directory,
            delete=False,
        )
        try:
            handle.write(content)
        finally:
            handle.close()
        return Path(handle.name)

    @staticmethod
    def _remove(path: Path | None) -> None:
        if path is None:
            return
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
