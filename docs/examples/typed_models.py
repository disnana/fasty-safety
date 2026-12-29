"""Wire models for the typed greeting example."""

from pydantic import BaseModel


class GreetingRequest(BaseModel):
    name: str


class GreetingResponse(BaseModel):
    message: str
