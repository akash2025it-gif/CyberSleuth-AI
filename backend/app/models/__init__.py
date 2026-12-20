"""Export all ORM models so Alembic autogenerate discovers every table."""

from app.models.audit import AuditLog, SystemSetting
from app.models.case import Case, CaseActivity, CaseStatus
from app.models.case_memory import (
    CaseConversationMessage,
    CaseConversationSummary,
    CaseIndicator,
    ConversationRole,
    IndicatorType,
    InvestigationFindingVerification,
)
from app.models.evidence import (
    EvidenceBlob,
    EvidenceCategory,
    EvidenceFile,
    EvidenceProcessingStatus,
    IntegrityStatus,
)
from app.models.evidence_records import (
    BankTransaction,
    CAFRecord,
    CDRRecord,
    DocumentExtract,
    EvidenceProcessingJob,
    EvidenceRejectedRow,
    IPDRRecord,
    ProcessingJobStatus,
    ProcessingJobType,
)
from app.models.reports import GeneratedDocument
from app.models.user import User, UserSession

__all__ = [
    "AuditLog",
    "BankTransaction",
    "CAFRecord",
    "CDRRecord",
    "Case",
    "CaseActivity",
    "CaseConversationMessage",
    "CaseConversationSummary",
    "CaseIndicator",
    "CaseStatus",
    "ConversationRole",
    "DocumentExtract",
    "EvidenceBlob",
    "EvidenceCategory",
    "EvidenceFile",
    "EvidenceProcessingJob",
    "EvidenceProcessingStatus",
    "EvidenceRejectedRow",
    "GeneratedDocument",
    "IPDRRecord",
    "IndicatorType",
    "IntegrityStatus",
    "InvestigationFindingVerification",
    "ProcessingJobStatus",
    "ProcessingJobType",
    "SystemSetting",
    "User",
    "UserSession",
]
