import base64
import io
import json
import re
from typing import Any
import httpx
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AIConfig,
    DisasterScenario,
    EmergencyLocation,
    EmergencyRequest,
    Personnel,
    SocialMediaReport,
    Vehicle,
    WarehouseInventory,
    WeatherObservation,
)

NEED_KEYWORDS = {
    "water": ["water", "drinking", "purifier", "dehydrated", "thirst", "clean water", "potable", "ors"],
    "food": ["food", "ration", "hungry", "starving", "rice", "biscuit", "meal", "infant formula", "milk"],
    "medicine": ["medicine", "medical", "doctor", "injured", "bleeding", "fever", "insulin", "antibiotic", "first aid", "hospital", "trauma"],
    "shelter": ["shelter", "tent", "blanket", "tarpaulin", "homeless", "roof", "camp", "evacuated"],
    "rescue": ["trapped", "stranded", "boat", "rescue", "submerged", "roof", "evacuate", "missing", "help"],
}

INCIDENT_KEYWORDS = {
    "flood": ["flood", "water", "submerged", "river", "embankment", "breach", "overflow", "inundated", "boat"],
    "fire": ["fire", "smoke", "burning", "flames", "wildfire", "blaze", "explosion"],
    "injury": ["injured", "wound", "bleeding", "casualty", "ambulance", "medical", "fracture", "sick"],
    "building_collapse": ["collapse", "rubble", "debris", "building", "trapped under", "structural", "bridge fell"],
    "road_block": ["blocked", "landslide", "washed away", "bridge", "cut off", "highway", "road closed"],
}


def classify_image_bytes(image_base64: str | None, image_label: str | None) -> tuple[str, float]:
    """Analyze uploaded image bytes via PIL color/texture stats or fallback to label-assisted visual classifier."""
    if image_base64:
        try:
            raw = image_base64.split(",")[-1]
            img_bytes = base64.b64decode(raw)
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB").resize((96, 96))
            pixels = list(img.getdata())
            r_avg = sum(p[0] for p in pixels) / len(pixels)
            g_avg = sum(p[1] for p in pixels) / len(pixels)
            b_avg = sum(p[2] for p in pixels) / len(pixels)

            if r_avg > g_avg * 1.35 and r_avg > b_avg * 1.4:
                return "Fire / Thermal Hazard Detected", 0.86
            if b_avg >= r_avg * 1.05 or (g_avg > 90 and b_avg > 90 and abs(g_avg - b_avg) < 25):
                return "Floodwater / Submersion Detected", 0.88
            if abs(r_avg - g_avg) < 15 and abs(g_avg - b_avg) < 15 and r_avg < 130:
                return "Structural Debris / Road Obstruction", 0.81
            return "Disaster Impact / Crowd Gathering", 0.77
        except Exception:
            pass

    if image_label:
        lbl = image_label.lower()
        if any(k in lbl for k in ["flood", "water", "river", "boat", "submerged"]):
            return "Floodwater / Submersion Detected", 0.91
        if any(k in lbl for k in ["fire", "smoke", "burn"]):
            return "Fire / Smoke Plume Detected", 0.89
        if any(k in lbl for k in ["collapse", "debris", "bridge", "road"]):
            return "Infrastructure Damage / Collapse", 0.85
        if any(k in lbl for k in ["medical", "injury", "clinic", "hospital"]):
            return "Medical Triage / Casualty Scene", 0.84
    return "No Image Attached", 0.0


