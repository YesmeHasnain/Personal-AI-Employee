"""Retry handler with exponential backoff for transient failures."""

import time
import logging
from functools import wraps

logger = logging.getLogger(__name__)


class TransientError(Exception):
    """Error that may resolve on retry."""
    pass


class PermanentError(Exception):
    """Error that will not resolve on retry."""
    pass


def with_retry(max_attempts: int = 3, base_delay: float = 1.0, max_delay: float = 60.0):
    """Decorator for retrying functions on transient errors."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except PermanentError:
                    raise
                except (TransientError, ConnectionError, TimeoutError) as e:
                    if attempt == max_attempts - 1:
                        logger.error(f"All {max_attempts} attempts failed for {func.__name__}")
                        raise
                    delay = min(base_delay * (2 ** attempt), max_delay)
                    logger.warning(
                        f"Attempt {attempt + 1}/{max_attempts} failed for {func.__name__}, "
                        f"retrying in {delay:.1f}s: {e}"
                    )
                    time.sleep(delay)
                except Exception as e:
                    logger.error(f"Unexpected error in {func.__name__}: {e}")
                    raise
        return wrapper
    return decorator
