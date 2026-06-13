from datetime import datetime
from enum import StrEnum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field, model_validator


class OrganizationEventType(StrEnum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    COFFEE_BREAK = "coffee_break"
    NETWORKING = "networking"
    CHECK_IN = "check_in"
    OTHER = "other"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    WAITLISTED = "waitlisted"


class ScheduleItemType(StrEnum):
    ORGANIZATION_EVENT = "organization_event"
    STAND = "stand"
    SPEECH = "speech"
    WORKSHOP = "workshop"


class CompanyRef(BaseModel):
    company_id: Optional[str] = Field(None, max_length=80)
    company_name: str = Field(..., min_length=2, max_length=120)
    contact_email: Optional[EmailStr] = None
    website: Optional[str] = Field(None, max_length=200)


class ScheduledTimeRange(BaseModel):
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class TimedAgendaItem(ScheduledTimeRange):
    title: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = Field(None, max_length=2000)
    location: Optional[str] = Field(None, max_length=120)


class SchedulableAgendaItem(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = Field(None, max_length=2000)
    location: Optional[str] = Field(None, max_length=120)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: int = Field(default=45, ge=5, le=480)

    @model_validator(mode="after")
    def validate_optional_time_range(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class OrganizationEventBase(TimedAgendaItem):
    type: OrganizationEventType = Field(..., description="Organization event type")
    notes: Optional[str] = Field(None, max_length=1000)
    visible: bool = Field(default=True)


class OrganizationEventCreate(OrganizationEventBase):
    pass


class OrganizationEventUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=160)
    description: Optional[str] = Field(None, max_length=2000)
    location: Optional[str] = Field(None, max_length=120)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    type: Optional[OrganizationEventType] = None
    notes: Optional[str] = Field(None, max_length=1000)
    visible: Optional[bool] = None


class OrganizationEventResponse(OrganizationEventBase):
    id: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class Speaker(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    bio: Optional[str] = Field(None, max_length=2000)
    email: Optional[EmailStr] = None
    company: Optional[str] = Field(None, max_length=120)
    role: Optional[str] = Field(None, max_length=120)
    linkedin: Optional[str] = Field(None, max_length=200)


class SpeechBase(SchedulableAgendaItem):
    abstract: str = Field(..., min_length=10, max_length=3000)
    speakers: List[Speaker] = Field(..., min_length=1)
    company: Optional[CompanyRef] = Field(None, description="Company that requested or owns this speech proposal")
    request_status: RequestStatus = Field(default=RequestStatus.PENDING)
    organizer_notes: Optional[str] = Field(None, max_length=2000)
    track: Optional[str] = Field(None, max_length=80)
    level: Optional[str] = Field(None, max_length=40)
    language: Optional[str] = Field(None, min_length=2, max_length=20)
    tags: List[str] = Field(default_factory=list)
    visible: bool = Field(default=True)


class SpeechCreate(SpeechBase):
    pass


class SpeechUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=160)
    description: Optional[str] = Field(None, max_length=2000)
    location: Optional[str] = Field(None, max_length=120)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(None, ge=5, le=480)
    abstract: Optional[str] = Field(None, min_length=10, max_length=3000)
    speakers: Optional[List[Speaker]] = Field(None, min_length=1)
    company: Optional[CompanyRef] = None
    request_status: Optional[RequestStatus] = None
    organizer_notes: Optional[str] = Field(None, max_length=2000)
    track: Optional[str] = Field(None, max_length=80)
    level: Optional[str] = Field(None, max_length=40)
    language: Optional[str] = Field(None, min_length=2, max_length=20)
    tags: Optional[List[str]] = None
    visible: Optional[bool] = None


class SpeechResponse(SpeechBase):
    id: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class Facilitator(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    bio: Optional[str] = Field(None, max_length=2000)
    email: Optional[EmailStr] = None
    company: Optional[str] = Field(None, max_length=120)
    role: Optional[str] = Field(None, max_length=120)
    linkedin: Optional[str] = Field(None, max_length=200)


class WorkshopBase(SchedulableAgendaItem):
    abstract: str = Field(..., min_length=10, max_length=3000)
    facilitators: List[Facilitator] = Field(..., min_length=1)
    company: Optional[CompanyRef] = Field(None, description="Company that requested or owns this workshop proposal")
    request_status: RequestStatus = Field(default=RequestStatus.PENDING)
    organizer_notes: Optional[str] = Field(None, max_length=2000)
    capacity: Optional[int] = Field(None, ge=1)
    registration_required: bool = Field(default=False)
    materials: List[str] = Field(default_factory=list)
    prerequisites: Optional[str] = Field(None, max_length=2000)
    level: Optional[str] = Field(None, max_length=40)
    tags: List[str] = Field(default_factory=list)
    visible: bool = Field(default=True)


class WorkshopCreate(WorkshopBase):
    pass


class WorkshopUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=160)
    description: Optional[str] = Field(None, max_length=2000)
    location: Optional[str] = Field(None, max_length=120)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(None, ge=5, le=480)
    abstract: Optional[str] = Field(None, min_length=10, max_length=3000)
    facilitators: Optional[List[Facilitator]] = Field(None, min_length=1)
    company: Optional[CompanyRef] = None
    request_status: Optional[RequestStatus] = None
    organizer_notes: Optional[str] = Field(None, max_length=2000)
    capacity: Optional[int] = Field(None, ge=1)
    registration_required: Optional[bool] = None
    materials: Optional[List[str]] = None
    prerequisites: Optional[str] = Field(None, max_length=2000)
    level: Optional[str] = Field(None, max_length=40)
    tags: Optional[List[str]] = None
    visible: Optional[bool] = None


class WorkshopResponse(WorkshopBase):
    id: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CompanyRequestsResponse(BaseModel):
    company: CompanyRef
    stand_requests: List[Dict[str, Any]] = Field(default_factory=list)
    speeches: List[SpeechResponse] = Field(default_factory=list)
    workshops: List[WorkshopResponse] = Field(default_factory=list)


class ScheduleItem(BaseModel):
    item_type: ScheduleItemType
    id: str
    title: str
    required: bool = False
    accepted: bool = True
    company: Optional[CompanyRef] = None
    location: Optional[str] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    duration_minutes: int = Field(default=45, ge=5, le=480)
    notes: Optional[str] = None


class ScheduleWindow(BaseModel):
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_window(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class ScheduleSuggestionRequest(BaseModel):
    event_window: ScheduleWindow
    rooms: List[str] = Field(default_factory=list)
    include_stands_without_status: bool = Field(default=True)
    use_ai: bool = Field(default=True)
    constraints: Optional[str] = Field(None, max_length=4000)


class ScheduleAssignment(BaseModel):
    item_type: ScheduleItemType
    id: str
    starts_at: datetime
    ends_at: datetime
    location: Optional[str] = Field(None, max_length=120)
    reason: Optional[str] = Field(None, max_length=1000)

    @model_validator(mode="after")
    def validate_assignment_range(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class ScheduleSuggestionResponse(BaseModel):
    id: Optional[str] = None
    generated_by: str
    assignments: List[ScheduleAssignment] = Field(default_factory=list)
    unscheduled: List[ScheduleItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    created_at: datetime


class ApplyScheduleRequest(BaseModel):
    assignments: List[ScheduleAssignment] = Field(..., min_length=1)


class ApplyScheduleResponse(BaseModel):
    updated: List[ScheduleAssignment] = Field(default_factory=list)
    skipped: List[Dict[str, str]] = Field(default_factory=list)
