import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import httpx
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status

from app.config import settings
from app.database import get_collection, get_stand_collection
from app.routers.common import parse_object_id, serialize_mongo_doc
from app.schemas import (
    ApplyScheduleRequest,
    ApplyScheduleResponse,
    CompanyRef,
    RequestStatus,
    ScheduleAssignment,
    ScheduleItem,
    ScheduleItemType,
    ScheduleSuggestionRequest,
    ScheduleSuggestionResponse,
)


router = APIRouter(prefix="/api/organizer/schedule", tags=["Organizer Scheduling"])


def get_organization_events_collection():
    return get_collection("organization_events")


def get_stands_collection():
    return get_stand_collection("stands")


def get_speeches_collection():
    return get_collection("speeches")


def get_workshops_collection():
    return get_collection("workshops")


def get_schedule_suggestions_collection():
    return get_collection("schedule_suggestions")


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def duration_minutes(doc: Dict[str, Any], default: int) -> int:
    explicit = doc.get("duration_minutes")
    if isinstance(explicit, int) and explicit > 0:
        return explicit
    starts_at = doc.get("starts_at")
    ends_at = doc.get("ends_at")
    if starts_at and ends_at:
        return max(5, int((ends_at - starts_at).total_seconds() // 60))
    return default


def company_from_doc(doc: Dict[str, Any], people_key: str) -> Optional[CompanyRef]:
    company = doc.get("company")
    if company and company.get("company_name"):
        return CompanyRef(**company)

    for person in doc.get(people_key, []):
        company_name = person.get("company")
        if company_name:
            return CompanyRef(company_name=company_name, contact_email=person.get("email"))
    return None


def company_from_stand(doc: Dict[str, Any]) -> Optional[CompanyRef]:
    company_name = doc.get("company_name")
    if not company_name:
        return None
    social_media = doc.get("social_media") or {}
    return CompanyRef(
        company_id=doc.get("company_id"),
        company_name=company_name,
        contact_email=doc.get("contact_email"),
        website=social_media.get("website"),
    )


def is_approved(doc: Dict[str, Any]) -> bool:
    return doc.get("request_status") == RequestStatus.APPROVED or doc.get("status") == RequestStatus.APPROVED


def is_accepted_stand(doc: Dict[str, Any], include_without_status: bool) -> bool:
    if is_approved(doc):
        return True
    return include_without_status and not doc.get("request_status") and not doc.get("status")


async def collect_schedulable_items(
    include_stands_without_status: bool,
    organization_events_collection,
    stands_collection,
    speeches_collection,
    workshops_collection,
) -> List[ScheduleItem]:
    items: List[ScheduleItem] = []

    async for doc in organization_events_collection.find({}).sort("starts_at", 1):
        event = serialize_mongo_doc(doc)
        items.append(
            ScheduleItem(
                item_type=ScheduleItemType.ORGANIZATION_EVENT,
                id=event["id"],
                title=event["title"],
                required=True,
                accepted=True,
                location=event.get("location"),
                starts_at=as_utc(event.get("starts_at")),
                ends_at=as_utc(event.get("ends_at")),
                duration_minutes=duration_minutes(event, 60),
                notes=event.get("notes"),
            )
        )

    async for doc in stands_collection.find({}).sort("company_name", 1):
        stand = serialize_mongo_doc(doc)
        if not is_accepted_stand(stand, include_stands_without_status):
            continue
        company = company_from_stand(stand)
        if not company:
            continue
        items.append(
            ScheduleItem(
                item_type=ScheduleItemType.STAND,
                id=stand["id"],
                title=f"Company stand: {company.company_name}",
                required=False,
                accepted=True,
                company=company,
                location=stand.get("stand_number") or stand.get("location"),
                starts_at=as_utc(stand.get("starts_at")),
                ends_at=as_utc(stand.get("ends_at")),
                duration_minutes=duration_minutes(stand, 60),
                notes=stand.get("abstract"),
            )
        )

    async for doc in speeches_collection.find({"request_status": RequestStatus.APPROVED}).sort("created_at", 1):
        speech = serialize_mongo_doc(doc)
        items.append(
            ScheduleItem(
                item_type=ScheduleItemType.SPEECH,
                id=speech["id"],
                title=speech["title"],
                required=False,
                accepted=True,
                company=company_from_doc(speech, "speakers"),
                location=speech.get("location"),
                starts_at=as_utc(speech.get("starts_at")),
                ends_at=as_utc(speech.get("ends_at")),
                duration_minutes=duration_minutes(speech, 45),
                notes=speech.get("abstract"),
            )
        )

    async for doc in workshops_collection.find({"request_status": RequestStatus.APPROVED}).sort("created_at", 1):
        workshop = serialize_mongo_doc(doc)
        items.append(
            ScheduleItem(
                item_type=ScheduleItemType.WORKSHOP,
                id=workshop["id"],
                title=workshop["title"],
                required=False,
                accepted=True,
                company=company_from_doc(workshop, "facilitators"),
                location=workshop.get("location"),
                starts_at=as_utc(workshop.get("starts_at")),
                ends_at=as_utc(workshop.get("ends_at")),
                duration_minutes=duration_minutes(workshop, 90),
                notes=workshop.get("abstract"),
            )
        )

    return items


def overlaps(start: datetime, end: datetime, fixed_ranges: List[Tuple[datetime, datetime]]) -> bool:
    return any(start < fixed_end and end > fixed_start for fixed_start, fixed_end in fixed_ranges)


def next_available_start(start: datetime, end: datetime, fixed_ranges: List[Tuple[datetime, datetime]]) -> datetime:
    current = start
    for fixed_start, fixed_end in sorted(fixed_ranges):
        if current < fixed_end and end > fixed_start:
            current = fixed_end
            end = current + (end - start)
            start = current
    return current


def fallback_schedule(items: List[ScheduleItem], request: ScheduleSuggestionRequest) -> ScheduleSuggestionResponse:
    created_at = datetime.now(UTC)
    fixed_items = [item for item in items if item.required and item.starts_at and item.ends_at]
    schedulable_items = [item for item in items if not item.required]
    fixed_ranges = [(item.starts_at, item.ends_at) for item in fixed_items if item.starts_at and item.ends_at]
    assignments: List[ScheduleAssignment] = []
    unscheduled: List[ScheduleItem] = []
    warnings: List[str] = []

    current = as_utc(request.event_window.starts_at)
    room_index = 0

    for item in sorted(schedulable_items, key=lambda current_item: (current_item.item_type, current_item.title.lower())):
        duration = timedelta(minutes=item.duration_minutes)
        start = next_available_start(current, current + duration, fixed_ranges)
        end = start + duration
        if end > as_utc(request.event_window.ends_at):
            unscheduled.append(item)
            continue

        location = item.location
        if request.rooms:
            location = location or request.rooms[room_index % len(request.rooms)]
            room_index += 1

        assignments.append(
            ScheduleAssignment(
                item_type=item.item_type,
                id=item.id,
                starts_at=start,
                ends_at=end,
                location=location,
                reason="Fallback scheduling: first available slot after mandatory organizer events.",
            )
        )
        current = end

    if unscheduled:
        warnings.append("Some accepted items did not fit in the event window.")

    return ScheduleSuggestionResponse(
        generated_by="fallback",
        assignments=assignments,
        unscheduled=unscheduled,
        warnings=warnings,
        created_at=created_at,
    )


def extract_json_object(text: str) -> Dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("Gemini response did not contain a JSON object")
    return json.loads(cleaned[start : end + 1])


def item_for_prompt(item: ScheduleItem) -> Dict[str, Any]:
    return {
        "item_type": item.item_type,
        "id": item.id,
        "title": item.title,
        "required": item.required,
        "company_name": item.company.company_name if item.company else None,
        "location": item.location,
        "starts_at": item.starts_at.isoformat() if item.starts_at else None,
        "ends_at": item.ends_at.isoformat() if item.ends_at else None,
        "duration_minutes": item.duration_minutes,
        "notes": item.notes,
    }


async def gemini_schedule(items: List[ScheduleItem], request: ScheduleSuggestionRequest) -> ScheduleSuggestionResponse:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    prompt = {
        "task": "Create an intelligent conference agenda schedule.",
        "rules": [
            "Organization events are mandatory and fixed. Do not move them.",
            "Schedule only accepted company stands, approved speeches, and approved workshops.",
            "Avoid overlapping items in the same room.",
            "Prefer distributing sessions from the same company across different times.",
            "Respect the event window and item durations.",
            "Return only valid JSON with assignments, unscheduled, and warnings.",
        ],
        "event_window": {
            "starts_at": request.event_window.starts_at.isoformat(),
            "ends_at": request.event_window.ends_at.isoformat(),
        },
        "rooms": request.rooms,
        "extra_constraints": request.constraints,
        "items": [item_for_prompt(item) for item in items],
        "response_schema": {
            "assignments": [
                {
                    "item_type": "speech|workshop|stand",
                    "id": "item id",
                    "starts_at": "ISO datetime",
                    "ends_at": "ISO datetime",
                    "location": "room or location",
                    "reason": "short explanation",
                }
            ],
            "unscheduled": ["item id"],
            "warnings": ["warning text"],
        },
    }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    payload = {"contents": [{"parts": [{"text": json.dumps(prompt, default=str)}]}]}
    params = {"key": settings.gemini_api_key}

    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(url, params=params, json=payload)
        response.raise_for_status()
        data = response.json()

    parts = data["candidates"][0]["content"]["parts"]
    text = "\n".join(part.get("text", "") for part in parts)
    parsed = extract_json_object(text)

    assignments = [ScheduleAssignment(**assignment) for assignment in parsed.get("assignments", [])]
    unscheduled_ids = {str(item_id) for item_id in parsed.get("unscheduled", [])}
    unscheduled = [item for item in items if item.id in unscheduled_ids]
    warnings = [str(warning) for warning in parsed.get("warnings", [])]

    return ScheduleSuggestionResponse(
        generated_by="gemini",
        assignments=assignments,
        unscheduled=unscheduled,
        warnings=warnings,
        created_at=datetime.now(UTC),
    )


async def store_suggestion(suggestion: ScheduleSuggestionResponse, collection) -> ScheduleSuggestionResponse:
    doc = suggestion.model_dump()
    result = await collection.insert_one(doc)
    suggestion.id = str(result.inserted_id)
    return suggestion


@router.get("/items", response_model=List[ScheduleItem])
async def list_schedulable_items(
    include_stands_without_status: bool = True,
    organization_events_collection=Depends(get_organization_events_collection),
    stands_collection=Depends(get_stands_collection),
    speeches_collection=Depends(get_speeches_collection),
    workshops_collection=Depends(get_workshops_collection),
):
    return await collect_schedulable_items(
        include_stands_without_status,
        organization_events_collection,
        stands_collection,
        speeches_collection,
        workshops_collection,
    )


@router.post("/suggestions", response_model=ScheduleSuggestionResponse, status_code=status.HTTP_201_CREATED)
async def create_schedule_suggestion(
    request: ScheduleSuggestionRequest,
    organization_events_collection=Depends(get_organization_events_collection),
    stands_collection=Depends(get_stands_collection),
    speeches_collection=Depends(get_speeches_collection),
    workshops_collection=Depends(get_workshops_collection),
    suggestions_collection=Depends(get_schedule_suggestions_collection),
):
    items = await collect_schedulable_items(
        request.include_stands_without_status,
        organization_events_collection,
        stands_collection,
        speeches_collection,
        workshops_collection,
    )

    try:
        if request.use_ai:
            suggestion = await gemini_schedule(items, request)
        else:
            suggestion = fallback_schedule(items, request)
    except Exception as exc:
        suggestion = fallback_schedule(items, request)
        suggestion.warnings.append("AI scheduling failed; fallback schedule generated instead.")

    return await store_suggestion(suggestion, suggestions_collection)


async def update_assignment(collection, assignment: ScheduleAssignment, resource_name: str) -> bool:
    obj_id = parse_object_id(assignment.id, resource_name)
    update_data = {
        "starts_at": assignment.starts_at,
        "ends_at": assignment.ends_at,
        "updated_at": datetime.now(UTC),
    }
    if assignment.location:
        update_data["location"] = assignment.location
    result = await collection.update_one({"_id": obj_id}, {"$set": update_data})
    return result.matched_count > 0


async def update_stand_assignment(collection, assignment: ScheduleAssignment) -> bool:
    try:
        obj_id = ObjectId(assignment.id)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid stand ID format. Must be a 24-character hex string.",
        )

    update_data = {
        "starts_at": assignment.starts_at,
        "ends_at": assignment.ends_at,
        "updated_at": datetime.now(UTC),
    }
    if assignment.location:
        update_data["location"] = assignment.location
    result = await collection.update_one({"_id": obj_id}, {"$set": update_data})
    return result.matched_count > 0


@router.post("/apply", response_model=ApplyScheduleResponse)
async def apply_schedule(
    request: ApplyScheduleRequest,
    organization_events_collection=Depends(get_organization_events_collection),
    stands_collection=Depends(get_stands_collection),
    speeches_collection=Depends(get_speeches_collection),
    workshops_collection=Depends(get_workshops_collection),
):
    updated: List[ScheduleAssignment] = []
    skipped: List[Dict[str, str]] = []

    for assignment in request.assignments:
        if assignment.item_type == ScheduleItemType.ORGANIZATION_EVENT:
            matched = await update_assignment(organization_events_collection, assignment, "organization event")
        elif assignment.item_type == ScheduleItemType.STAND:
            matched = await update_stand_assignment(stands_collection, assignment)
        elif assignment.item_type == ScheduleItemType.SPEECH:
            matched = await update_assignment(speeches_collection, assignment, "speech")
        elif assignment.item_type == ScheduleItemType.WORKSHOP:
            matched = await update_assignment(workshops_collection, assignment, "workshop")
        else:
            matched = False

        if matched:
            updated.append(assignment)
        else:
            skipped.append({"id": assignment.id, "item_type": assignment.item_type, "reason": "Item not found"})

    return ApplyScheduleResponse(updated=updated, skipped=skipped)
