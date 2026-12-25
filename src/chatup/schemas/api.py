from pydantic import BaseModel, Field
from typing import Literal, List


class LoginRequest(BaseModel):
    user_id: str = Field(..., description="The User ID")
    display_name: str = Field(..., description="the display name")


class UserResponse(BaseModel):
    user_id: str = Field(..., description="The User ID")
    display_name: str = Field(..., description="the display name")


class ThreadCreate(BaseModel):
    title: str = Field("New thread", description="The title of the thread")


class ThreadUpdate(BaseModel):
    title: str = Field(..., description="The title of the thread")


class ThreadResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    title: str = Field(..., description="The title of the thread")
    created_at: str | None = Field(None, description="The creation timestamp")
    updated_at: str | None = Field(None, description="the last update timestamp")


class ChatRequest(BaseModel):
    message: str = Field(..., description="The reply to the message")
    thread_id: str = Field(..., description="The thread id ")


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
