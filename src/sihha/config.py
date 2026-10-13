"""Application configuration.

Every value is environment-driven: pydantic-settings reads `SIHHA_*`
environment variables, then a local `.env` file. Nothing sensitive is ever
defaulted in this file.

Where this fits: every script that runs the pipeline, exports or publishes
results starts with `get_settings()`. The three safety
switches live here: `data_source` (which corpus is running, and so what is
allowed), `surrogate_salt` (refuses real data on the public default), and
`llm_endpoint`, which `llm/client.py` checks before any text is sent.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DataSource(StrEnum):
    """Which corpus the pipeline is running against.

    This is not cosmetic. It gates behaviour that carries legal weight -- see
    `Settings.allows_external_inference`.
    """

    SYNTHETIC = "synthetic"
    MIMIC = "mimic"  # deferred for the academic phase; kept so the gate still covers it
    N2C2 = "n2c2"
    # Indiana University chest X-ray reports from NLM Open-i. Their terms forbid
    # sharing outside the research group, so they are restricted like n2c2.
    OPENI = "openi"
    # Anonymised discharge summaries of Brazilian sepsis patients (Harvard
    # Dataverse, CC0). The licence allows anything, but they are real patients'
    # notes, so they are restricted by decision (2026-10-05): self-hosted model
    # only, never in a public demo.
    SEPSIS_BR = "sepsis_br"
    CLIENT = "client"


class Settings(BaseSettings):
    """Every setting, read from `SIHHA_*` environment variables or `.env`."""

    model_config = SettingsConfigDict(
        env_prefix="SIHHA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_source: DataSource = DataSource.SYNTHETIC

    # --- Storage -----------------------------------------------------------
    database_url: str = "postgresql+psycopg://sihha:sihha@localhost:5432/sihha"

    # GCP settings (project, GCS bucket, KMS key) are added when the stages
    # that need them land, rather than sitting here unread.

    # --- De-identification -------------------------------------------------
    # Seeds every surrogate value and each document's date shift. The fallback
    # is public (it is in this repo), and with it anyone could undo a date
    # shift or brute-force a surrogate back to its original, so real data must
    # bring its own. See `surrogate_salt`.
    deid_salt: SecretStr | None = None

    # --- Evaluation gates --------------------------------------------------
    deid_recall_gate: float = 0.99
    extraction_f1_gate: float = 0.85
    # Most medication and condition quotes that may be absent from their note.
    # Each fact being traced to the note's own words is what the product claims;
    # the 2026-10-12 run had 1 such quote in 2,714.
    extraction_unlocated_gate: float = 0.01
    # Matches the best published baseline on UCI Diabetes 130-US Hospitals
    # (XGBoost, 0.667). The earlier 0.70 assumed MIMIC-IV features.
    readmission_auc_gate: float = 0.66

    # --- Model inference ---------------------------------------------------
    # Opt-in, and refused outright for DUA-governed corpora regardless of value.
    allow_external_llm_api: bool = Field(default=False)

    # OpenAI-compatible endpoint serving MedGemma, e.g.
    # "https://medgemma-xyz.a.run.app/v1" or "http://localhost:11434/v1".
    # Deliberately no default: which host may receive clinical text is decided
    # per environment, never inherited. See `sihha.llm.client.check_endpoint`.
    llm_endpoint: str | None = None
    # The one Cloud Run host `llm_endpoint` may name, e.g. "medgemma-xyz.a.run.app".
    # Every Cloud Run service shares the run.app domain, other people's included,
    # so with this unset no *.run.app address is accepted and a typo in the
    # endpoint cannot reach a stranger's service. The localhost proxy in
    # deploy/medgemma/deploy.sh needs nothing here.
    cloud_run_host: str | None = None
    # The name Ollama serves MedGemma under (deploy/medgemma/Dockerfile).
    llm_model: str = "sihha-medgemma"
    # 0.0 so a document and model version always give the same output (FR-23).
    llm_temperature: float = 0.0
    # 4096 truncated 3 of 20 synthetic discharge summaries, and truncated JSON
    # is discarded whole, so those notes scored zero. The dense notes, not the
    # long ones, were the ones that overflowed.
    llm_max_tokens: int = 8192
    # A Cloud Run cold start loads the weights before the first token.
    llm_timeout_seconds: float = 180.0
    # Bearer key for the inference server. SecretStr keeps it out of reprs,
    # logs and tracebacks.
    llm_api_key: SecretStr | None = None
    # Applied to the extraction calls only, not code selection. MedGemma loops
    # on real notes, filling a list with one quote; 0.3 was the one setting that
    # improved every synthetic measure (eval/loop_experiment/results-2026-10-05.txt).
    # On its own it turns runs into cycles, so the extraction guard still runs.
    extraction_frequency_penalty: float = 0.3

    @field_validator(
        "deid_recall_gate",
        "extraction_f1_gate",
        "extraction_unlocated_gate",
        "readmission_auc_gate",
    )
    @classmethod
    def _unit_interval(cls, v: float) -> float:
        """Reject a gate outside 0-1 when settings load."""
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"must be between 0 and 1, got {v}")
        return v

    @field_validator("extraction_frequency_penalty")
    @classmethod
    def _penalty_range(cls, v: float) -> float:
        """Reject a frequency penalty outside 0-2 when settings load."""
        # The OpenAI-compatible API accepts -2 to 2; a negative penalty would
        # encourage repetition, the opposite of why this exists.
        if not 0.0 <= v <= 2.0:
            raise ValueError(f"must be between 0 and 2, got {v}")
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
    def surrogate_salt(self) -> str:
        """The salt de-identification runs with.

        Synthetic runs fall back to the public "sihha", which keeps their output
        identical to every published figure. Any other source must set
        SIHHA_DEID_SALT: no default for real data, the rule `llm_endpoint`
        follows too. An empty value, as `.env.example` leaves it, counts as unset.
        """
        if self.deid_salt is not None and self.deid_salt.get_secret_value():
            return self.deid_salt.get_secret_value()
        if self.data_source is DataSource.SYNTHETIC:
            return "sihha"
        raise ValueError(
            f"set SIHHA_DEID_SALT to run {self.data_source.value} data: "
            "the default salt is public"
        )

    @property
    def is_phi_environment(self) -> bool:
        """Whether real PHI may be present, requiring a signed BAA.

        MIMIC and n2c2 are de-identified corpora -- they are governed by their
        DUAs, not by HIPAA. Only client data triggers HIPAA obligations.
        """
        return self.data_source is DataSource.CLIENT


@lru_cache
def get_settings() -> Settings:
    """The settings, read once per process and reused after that."""
    return Settings()
