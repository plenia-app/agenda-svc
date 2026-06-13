from datetime import datetime, UTC
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.database import get_collection
from app.routers.common import apply_time_range, build_text_search, parse_object_id, serialize_mongo_doc, timestamps
from app.schemas import WorkshopCreate, WorkshopResponse, WorkshopUpdate


router = APIRouter(prefix="/api/organizer/workshops", tags=["Organizer Agenda"])


def get_workshops_collection():
    return get_collection("workshops")


@router.post("", response_model=WorkshopResponse, status_code=status.HTTP_201_CREATED)
async def create_workshop(workshop_in: WorkshopCreate, collection=Depends(get_workshops_collection)):
    workshop_dict = workshop_in.model_dump()
    workshop_dict.update(timestamps())

    result = await collection.insert_one(workshop_dict)
    created_workshop = await collection.find_one({"_id": result.inserted_id})
    return serialize_mongo_doc(created_workshop)


@router.get("", response_model=List[WorkshopResponse])
async def list_workshops(
    search: Optional[str] = None,
    registration_required: Optional[bool] = None,
    starts_from: Optional[datetime] = None,
    starts_to: Optional[datetime] = None,
    collection=Depends(get_workshops_collection),
):
    query = build_text_search(
        search,
        ["title", "description", "abstract", "facilitators.name", "materials", "prerequisites", "tags"],
    )
    if registration_required is not None:
        query["registration_required"] = registration_required
    query = apply_time_range(query, starts_from, starts_to)

    cursor = collection.find(query).sort("starts_at", 1)
    workshops = []
    async for doc in cursor:
        workshops.append(serialize_mongo_doc(doc))
    return workshops


@router.get("/{id}", response_model=WorkshopResponse)
async def get_workshop(id: str, collection=Depends(get_workshops_collection)):
    obj_id = parse_object_id(id, "workshop")
    workshop = await collection.find_one({"_id": obj_id})
    if not workshop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workshop with ID {id} not found.",
        )
    return serialize_mongo_doc(workshop)


@router.put("/{id}", response_model=WorkshopResponse)
async def update_workshop(
    id: str,
    workshop_in: WorkshopUpdate,
    collection=Depends(get_workshops_collection),
):
    obj_id = parse_object_id(id, "workshop")
    existing = await collection.find_one({"_id": obj_id})
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workshop with ID {id} not found.",
        )

    update_data = {k: v for k, v in workshop_in.model_dump(exclude_unset=True).items() if v is not None}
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

    updated_workshop = await collection.find_one({"_id": obj_id})
    return serialize_mongo_doc(updated_workshop)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workshop(id: str, collection=Depends(get_workshops_collection)):
    obj_id = parse_object_id(id, "workshop")
    result = await collection.delete_one({"_id": obj_id})
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workshop with ID {id} not found.",
        )
