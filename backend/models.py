import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class EvidenceField(StrictModel):
    value: str | None
    page: int | None
    evidence: str | None


class BillExtraction(StrictModel):
    document_type: Literal['electricity_bill', 'other', 'uncertain']
    multiple_supplies: bool
    full_name: EvidenceField
    address: EvidenceField
    postal_code: EvidenceField
    city: EvidenceField
    supply_number: EvidenceField
    mailing_address: str | None
    warnings: list[str]


FORM_FIELDS = ('full_name', 'address', 'postal_code', 'city', 'supply_number')


def normalized_supply(value: str) -> str:
    return re.sub(r'[\s-]', '', value)


class Submission(StrictModel):
    request_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    full_name: str = Field(min_length=2, max_length=200)
    address: str = Field(min_length=2, max_length=250)
    postal_code: str = Field(pattern=r'^[0-9]{5}$')
    city: str = Field(min_length=2, max_length=150)
    supply_number: str = Field(min_length=8, max_length=30)
    confirmed: Literal[True]

    @field_validator('full_name', 'address', 'postal_code', 'city', 'supply_number', mode='before')
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator('supply_number')
    @classmethod
    def validate_supply(cls, value):
        # Structural check only; not a claim that the supply exists in DEDDIE.
        if not re.fullmatch(r'[0-9\s-]+', value) or not 8 <= len(normalized_supply(value)) <= 12:
            raise ValueError('Ο αριθμός παροχής πρέπει να περιέχει 8–12 ψηφία.')
        return value
