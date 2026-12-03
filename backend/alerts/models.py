"""Alert data model."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

PRIORITIES = ("baja", "media", "alta")

# Alert types
PIT_WINDOW = "ventana_parada"
UNDERCUT = "undercut"
CHEAP_STOP = "parada_barata"
CLOSING = "diferencia"
TYRE_CLIFF = "neumatico"
WEATHER = "meteo"
RACE_CONTROL = "direccion_carrera"
TRACK_STATUS = "pista"


@dataclass
class Alert:
    id: str
    type: str
    priority: str                      # "alta" | "media" | "baja"
    drivers: List[int] = field(default_factory=list)
    lap: int = 0
    text: str = ""                     # Spanish, ready to display / speak
    timestamp: Optional[datetime] = None  # race-feed clock when it was raised


def bump(priority: str) -> str:
    i = PRIORITIES.index(priority)
    return PRIORITIES[min(i + 1, len(PRIORITIES) - 1)]
