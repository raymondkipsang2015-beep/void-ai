"""Permission system enforcing strict architectural boundaries and access controls.

Ensures that personal memory and general knowledge remain isolated, and that
sensitive operations require explicit permission grants.
"""

from __future__ import annotations

from enum import Enum
from typing import Set


class Permission(str, Enum):
    """Granular permissions for VOID AI subsystems."""

    # Personal Memory permissions (strictly isolated to individual user)
    READ_PERSONAL_MEMORY = "personal_memory:read"
    WRITE_PERSONAL_MEMORY = "personal_memory:write"
    DELETE_PERSONAL_MEMORY = "personal_memory:delete"

    # General Knowledge permissions (reusable, verified technical/general knowledge)
    READ_GENERAL_KNOWLEDGE = "general_knowledge:read"
    WRITE_GENERAL_KNOWLEDGE = "general_knowledge:write"
    VERIFY_GENERAL_KNOWLEDGE = "general_knowledge:verify"
    DELETE_GENERAL_KNOWLEDGE = "general_knowledge:delete"

    # Database and Maintenance permissions
    EXPORT_DATABASE = "database:export"
    BACKUP_DATABASE = "database:backup"
    MIGRATE_DATABASE = "database:migrate"

    # Future Model Training permissions (Part 7)
    EXECUTE_TRAINING = "model_training:execute"
    EXPORT_DATASET = "model_training:export_dataset"

    # AI Provider execution
    INVOKE_AI_PROVIDER = "ai:invoke"


class PermissionDeniedError(PermissionError):
    """Raised when an operation is attempted without the required permission."""
    pass


class PermissionManager:
    """Manages active permissions and validates authorization for sensitive actions."""

    def __init__(self, granted_permissions: set[Permission] | None = None) -> None:
        # Default granted permissions for standard assistant runtime
        self._granted: set[Permission] = (
            granted_permissions
            if granted_permissions is not None
            else {
                Permission.READ_PERSONAL_MEMORY,
                Permission.WRITE_PERSONAL_MEMORY,
                Permission.DELETE_PERSONAL_MEMORY,
                Permission.READ_GENERAL_KNOWLEDGE,
                Permission.WRITE_GENERAL_KNOWLEDGE,
                Permission.VERIFY_GENERAL_KNOWLEDGE,
                Permission.BACKUP_DATABASE,
                Permission.INVOKE_AI_PROVIDER,
            }
        )

    def grant(self, permission: Permission) -> None:
        """Grant a specific permission."""
        self._granted.add(permission)

    def revoke(self, permission: Permission) -> None:
        """Revoke a specific permission."""
        self._granted.discard(permission)

    def has_permission(self, permission: Permission) -> bool:
        """Check if a permission is currently granted."""
        return permission in self._granted

    def require(self, permission: Permission) -> None:
        """Enforce that a permission is granted, raising PermissionDeniedError if not."""
        if not self.has_permission(permission):
            raise PermissionDeniedError(
                f"Permission denied: operation requires '{permission.value}' permission."
            )

    @property
    def granted_permissions(self) -> set[Permission]:
        """Return a copy of currently granted permissions."""
        return set(self._granted)


# Global default permissions manager
permissions = PermissionManager()
