"""The one SQLAlchemy mapper registry: every table and imperative mapping, so Alembic compares one ``metadata``."""

from typing import Any

from sqlalchemy import JSON
from sqlalchemy.orm import registry

mapper = registry(type_annotation_map={dict[str, Any]: JSON})
metadata = mapper.metadata
