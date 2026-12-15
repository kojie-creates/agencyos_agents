"""Domain exceptions for dynamic framework operations."""

__all__ = [
    "DynamicFrameworkError",
    "FrameworkNotFoundError",
    "ArticleNotFoundError",
    "DuplicateFrameworkError",
    "DuplicateArticleError",
]


class DynamicFrameworkError(Exception):
    """Base exception for dynamic framework errors."""


class FrameworkNotFoundError(DynamicFrameworkError):
    """Requested framework does not exist."""


class ArticleNotFoundError(DynamicFrameworkError):
    """Requested article does not exist."""


class DuplicateFrameworkError(DynamicFrameworkError):
    """Framework with this ID already exists."""


class DuplicateArticleError(DynamicFrameworkError):
    """Article with this reference already exists in the framework."""
