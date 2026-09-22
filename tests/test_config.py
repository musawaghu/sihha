"""Tests for the data-use gate in Settings.

`allows_external_inference` is the single point where a DUA violation could
originate in code. The PhysioNet and DBMI agreements prohibit sending their
corpora to third-party services, and the failure is irreversible -- once text
leaves for an external API it has left. So the gate is tested exhaustively
across the config space rather than on the happy path.
"""

from __future__ import annotations

import pytest

from sihha.config import DataSource, Settings


@pytest.mark.parametrize(
    "source", [DataSource.MIMIC, DataSource.N2C2, DataSource.OPENI, DataSource.CLIENT]
)
def test_external_inference_refused_for_restricted_sources_even_when_enabled(source):
    """The opt-in flag must not be able to override a DUA."""
    settings = Settings(data_source=source, allow_external_llm_api=True)
    assert settings.allows_external_inference is False


@pytest.mark.parametrize("source", list(DataSource))
def test_external_inference_refused_by_default(source):
    """Default posture is closed for every source, including synthetic."""
    settings = Settings(data_source=source)
    assert settings.allows_external_inference is False


def test_external_inference_permitted_only_for_synthetic_when_opted_in():
    settings = Settings(data_source=DataSource.SYNTHETIC, allow_external_llm_api=True)
    assert settings.allows_external_inference is True


def test_only_client_data_is_treated_as_phi():
    """MIMIC and n2c2 are de-identified: governed by DUA, not HIPAA.

    Marking them as PHI would be harmless but wrong, and would obscure which
    environments genuinely require a signed BAA.
    """
    assert Settings(data_source=DataSource.CLIENT).is_phi_environment is True
    for source in (DataSource.SYNTHETIC, DataSource.MIMIC, DataSource.N2C2, DataSource.OPENI):
        assert Settings(data_source=source).is_phi_environment is False


@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_threshold_validation_rejects_values_outside_unit_interval(value):
    with pytest.raises(ValueError):
        Settings(deid_recall_gate=value)
