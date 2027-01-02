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
    semantic: list[dict] = Field(..., description="The semantic memory")
    episodes: list[dict] = Field(..., description="The episodes memory")
    profile: list[dict] = Field(..., description="the profile memory")
    procedural: list[dict] = Field(..., description="the procedural memory")


class ActivityItem(BaseModel):
    """A step shown above a reply: a tool call, a tool result or a memory used."""

    id: str
    kind: Literal["tool_call", "tool_result"]
    name: str
    detail: str


class MessageItem(BaseModel):
    role: Literal["user", "assistant"] = Field(
        ..., description="The role of the message"
    )
    content: str = Field(..., description="The content of the message")
    activity: list[ActivityItem] = Field(
        default_factory=list, description="The steps taken to write the message"
    )


class MessageResponse(BaseModel):
    thread_id: str = Field(..., description="the tread id")
    messages: list[MessageItem]


class CompactionSummaryResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    has_compaction: bool = Field(..., description="Whether messages were summarized")
    summary: str | None = Field(None, description="The summary of older messages")


class CompactThreadResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    compacted: bool = Field(..., description="Whether messages were summarized")
    trigger: Literal["manual"] = "manual"
    messages_before: int = Field(..., description="Saved messages before")
    messages_after: int = Field(..., description="Saved messages after")
    summary_preview: str = Field(default="", description="The start of the summary")
    summary: str = Field(default="", description="The summary of older messages")
    detail: str = Field(..., description="What happened, to show the user")


class ChatResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    text: str = Field(..., description="The assistant's reply")
