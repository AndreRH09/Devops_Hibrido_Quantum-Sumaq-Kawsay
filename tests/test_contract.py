from api import ROOT
from api.main import contract


def test_versioned_contract_matches_api():
    """Si falla: `python -m api.main` y revisar el cambio del contrato en el PR."""
    assert (ROOT / "contracts/openapi.json").read_text(encoding="utf-8") == contract()
