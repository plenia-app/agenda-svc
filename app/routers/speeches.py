from datetime import datetime, UTC
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.database import get_collection
from app.routers.common import apply_time_range, build_text_search, parse_object_id, serialize_mongo_doc, timestamps
from app.schemas import SpeechCreate, SpeechResponse, SpeechUpdate


router = APIRouter(prefix="/api/organizer/speeches", tags=["Organizer Agenda"])


def get_speeches_collection():
    return get_collection("speeches")


@router.post("", response_model=SpeechResponse, status_code=status.HTTP_201_CREATED)
async def create_speech(speech_in: SpeechCreate, collection=Depends(get_speeches_collection)):
    speech_dict = speech_in.model_dump()
    speech_dict.update(timestamps())

    result = await collection.insert_one(speech_dict)
    created_speech = await collection.find_one({"_id": result.inserted_id})
    return serialize_mongo_doc(created_speech)


@router.get("", response_model=List[SpeechResponse])
async def list_speeches(
    search: Optional[str] = None,
    track: Optional[str] = None,
    starts_from: Optional[datetime] = None,
    starts_to: Optional[datetime] = None,
    collection=Depends(get_speeches_collection),
):
    query = build_text_search(search, ["title", "description", "abstract", "speakers.name", "track", "tags"])
    if track:
        query["track"] = {"$regex": track, "$options": "i"}
    query = apply_time_range(query, starts_from, starts_to)

    cursor = collection.find(query).sort("starts_at", 1)
    speeches = []
    async for doc in cursor:
        speeches.append(serialize_mongo_doc(doc))
    return speeches


@router.get("/{id}", response_model=SpeechResponse)
async def get_speech(id: str, collection=Depends(get_speeches_collection)):
    obj_id = parse_object_id(id, "speech")
    speech = await collection.find_one({"_id": obj_id})
    if not speech:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speech with ID {id} not found.",
        )
    return serialize_mongo_doc(speech)


@router.put("/{id}", response_model=SpeechResponse)
async def update_speech(
    id: str,
    speech_in: SpeechUpdate,
    collection=Depends(get_speeches_collection),
):
    obj_id = parse_object_id(id, "speech")
    existing = await collection.find_one({"_id": obj_id})
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speech with ID {id} not found.",
        )

    update_data = {k: v for k, v in speech_in.model_dump(exclude_unset=True).items() if v is not None}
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

    updated_speech = await collection.find_one({"_id": obj_id})
    return serialize_mongo_doc(updated_speech)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_speech(id: str, collection=Depends(get_speeches_collection)):
    obj_id = parse_object_id(id, "speech")
    result = await collection.delete_one({"_id": obj_id})
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speech with ID {id} not found.",
        )
