
from dataclasses import dataclass


@dataclass
class Source:
    id: int
    source_type: str
    site_url: str
    email: str
    active: bool
