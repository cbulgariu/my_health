from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Only user and assistant: the client can never inject a "system" or "tool" message.
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: Annotated[list[ChatMessage], Field(min_length=1, max_length=20)]

    @model_validator(mode="after")
    def last_is_a_question(self):
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be from the user")
        return self
