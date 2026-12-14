"""
Tool Registration with Retry Pattern

This module demonstrates how to register custom tools in Cohere Toolkit
with proper retry logic for transient failures and a clean
"register_or_skip" pattern for graceful degradation.

The registration helpers here wrap the pattern used across Toolkit's
`src/backend/tools/` and `src/community/tools/` to make it resilient when
a tool's upstream API is flaky at startup time.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class ToolRegistrationResult:
    """Outcome of an attempt to register a tool."""

    tool_name: str
    registered: bool
    error: Optional[str] = None
    attempts: int = 0
    duration_s: float = 0.0


@dataclass
class ToolRegistrationPolicy:
    """Controls how eagerly we try to register a tool."""

    max_retries: int = 3
    base_backoff_s: float = 1.0
    # When True, a final failure logs a warning but does not raise; the tool
    # simply won't be available in the toolkit. Set to False for hard failure.
    graceful: bool = True
    # If callable(should_retry(exc)) is False, retry is skipped immediately.
    should_retry: Optional[Callable[[Exception], bool]] = None


def default_should_retry(exc: Exception) -> bool:
    """Retry on network / timeout / rate-limit style errors."""
    msg = str(exc).lower()
    return any(
        kw in msg
        for kw in (
            "timeout",
            "connection",
            "network",
            "reset",
            "refused",
            "rate",
            "429",
            "502",
            "503",
            "504",
            "temporarily",
            "retry",
        )
    )


def register_tool_with_retry(
    tool_name: str,
    register_fn: Callable[[], Any],
    policy: Optional[ToolRegistrationPolicy] = None,
    *,
    extra_log_context: Optional[dict[str, Any]] = None,
) -> ToolRegistrationResult:
    """
    Attempt to call ``register_fn`` (e.g. attaching a tool to the toolkit's
    tool registry) with retries and a configurable backoff.

    ``register_fn`` is the user-supplied callable that performs the actual
    registration. Its return value is ignored on success (this function
    returns a ``ToolRegistrationResult`` with ``.registered=True``).

    Example:
        def register_github_tool():
            toolkit.tools.register(GithubTool())

        result = register_tool_with_retry(
            "github",
            register_github_tool,
            policy=ToolRegistrationPolicy(max_retries=5, base_backoff_s=2.0),
        )
        if not result.registered:
            logger.warning("GitHub tool unavailable: %s", result.error)
    """
    policy = policy or ToolRegistrationPolicy()
    context = f" [{extra_log_context}]" if extra_log_context else ""

    start = time.monotonic()
    last_exc: Optional[Exception] = None

    for attempt in range(1, policy.max_retries + 1):
        try:
            register_fn()
            duration = time.monotonic() - start
            logger.info(
                "Tool '%s' registered on attempt %d/%d in %.2fs%s",
                tool_name,
                attempt,
                policy.max_retries,
                duration,
                context,
            )
            return ToolRegistrationResult(
                tool_name=tool_name,
                registered=True,
                attempts=attempt,
                duration_s=duration,
            )

        except Exception as exc:
            last_exc = exc
            retry_check = policy.should_retry or default_should_retry
            is_retryable = retry_check(exc)

            logger.warning(
                "Tool '%s' registration attempt %d/%d failed (%s): %s%s",
                tool_name,
                attempt,
                policy.max_retries,
                "retryable" if is_retryable else "terminal",
                exc,
                context,
            )

            if not is_retryable:
                break

            if attempt < policy.max_retries:
                delay = policy.base_backoff_s * (2 ** (attempt - 1))
                logger.info("Tool '%s' retrying in %.2fs...", tool_name, delay)
                time.sleep(delay)

    # Final outcome
    duration = time.monotonic() - start
    error_msg = str(last_exc) if last_exc else "unknown failure"
    logger.error(
        "Tool '%s' registration failed after %d attempts in %.2fs: %s%s",
        tool_name,
        policy.max_retries,
        duration,
        error_msg,
        context,
    )

    if not policy.graceful and last_exc is not None:
        raise last_exc

    return ToolRegistrationResult(
        tool_name=tool_name,
        registered=False,
        error=error_msg,
        attempts=policy.max_retries,
        duration_s=duration,
    )


def register_all_tools(
    tools: list[tuple[str, Callable[[], Any]]],
    policy: Optional[ToolRegistrationPolicy] = None,
    *,
    fail_fast: bool = False,
) -> list[ToolRegistrationResult]:
    """
    Register a list of tools, each with retry. Returns per-tool results.

    When ``fail_fast`` is True, the first terminal (non-retryable) failure
    stops the loop. Otherwise registration continues and the caller can
    decide what to do with the results.
    """
    results: list[ToolRegistrationResult] = []
    for name, fn in tools:
        result = register_tool_with_retry(name, fn, policy=policy)
        results.append(result)
        if fail_fast and not result.registered and "non-retryable" in str(result.error).lower():
            break
    return results


__all__ = [
    "ToolRegistrationResult",
    "ToolRegistrationPolicy",
    "default_should_retry",
    "register_tool_with_retry",
    "register_all_tools",
]
