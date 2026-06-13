from datetime import datetime, UTC
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.database import get_collection
from app.routers.common import apply_time_range, build_text_search, parse_object_id, serialize_mongo_doc, timestamps
from app.schemas import OrganizationEventCreate, OrganizationEventResponse, OrganizationEventType, OrganizationEventUpdate


router = APIRouter(prefix="/api/organizer/organization-events", tags=["Organizer Agenda"])


def get_organization_events_collection():
    return get_collection("organization_events")


@router.post("", response_model=OrganizationEventResponse, status_code=status.HTTP_201_CREATED)
async def create_organization_event(
    event_in: OrganizationEventCreate,
    collection=Depends(get_organization_events_collection),
):
    event_dict = event_in.model_dump()
    event_dict.update(timestamps())

    result = await collection.insert_one(event_dict)
    created_event = await collection.find_one({"_id": result.inserted_id})
    return serialize_mongo_doc(created_event)


@router.get("", response_model=List[OrganizationEventResponse])
async def list_organization_events(
    search: Optional[str] = None,
    type: Optional[OrganizationEventType] = None,
    starts_from: Optional[datetime] = None,
    starts_to: Optional[datetime] = None,
    collection=Depends(get_organization_events_collection),
):
    query = build_text_search(search, ["title", "description", "location", "notes"])
    if type:
        query["type"] = type
    query = apply_time_range(query, starts_from, starts_to)

    cursor = collection.find(query).sort("starts_at", 1)
    events = []
    async for doc in cursor:
        events.append(serialize_mongo_doc(doc))
    return events


@router.get("/{id}", response_model=OrganizationEventResponse)
async def get_organization_event(id: str, collection=Depends(get_organization_events_collection)):
    obj_id = parse_object_id(id, "organization event")
    event = await collection.find_one({"_id": obj_id})
    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization event with ID {id} not found.",
        )
    return serialize_mongo_doc(event)


@router.put("/{id}", response_model=OrganizationEventResponse)
async def update_organization_event(
    id: str,
    event_in: OrganizationEventUpdate,
    collection=Depends(get_organization_events_collection),
):
    obj_id = parse_object_id(id, "organization event")
    existing = await collection.find_one({"_id": obj_id})
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization event with ID {id} not found.",
        )

    update_data = {k: v for k, v in event_in.model_dump(exclude_unset=True).items() if v is not None}
    starts_at = update_data.get("starts_at", existing.get("starts_at"))
    ends_at = update_data.get("ends_at", existing.get("ends_at"))
    if starts_at and ends_at and ends_at <= starts_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="ends_at must be after starts_at",
        )

    if update_data:
        update_data["updated_at"] = datetime.now(UTC)
        await collection.update_one({"_id": obj_id}, {"$set": update_data})

    updated_event = await collection.find_one({"_id": obj_id})
    return serialize_mongo_doc(updated_event)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_organization_event(id: str, collection=Depends(get_organization_events_collection)):
    obj_id = parse_object_id(id, "organization event")
    result = await collection.delete_one({"_id": obj_id})
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization event with ID {id} not found.",
        )
