import os
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    database_path: Path = Path("data/docsearch.db")
    chunk_size: PositiveInt = 800
    chunk_overlap: Annotated[int, Field(ge=0)] = 120
    max_file_size_bytes: PositiveInt = 5 * 1024 * 1024
    max_files_per_request: PositiveInt = 10
    max_total_upload_bytes: PositiveInt = 20 * 1024 * 1024
    max_query_length: PositiveInt = 500
    max_query_terms: PositiveInt = 32
    default_top_k: PositiveInt = 5
    max_top_k: Annotated[int, Field(ge=1, le=50)] = 50

    @model_validator(mode="after")
    def validate_limits(self) -> Self:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
        if self.default_top_k > self.max_top_k:
            raise ValueError("DEFAULT_TOP_K must be at most MAX_TOP_K.")
        if self.database_path == Path("."):
            raise ValueError("DATABASE_PATH must name a database file.")
        return self

    @classmethod
    def from_env(cls) -> Self:
        values = {
            name: os.environ[name.upper()]
            for name in cls.model_fields
            if name.upper() in os.environ
        }
        return cls.model_validate(values)