def extract_nlp_signals(
    text: str,
    author_handle: str,
    locations: list[EmergencyLocation],
    scenario: DisasterScenario | None,
) -> dict[str, Any]:
    lower = text.lower()

    # Needs extraction
    needs = [need for need, kws in NEED_KEYWORDS.items() if any(kw in lower for kw in kws)]
    if not needs:
        needs = ["rescue"]

    # Incident categorization
    scores = {
        cat: sum(1 for kw in kws if kw in lower)
        for cat, kws in INCIDENT_KEYWORDS.items()
    }
    best_cat = max(scores, key=lambda k: scores[k])
    incident_category = best_cat if scores[best_cat] > 0 else "flood"

    # Location matching against scenario locations
    matched_loc = None
    for loc in locations:
        tokens = [t.lower() for t in re.split(r"[\s,/-]+", loc.name) if len(t) > 3]
        if any(tok in lower for tok in tokens):
            matched_loc = loc
            break

    if matched_loc:
        loc_name = matched_loc.name
        lat, lng = matched_loc.lat, matched_loc.lng
    else:
        # Check for named sub-places or assign slight offset from scenario center
        loc_match = re.search(r"(?:near|at|in)\s+([A-Z][a-zA-Z0-9\s]{2,24})", text)
        loc_name = loc_match.group(1).strip() if loc_match else (scenario.region_name if scenario else "Sector Alpha")
        lat = (scenario.center_lat if scenario else 26.18) + (hash(text) % 100 - 50) * 0.002
        lng = (scenario.center_lng if scenario else 91.95) + (hash(author_handle) % 100 - 50) * 0.002

    # Urgency score
    urgent_terms = ["urgent", "critical", "immediately", "dying", "trapped", "sos", "emergency", "children", "hospital", "rising fast"]
    urg_hits = sum(1 for t in urgent_terms if t in lower)
    urgency_score = round(min(0.99, 0.52 + 0.11 * urg_hits + 0.06 * len(needs)), 2)

    # Credibility scoring
    credibility = 0.62
    handle_lower = author_handle.lower()
    if any(tag in handle_lower for tag in ["ndrf", "redcross", "gov", "med", "police", "official", "volunteer", "ngo"]):
        credibility += 0.25
    if matched_loc:
        credibility += 0.08
    if len(text) > 50:
        credibility += 0.05
    if "!!!" in text or "rumor" in lower or "forwarded" in lower:
        credibility -= 0.14
    credibility = round(max(0.2, min(0.98, credibility)), 2)

    return {
        "detected_needs": needs,
        "incident_category": incident_category,
        "extracted_location_name": loc_name,
        "lat": round(lat, 5),
        "lng": round(lng, 5),
        "urgency_score": urgency_score,
        "credibility_score": credibility,
    }


def detect_duplicate_report(new_text: str, existing_reports: list[SocialMediaReport]) -> int | None:
    if not existing_reports:
        return None
    corpus = [r.raw_text for r in existing_reports] + [new_text]
    try:
        vec = TfidfVectorizer(stop_words="english").fit_transform(corpus)
        sims = cosine_similarity(vec[-1], vec[:-1]).flatten()
        best_idx = int(sims.argmax())
        if sims[best_idx] >= 0.58:
            return existing_reports[best_idx].id
    except Exception:
        pass
    return None


async def call_configured_llm(config: AIConfig | None, system_prompt: str, user_prompt: str) -> str | None:
    if not config or config.provider == "local_nlp" or not config.api_key:
        return None
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if config.provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.model_name}:generateContent?key={config.api_key}"
                payload = {
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                    "generationConfig": {"temperature": config.temperature},
                }
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
            elif config.provider == "openai":
                url = "https://api.openai.com/v1/chat/completions"
                headers = {"Authorization": f"Bearer {config.api_key}"}
                payload = {
                    "model": config.model_name,
                    "temperature": config.temperature,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                }
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
    except Exception:
        return None
    return None


