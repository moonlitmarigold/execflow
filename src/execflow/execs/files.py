from .base import *

@dataclass(frozen=True)
class WriteFile(Exec):
    path: Path
    content: str
    mode: int = 0o644

    def run(self, scope: DependencyScope):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.content)
        self.path.chmod(self.mode)