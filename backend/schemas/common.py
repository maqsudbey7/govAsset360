from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

T = TypeVar("T")


class Input(BaseModel):
    """Request bodies reject unknown fields, so e.g. organization_id cannot be smuggled in."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


def _password_policy(value: str) -> str:
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("Password must contain at least one letter and one digit")
    return value


# Passwords are never whitespace-stripped.
NewPassword = Annotated[
    str,
    StringConstraints(strip_whitespace=False),
    Field(min_length=12, max_length=128),
    AfterValidator(_password_policy),
]
Password = Annotated[str, StringConstraints(strip_whitespace=False), Field(min_length=1, max_length=128)]
Name = Annotated[str, Field(min_length=2, max_length=200)]
Code = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_\-./]+$")]
