"""Locate private, checkout-scoped state shared by local features."""

import os
import stat
from hashlib import sha256
from pathlib import Path


class StateError(RuntimeError):
    """The local state directory cannot be used safely."""


def state_directory(root: Path, *, create: bool) -> Path:
    xdg = Path(os.environ.get("XDG_STATE_HOME", ""))
    state = (xdg if xdg.is_absolute() else Path.home() / ".local" / "state").resolve()
    directory = state / "repodoctor" / sha256(os.fsencode(root)).hexdigest()
    if directory.is_relative_to(root):
        raise StateError("Private local state must be stored outside the repository.")
    if create:
        state.mkdir(parents=True, exist_ok=True)
    for path in (directory.parent, directory):
        if create:
            path.mkdir(mode=0o700, exist_ok=True)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or (
            os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077)
        ):
            raise StateError("Local state must use private, owned directories.")
    return directory
