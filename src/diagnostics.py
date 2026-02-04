from dataclasses import dataclass, asdict, field
from typing import Dict, Any
from datetime import datetime


@dataclass
class Diagnostic:
    severity: str  # e.g., 'INFO', 'WARNING', 'ERROR'
    message: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat() + 'Z')

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        # Ensure metadata is JSON-serializable; caller should ensure values are simple
        return d
