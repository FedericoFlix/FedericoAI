from dataclasses import dataclass


@dataclass
class Message:
    source: str
    sender: str
    subject: str
    body: str
