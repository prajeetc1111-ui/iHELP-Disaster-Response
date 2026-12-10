from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    AlertLog,
    EmergencyLocation,
    EmergencyRequest,
    SocialMediaReport,
    SupplyItem,
)
from app.schemas import SocialReportSubmit, SocialVerifyAction
from app.services.nlp_ai import analyze_and_create_social_report
from app.services.optimizer import compute_priority_score

router = APIRouter(prefix="/api/social", tags=["social_media"])


@router.get("")
async def list_social_reports(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(SocialMediaReport).order_by(SocialMediaReport.id.desc())
    if scenario_id:
        stmt = stmt.where(SocialMediaReport.scenario_id == scenario_id)
    reports = (await db.execute(stmt)).scalars().all()

    # Incident aggregation
    agg: dict[str, int] = {}
    needs_agg: dict[str, int] = {}
    for r in reports:
        agg[r.incident_category] = agg.get(r.incident_category, 0) + 1
        for n in (r.detected_needs or []):
            needs_agg[n] = needs_agg.get(n, 0) + 1

    return {
        "disclaimer": "All social media intelligence posts shown or submitted here are simulated operational test feeds for emergency NLP & CV triage, not live external social network streams.",
        "verified": [serialize_report(r) for r in reports if r.verification_status == "verified"],
        "unverified": [serialize_report(r) for r in reports if r.verification_status == "unverified"],
        "dismissed": [serialize_report(r) for r in reports if r.verification_status == "dismissed"],
        "aggregation": {
            "by_category": [{"category": k, "count": v} for k, v in agg.items()],
            "by_need": [{"need": k, "count": v} for k, v in needs_agg.items()],
            "total": len(reports),
            "duplicates_detected": sum(1 for r in reports if r.duplicate_of_id is not None),
        },
    }


def serialize_report(r: SocialMediaReport) -> dict:
    return {
        "id": r.id,
        "scenario_id": r.scenario_id,
        "platform": r.platform,
        "author_handle": r.author_handle,
        "raw_text": r.raw_text,
        "image_label": r.image_label,
        "image_classification": r.image_classification,
        "image_confidence": r.image_confidence,
        "extracted_location_name": r.extracted_location_name,
        "lat": r.lat,
        "lng": r.lng,
        "incident_category": r.incident_category,
        "detected_needs": r.detected_needs or [],
        "urgency_score": r.urgency_score,
        "credibility_score": r.credibility_score,
        "duplicate_of_id": r.duplicate_of_id,
        "verification_status": r.verification_status,
        "linked_request_id": r.linked_request_id,
        "is_simulated": r.is_simulated,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.post("/submit", status_code=201)
async def submit_social_report(payload: SocialReportSubmit, db: AsyncSession = Depends(get_db)):
    report = await analyze_and_create_social_report(
        db=db,
        scenario_id=payload.scenario_id,
        platform=payload.platform,
        author_handle=payload.author_handle,
        raw_text=payload.raw_text,
        image_label=payload.image_label,
        image_base64=payload.image_base64,
    )
    return serialize_report(report)


@router.post("/{report_id}/verify")
async def verify_social_report(report_id: int, payload: SocialVerifyAction, db: AsyncSession = Depends(get_db)):
    report = await db.get(SocialMediaReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.verification_status = payload.verification_status

    created_req_id = None
    if payload.create_emergency_request and payload.verification_status == "verified":
        # Pick matching location or nearest scenario location
        locs = (
            await db.execute(select(EmergencyLocation).where(EmergencyLocation.scenario_id == report.scenario_id))
        ).scalars().all()
        loc = next((l for l in locs if l.id == payload.location_id), None)
        if not loc and locs:
            loc = next((l for l in locs if l.name.lower() in report.extracted_location_name.lower()), locs[0])

        items = (await db.execute(select(SupplyItem))).scalars().all()
        item = next((i for i in items if i.id == payload.item_id), None)
        if not item and items:
            first_need = (report.detected_needs or ["water"])[0]
            item = next((i for i in items if i.category == first_need), items[0])

        if loc and item:
            urg = "critical" if report.urgency_score >= 0.85 else "high"
            req = EmergencyRequest(
                scenario_id=report.scenario_id,
                location_id=loc.id,
                item_id=item.id,
                quantity_requested=payload.quantity_requested,
                urgency=urg,
                deadline_hours=6 if urg == "critical" else 12,
                source="social_media",
                notes=f"Auto-converted from verified social report #{report.id} ({report.author_handle})",
            )
            req.priority_score = compute_priority_score(req, loc)
            db.add(req)
            await db.flush()
            report.linked_request_id = req.id
            created_req_id = req.id
            db.add(
                AlertLog(
                    scenario_id=report.scenario_id,
                    severity="warning",
                    category="social_intel",
                    title=f"Social Report Converted to Demand: {item.name}",
                    message=f"Verified report from {report.extracted_location_name} added {payload.quantity_requested} {item.unit} request.",
                )
            )

    await db.commit()
    return {
        "id": report.id,
        "verification_status": report.verification_status,
        "linked_request_id": created_req_id,
    }
