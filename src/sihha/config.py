"""Application configuration.

Every value is environment-driven. Secrets resolve from Secret Manager in
deployed environments; nothing sensitive is ever defaulted in this file.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    DEV = "dev"
    PILOT = "pilot"


class DataSource(StrEnum):
    """Which corpus the pipeline is running against.

    This is not cosmetic. It gates behaviour that carries legal weight -- see
    `Settings.allows_external_inference`.
    """

    SYNTHETIC = "synthetic"
    MIMIC = "mimic"
    N2C2 = "n2c2"
    CLIENT = "client"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SIHHA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Environment = Environment.LOCAL
    data_source: DataSource = DataSource.SYNTHETIC

    # --- Storage -----------------------------------------------------------
    database_url: str = "postgresql+psycopg://sihha:sihha@localhost:5432/sihha"

    # GCP settings (project, GCS bucket, KMS key) are added when the stages
    # that need them land, rather than sitting here unread.

    # --- Pipeline gates ----------------------------------------------------
    # Below this score a code mapping goes to the review queue rather than
    # being written as a resolved concept (FR-11).
    mapping_confidence_threshold: float = 0.85
    # Documents exceeding this budget are flagged; the NFR target is 30s.
    max_processing_seconds: float = 30.0

    # --- Evaluation gates --------------------------------------------------
    deid_recall_gate: float = 0.99
    extraction_f1_gate: float = 0.85
    readmission_auc_gate: float = 0.70

    # --- Model inference ---------------------------------------------------
    # Opt-in, and refused outright for DUA-governed corpora regardless of value.
    allow_external_llm_api: bool = Field(default=False)

    @field_validator("mapping_confidence_threshold", "deid_recall_gate", "extraction_f1_gate")
    @classmethod
    def _unit_interval(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"must be between 0 and 1, got {v}")
        return v

    @property
    def allows_external_inference(self) -> bool:
        """Whether text may be sent to a third-party inference API.

        The PhysioNet Credentialed Data Use Agreement prohibits sharing MIMIC
        with third parties, including sending it through externally hosted
        model APIs; PhysioNet's guidance strongly recommends locally deployed
        models instead. n2c2 carries an equivalent restriction, and client data
        is PHI under a BAA.

        So this returns True only for synthetic data, and only when explicitly
        enabled. It is a hard gate rather than a warning because the failure is
        not recoverable -- once text leaves for a third-party service, it has
        left.
        """
        if self.data_source is not DataSource.SYNTHETIC:
            return False
        return self.allow_external_llm_api

    @property
    def is_phi_environment(self) -> bool:
        """Whether real PHI may be present, requiring a signed BAA.

        MIMIC and n2c2 are de-identified corpora -- they are governed by their
        DUAs, not by HIPAA. Only client data triggers HIPAA obligations.
        """
        return self.data_source is DataSource.CLIENT


@lru_cache
def get_settings() -> Settings:
    return Settings()
