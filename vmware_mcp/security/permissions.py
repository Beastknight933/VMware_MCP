"""
Fine-Grained Permission Controls, Operating Modes, and Destructive Operation Guardrails.
"""

from enum import Enum
from typing import Any, Callable, Dict, Optional
from functools import wraps

from vmware_mcp.config import get_config
from vmware_mcp.exceptions import VMwareConfirmationRequiredError, VMwareReadOnlyError
from vmware_mcp.logging import logger


class OperationType(str, Enum):
    """Classification of tool operations by security impact."""

    READ = "read"
    MUTATE = "mutate"
    DESTRUCTIVE = "destructive"


class PermissionController:
    """Enforces read-only mode and confirmation guardrails for destructive mutations."""

    @classmethod
    def check_permission(
        cls,
        operation_name: str,
        op_type: OperationType,
        confirmation_token: Optional[str] = None,
        expected_token: str = "CONFIRM_DELETE",
    ) -> None:
        """
        Validate whether the operation is permitted under current operating modes.

        Raises:
            VMwareReadOnlyError: If operating in read_only mode and operation alters state.
            VMwareConfirmationRequiredError: If destructive operation lacks confirmation token.
        """
        config = get_config()

        # 1. Read-Only Mode Gate
        if config.read_only_mode and op_type in (OperationType.MUTATE, OperationType.DESTRUCTIVE):
            logger.warning(f"Security: Blocked '{operation_name}' because server is in READ-ONLY mode.")
            raise VMwareReadOnlyError(operation=operation_name)

        # 2. Destructive Operations Confirmation Gate
        if op_type == OperationType.DESTRUCTIVE and config.require_confirmation_for_destructive:
            if confirmation_token != expected_token:
                logger.warning(
                    f"Security: Blocked destructive '{operation_name}' due to missing confirmation token '{expected_token}'."
                )
                raise VMwareConfirmationRequiredError(
                    operation=operation_name,
                    expected_token=expected_token,
                )

    @classmethod
    def guard(
        cls,
        op_type: OperationType,
        expected_token: str = "CONFIRM_DELETE",
    ) -> Callable:
        """Decorator to wrap MCP tool functions with security permission enforcement."""

        def decorator(func: Callable) -> Callable:
            @wraps(func)
            async def async_wrapper(*args, **kwargs) -> Any:
                token = kwargs.get("confirmation_token")
                cls.check_permission(
                    operation_name=func.__name__,
                    op_type=op_type,
                    confirmation_token=token,
                    expected_token=expected_token,
                )
                return await func(*args, **kwargs)

            @wraps(func)
            def sync_wrapper(*args, **kwargs) -> Any:
                token = kwargs.get("confirmation_token")
                cls.check_permission(
                    operation_name=func.__name__,
                    op_type=op_type,
                    confirmation_token=token,
                    expected_token=expected_token,
                )
                return func(*args, **kwargs)

            import asyncio
            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            return sync_wrapper

        return decorator
