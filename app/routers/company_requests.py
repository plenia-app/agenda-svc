from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends

from app.database import get_collection, get_stand_collection
from app.routers.common import build_text_search, serialize_mongo_doc
from app.schemas import CompanyRef, CompanyRequestsResponse, RequestStatus


router = APIRouter(prefix="/api/organizer/company-requests", tags=["Organizer Company Requests"])


def get_stands_collection():
    return get_stand_collection("stands")


def get_speeches_collection():
    return get_collection("speeches")


def get_workshops_collection():
    return get_collection("workshops")


def apply_status_filter(query: Dict[str, Any], status: Optional[RequestStatus]) -> Dict[str, Any]:
    if status is None:
        return query

    if status == RequestStatus.PENDING:
        status_query = {"$or": [{"request_status": status}, {"request_status": {"$exists": False}}]}
    else:
        status_query = {"request_status": status}

    if not query:
        return status_query
    return {"$and": [query, status_query]}


def company_key(company: CompanyRef) -> str:
    if company.company_id:
        return f"id:{company.company_id}"
    return f"name:{company.company_name.strip().lower()}"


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


def company_from_speech(doc: Dict[str, Any]) -> Optional[CompanyRef]:
    company = doc.get("company")
    if company and company.get("company_name"):
        return CompanyRef(**company)

    for speaker in doc.get("speakers", []):
        company_name = speaker.get("company")
        if company_name:
            return CompanyRef(
                company_name=company_name,
                contact_email=speaker.get("email"),
            )
    return None


def company_from_workshop(doc: Dict[str, Any]) -> Optional[CompanyRef]:
    company = doc.get("company")
    if company and company.get("company_name"):
        return CompanyRef(**company)

    for facilitator in doc.get("facilitators", []):
        company_name = facilitator.get("company")
        if company_name:
            return CompanyRef(
                company_name=company_name,
                contact_email=facilitator.get("email"),
            )
    return None


def ensure_group(groups: Dict[str, Dict[str, Any]], company: CompanyRef) -> Dict[str, Any]:
    key = company_key(company)
    if key not in groups:
        groups[key] = {
            "company": company,
            "stand_requests": [],
            "speeches": [],
            "workshops": [],
        }
    return groups[key]


@router.get("", response_model=List[CompanyRequestsResponse])
async def list_company_requests(
    search: Optional[str] = None,
    status: Optional[RequestStatus] = None,
    stands_collection=Depends(get_stands_collection),
    speeches_collection=Depends(get_speeches_collection),
    workshops_collection=Depends(get_workshops_collection),
):
    groups: Dict[str, Dict[str, Any]] = {}

    if status is None:
        stand_query = build_text_search(search, ["company_name", "abstract", "contact_email", "stand_number"])
        async for stand_doc in stands_collection.find(stand_query).sort("company_name", 1):
            stand = serialize_mongo_doc(stand_doc)
            company = company_from_stand(stand)
            if company:
                ensure_group(groups, company)["stand_requests"].append(stand)

    speech_query = build_text_search(search, ["company.company_name", "title", "abstract", "speakers.name", "speakers.company"])
    speech_query = apply_status_filter(speech_query, status)
    async for speech_doc in speeches_collection.find(speech_query).sort("starts_at", 1):
        speech = serialize_mongo_doc(speech_doc)
        company = company_from_speech(speech)
        if company:
            ensure_group(groups, company)["speeches"].append(speech)

    workshop_query = build_text_search(search, ["company.company_name", "title", "abstract", "facilitators.name", "facilitators.company"])
    workshop_query = apply_status_filter(workshop_query, status)
    async for workshop_doc in workshops_collection.find(workshop_query).sort("starts_at", 1):
        workshop = serialize_mongo_doc(workshop_doc)
        company = company_from_workshop(workshop)
        if company:
            ensure_group(groups, company)["workshops"].append(workshop)

    return sorted(groups.values(), key=lambda item: item["company"].company_name.lower())
