from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.reporting import (
    build_operational_report,
    export_report_csv,
    export_report_pdf,
)

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/summary")
async def get_report_summary(scenario_id: int = Query(default=1), db: AsyncSession = Depends(get_db)):
    try:
        return await build_operational_report(db, scenario_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/export/csv")
async def download_report_csv(scenario_id: int = Query(default=1), db: AsyncSession = Depends(get_db)):
    try:
        report = await build_operational_report(db, scenario_id)
        csv_data = export_report_csv(report)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="ihelp_report_scenario_{scenario_id}.csv"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/export/pdf")
async def download_report_pdf(scenario_id: int = Query(default=1), db: AsyncSession = Depends(get_db)):
    try:
        report = await build_operational_report(db, scenario_id)
        pdf_bytes = export_report_pdf(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="ihelp_report_scenario_{scenario_id}.pdf"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
