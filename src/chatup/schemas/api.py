from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated, Literal, List


class LoginRequest(BaseModel):
    user_id: str = Field(..., description="The User ID")
    display_name: str | None = Field(
        None, description="the display name, defaults to the user ID"
    )


class UserResponse(BaseModel):
    user_id: str = Field(..., description="The User ID")
    display_name: str = Field(..., description="the display name")


ThreadTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ThreadCreate(BaseModel):
    title: ThreadTitle = Field("New Chat", description="The title of the thread")


class ThreadUpdate(BaseModel):
    title: ThreadTitle = Field(..., description="The title of the thread")


class ThreadResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    title: str = Field(..., description="The title of the thread")
    created_at: str | None = Field(None, description="The creation timestamp")
    updated_at: str | None = Field(None, description="the last update timestamp")


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = (
        Field(..., description="The user's message")
    )


class MemoryListResponse(BaseModel):
    semanticMemory: list[dict] = Field(..., description="THe semantic memory")
    episodes: list[dict] = Field(..., description="The episodes memory")
    profile: list[dict] = Field(..., description="the profile memory")
    procedural: list[dict] = Field(..., description="the procedural memory")


class MessageItem(BaseModel):
    role: Literal["user", "assistant"] = Field(
        ..., description="The role of the message"
    )
    content: str = Field(..., description="The content of the message")


class MessageResponse(BaseModel):
    thread_id: str = Field(..., description="the tread id")
    messages: list[MessageItem]


class ChatResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    text: str = Field(..., description="The assistant's reply")


class StreamStartEvent(BaseModel):
    """The server accepted the message."""

    type: Literal["start"] = "start"


class StreamTokenStartEvent(BaseModel):
    """The first token is about to follow."""

    type: Literal["token_start"] = "token_start"


class StreamTokenEvent(BaseModel):
    type: Literal["token"] = "token"
    content: str = Field(..., description="The next piece of the reply")


class StreamDoneEvent(BaseModel):
    """The reply is complete and saved."""

    type: Literal["done"] = "done"
    reply: str = Field(..., description="The full reply")
    thread_id: str = Field(..., description="The thread ID")


class StreamErrorEvent(BaseModel):
    """The reply failed. No more events follow."""

    type: Literal["error"] = "error"
    message: str = Field(..., description="An error message to show the user")


ChatStreamEvent = Annotated[
    StreamStartEvent
    | StreamTokenStartEvent
    | StreamTokenEvent
    | StreamDoneEvent
    | StreamErrorEvent,
    Field(discriminator="type"),
]