async def analyze_and_create_social_report(
    db: AsyncSession,
    scenario_id: int,
    platform: str,
    author_handle: str,
    raw_text: str,
    image_label: str | None = None,
    image_base64: str | None = None,
) -> SocialMediaReport:
    scenario = await db.get(DisasterScenario, scenario_id)
    locations = (
        await db.execute(select(EmergencyLocation).where(EmergencyLocation.scenario_id == scenario_id))
    ).scalars().all()
    existing = (
        await db.execute(select(SocialMediaReport).where(SocialMediaReport.scenario_id == scenario_id))
    ).scalars().all()
    ai_cfg = (await db.execute(select(AIConfig))).scalars().first()

    signals = extract_nlp_signals(raw_text, author_handle, locations, scenario)
    img_class, img_conf = classify_image_bytes(image_base64, image_label)
    dup_id = detect_duplicate_report(raw_text, existing)

    # Optional LLM enrichment if user configured external credentials
    if ai_cfg and ai_cfg.provider != "local_nlp" and ai_cfg.api_key and ai_cfg.auto_classify_social:
        llm_out = await call_configured_llm(
            ai_cfg,
            "Extract JSON with keys: incident_category (flood|fire|injury|building_collapse|road_block|other), detected_needs (list from food,water,medicine,shelter,rescue), urgency_score (0-1).",
            f"Report: {raw_text}",
        )
        if llm_out:
            try:
                match = re.search(r"\{.*\}", llm_out, re.DOTALL)
                if match:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed.get("detected_needs"), list) and parsed["detected_needs"]:
                        signals["detected_needs"] = parsed["detected_needs"]
                    if parsed.get("incident_category"):
                        signals["incident_category"] = parsed["incident_category"]
                    if isinstance(parsed.get("urgency_score"), (int, float)):
                        signals["urgency_score"] = round(float(parsed["urgency_score"]), 2)
            except Exception:
                pass

    verification_status = "verified" if signals["credibility_score"] >= 0.85 and dup_id is None else "unverified"

    report = SocialMediaReport(
        scenario_id=scenario_id,
        platform=platform,
        author_handle=author_handle,
        raw_text=raw_text,
        image_label=image_label,
        image_classification=img_class if img_conf > 0 else None,
        image_confidence=img_conf if img_conf > 0 else None,
        extracted_location_name=signals["extracted_location_name"],
        lat=signals["lat"],
        lng=signals["lng"],
        incident_category=signals["incident_category"],
        detected_needs=signals["detected_needs"],
        urgency_score=signals["urgency_score"],
        credibility_score=signals["credibility_score"],
        duplicate_of_id=dup_id,
        verification_status=verification_status,
        is_simulated=True,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def generate_decision_support(db: AsyncSession, scenario_id: int, question: str) -> dict[str, Any]:
    scenario = await db.get(DisasterScenario, scenario_id)
    if not scenario:
        raise ValueError("Scenario not found")

    reqs = (
        await db.execute(select(EmergencyRequest).where(EmergencyRequest.scenario_id == scenario_id))
    ).scalars().all()
    weather = (
        await db.execute(select(WeatherObservation).where(WeatherObservation.scenario_id == scenario_id))
    ).scalars().all()
    vehicles = (await db.execute(select(Vehicle))).scalars().all()
    personnel = (await db.execute(select(Personnel))).scalars().all()
    inv = (await db.execute(select(WarehouseInventory))).scalars().all()
    ai_cfg = (await db.execute(select(AIConfig))).scalars().first()

    pending_reqs = [r for r in reqs if r.status in ("pending", "delayed")]
    critical_pending = [r for r in pending_reqs if r.urgency == "critical"]
    severe_weather = [w for w in weather if w.flood_risk in ("high", "extreme")]
    avail_vehicles = [v for v in vehicles if v.status == "available"]
    water_air_avail = [v for v in avail_vehicles if v.transport_mode in ("water", "air")]
    avail_staff = [p for p in personnel if p.availability == "available"]
    low_stock = [i for i in inv if i.quantity_available <= i.reorder_threshold]

    context_summary = (
        f"Scenario: {scenario.name} ({scenario.disaster_type}, severity={scenario.severity}, "
        f"affected_pop={scenario.affected_population}). "
        f"Pending/Delayed Requests: {len(pending_reqs)} ({len(critical_pending)} critical). "
        f"Severe Weather Zones: {len(severe_weather)}. "
        f"Available Vehicles: {len(avail_vehicles)} ({len(water_air_avail)} water/air). "
        f"Available Personnel: {len(avail_staff)}. Low-stock warehouse lines: {len(low_stock)}."
    )

    llm_answer = await call_configured_llm(
        ai_cfg,
        "You are iHELP Tactical Disaster Logistics AI Advisor. Give 4 concise, actionable bullet recommendations referencing the operational numbers.",
        f"Context: {context_summary}\nUser Question: {question}",
    )

    recommendations = []
    if critical_pending:
        recommendations.append(
            f"Prioritize {len(critical_pending)} critical pending requests by running OR-Tools 'Max Fulfilment' or 'Fastest' optimization immediately."
        )
    if severe_weather:
        zone_names = ", ".join(w.zone_name for w in severe_weather[:3])
        recommendations.append(
            f"Weather hazard active in {zone_names}: shift heavy road cargo to {len(water_air_avail)} available boat/helicopter assets or enable weather-safe highway bypasses."
        )
    if low_stock:
        recommendations.append(
            f"{len(low_stock)} warehouse inventory items are below reorder threshold — trigger inter-warehouse stock transfers from Guwahati Central Hub."
        )
    if avail_staff:
        recommendations.append(
            f"{len(avail_staff)} responders are currently idle at staging bases — run skill-based personnel auto-allocation for active Search & Rescue and Medical operations."
        )
    if not recommendations:
        recommendations.append("All critical requests are currently in transit or fulfilled; monitor weather telemetry for emerging monsoon surges.")

    return {
        "engine": f"LLM ({ai_cfg.provider}:{ai_cfg.model_name})" if llm_answer else "iHELP Tactical Decision Engine (Local AI)",
        "context_snapshot": context_summary,
        "analysis": llm_answer or " ".join(recommendations),
        "recommendations": recommendations,
    }
