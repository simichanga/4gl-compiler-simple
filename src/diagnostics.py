from dataclasses import dataclass, asdict, field
from typing import Dict, Any
from datetime import datetime, timezone


@dataclass
class Diagnostic:
    severity: str  # e.g., 'INFO', 'WARNING', 'ERROR'
    message: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    # Use timezone-aware UTC timestamp to avoid deprecation warnings
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        # Ensure metadata is JSON-serializable; caller should ensure values are simple
        return d
