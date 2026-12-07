from .base import Found, Source
from .linkedin import LinkedInSource
from .indeed import IndeedSource
from .gupy import GupySource
from .linkedin_posts import LinkedInPostsSource

SOURCES: dict[str, type[Source]] = {
    "linkedin": LinkedInSource,
    "indeed": IndeedSource,
    "gupy": GupySource,
    "linkedin_posts": LinkedInPostsSource,
}

__all__ = ["Found", "Source", "SOURCES", "LinkedInSource", "IndeedSource", "GupySource"]
