from datetime import datetime, UTC
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status


def serialize_mongo_doc(doc: dict) -> dict:
    if not doc:
        return doc
    doc = dict(doc)
    doc["id"] = str(doc["_id"])
    del doc["_id"]
    return doc


def parse_object_id(id: str, resource_name: str) -> ObjectId:
    try:
        return ObjectId(id)
    except InvalidId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {resource_name} ID format. Must be a 24-character hex string.",
        )


def timestamps() -> dict:
    now = datetime.now(UTC)
    return {"created_at": now, "updated_at": now}


def build_text_search(search: Optional[str], fields: list[str]) -> dict:
    if not search:
        return {}

    search_regex = {"$regex": search, "$options": "i"}
    return {"$or": [{field: search_regex} for field in fields]}


def apply_time_range(query: dict, starts_from: Optional[datetime], starts_to: Optional[datetime]) -> dict:
    if starts_from or starts_to:
        query["starts_at"] = {}
        if starts_from:
            query["starts_at"]["$gte"] = starts_from
        if starts_to:
            query["starts_at"]["$lte"] = starts_to
    return query
