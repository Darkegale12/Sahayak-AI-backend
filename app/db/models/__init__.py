"""MongoDB Pydantic models package."""

from app.db.models.application import (
    Application,
    ApplicationFieldValue,
    ApplicationStatusHistory,
    WorkflowStep,
)
from app.db.models.base import (
    FieldProvenance,
    MongoBaseModel,
    PyObjectId,
    SourceType,
    VerificationStatus,
    new_object_id,
    utc_now,
)
from app.db.models.interaction import (
    ExtractionLog,
    Session,
    SessionMessage,
    WhisperMetadata,
)
from app.db.models.scholarship import (
    FieldDefinition,
    RequiredDocumentSpec,
    RequirementStatus,
    ScholarshipScheme,
    ScholarshipSource,
    SchemeFieldRequirement,
    SchemeVersion,
)
from app.db.models.scraping import FallbackEvent, ScrapingRun, SourceSnapshot
from app.db.models.user import (
    AdmissionType,
    EducationRecord,
    Gender,
    HostelStatus,
    MaritalStatus,
    SocialCategory,
    StudentDocument,
    StudentProfile,
    StudyMode,
    User,
)

__all__ = [
    "AdmissionType",
    "Application",
    "ApplicationFieldValue",
    "ApplicationStatusHistory",
    "EducationRecord",
    "ExtractionLog",
    "FallbackEvent",
    "FieldDefinition",
    "FieldProvenance",
    "Gender",
    "HostelStatus",
    "MaritalStatus",
    "MongoBaseModel",
    "PyObjectId",
    "RequiredDocumentSpec",
    "RequirementStatus",
    "ScholarshipScheme",
    "ScholarshipSource",
    "SchemeFieldRequirement",
    "SchemeVersion",
    "ScrapingRun",
    "Session",
    "SessionMessage",
    "SocialCategory",
    "SourceSnapshot",
    "SourceType",
    "StudentDocument",
    "StudentProfile",
    "StudyMode",
    "User",
    "VerificationStatus",
    "WhisperMetadata",
    "WorkflowStep",
    "new_object_id",
    "utc_now",
]
