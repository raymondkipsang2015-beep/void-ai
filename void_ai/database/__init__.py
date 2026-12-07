"""Database management and storage architecture for VOID AI."""

from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.initialization import initialize_database
from void_ai.database.models import (
    BackgroundJobRecord,
    ConversationRecord,
    GeneralKnowledgeRecord,
    MessageRecord,
    PersonalMemoryRecord,
    SystemEventRecord,
)
from void_ai.database.repositories import (
    BackgroundJobRepository,
    ConversationRepository,
    GeneralKnowledgeRepository,
    MessageRepository,
    PersonalMemoryRepository,
)

__all__ = [
    "DatabaseConnection",
    "get_connection",
    "initialize_database",
    "ConversationRecord",
    "MessageRecord",
    "PersonalMemoryRecord",
    "GeneralKnowledgeRecord",
    "BackgroundJobRecord",
    "SystemEventRecord",
    "ConversationRepository",
    "MessageRepository",
    "PersonalMemoryRepository",
    "GeneralKnowledgeRepository",
    "BackgroundJobRepository",
]
