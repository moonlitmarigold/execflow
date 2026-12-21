"""The exec that writes a file."""

from .base import *

@dataclass(frozen=True)
class WriteFile(Exec):
    """Writes `content` to `path` with the permission bits `mode`, creating missing parent folders."""
    path: Path
    content: str
    mode: int = 0o644

    def run(self, scope: DependencyScope, vars: Vars):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.content)
        self.path.chmod(self.mode)