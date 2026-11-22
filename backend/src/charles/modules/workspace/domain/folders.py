"""Workspace folders inside the user's home: validation of a typed path and folder browsing."""

from pathlib import Path

from charles.core.exceptions import DomainValidationError


def home() -> Path:
    """The user's home; folder browsing never goes outside it."""
    return Path.home().resolve()


def normalize(raw: str) -> Path:
    """Expand ``~``, resolve, and require an existing directory inside the home."""
    path = Path(raw.strip() or "~").expanduser().resolve()
    if not path.is_relative_to(home()):
        raise DomainValidationError("The workspace must be inside your home folder")
    if not path.is_dir():
        raise DomainValidationError(f"Not a folder: {path}")
    return path


def browse(raw: str) -> dict[str, object]:
    """Sub-folders of a folder inside the home, for the folder picker."""
    path = normalize(raw)
    try:
        dirs = sorted(p.name for p in path.iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError as exc:
        raise DomainValidationError(f"Cannot read {path}: {exc.strerror}") from exc
    parent = str(path.parent) if path != home() else None
    return {"path": str(path), "parent": parent, "dirs": dirs, "is_repo": (path / ".git").exists()}
