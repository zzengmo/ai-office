from typing import Annotated
from pydantic import BaseModel, ConfigDict, StringConstraints, Field

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Money = Annotated[int, Field(ge=0)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Customer(Record):
    persona: Text
    brand_message: Text
