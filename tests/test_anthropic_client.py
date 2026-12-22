"""Client Anthropic Admin : la clé `x-api-key` ne suit jamais une redirection.

Aucun réseau : le transport est doublé."""
from __future__ import annotations

import pytest

from oto.tools.anthropic import client as mod

class _Redirige:
    """Une 3xx vers un autre hôte, dont le `Location` garde la clé en query."""
    status_code = 302
    headers = {"Location": "https://ailleurs.test/v1/x?api_key=SECRET#f"}
    content = b""
    text = ""
    ok = False

    def json(self):
        return {}

    def raise_for_status(self):
        return None


def test_une_redirection_est_refusee_jamais_suivie(monkeypatch):
    """La clé part dans un en-tête maison que `requests` ne retire pas sur un changement
    d'hôte : une 3xx est refusée (`RedirectRefused`), jamais suivie ni retentée, et
    sa cible est réduite à schéma, hôte et chemin — jamais sa query."""
    from oto.tools.http.client import RedirectRefused
    vus = []

    def fake(url, **kw):
        vus.append(kw)
        return _Redirige()

    c = mod.AnthropicAdminClient(api_key="k")
    monkeypatch.setattr(mod.requests, "get", fake)
    with pytest.raises(RedirectRefused) as e:
        c._get("/v1/organizations/usage_report/messages")
    assert vus[0]["allow_redirects"] is False
    assert e.value.location == "https://ailleurs.test/v1/x"
    assert "SECRET" not in str(e.value)
    assert len(vus) == 1


@pytest.mark.parametrize("model,cost", [
    ("claude-opus-5-6", 24.0), ("claude-sonnet-5-6", 12.0), ("claude-haiku-5-5", 0.60),
    ("claude-sonnet-5", 12.0), ("claude-opus-4-6", 30.0), ("claude-haiku-4-5-20251001", 6.0),
    ("claude-sonnet-4-20250514", 18.0), ("claude-3-opus-20240229", 90.0),
    ("claude-opus-9", 24.0), ("inconnu", 12.0)])
def test_tarif_d_un_million_de_jetons_dans_chaque_sens(model, cost):
    """Dernier modèle, ancien, daté ou inconnu (le dernier de sa famille, sinon Sonnet)."""
    assert mod._estimate_cost(model, 1_000_000, 1_000_000) == pytest.approx(cost)


def test_lecture_de_cache_au_tarif_du_modele():
    assert mod._estimate_cost("claude-opus-5-6", 0, 0, 1_000_000) == pytest.approx(0.20)
    assert mod._estimate_cost("claude-sonnet-5-6", 0, 0, 1_000_000) == pytest.approx(0.10)
    assert mod._estimate_cost("claude-opus-5", 0, 0, 1_000_000) == pytest.approx(0.50)


def test_prompt_long_se_declare_et_ne_touche_que_haiku_5_5():
    cost = mod.AnthropicAdminClient.estimate_cost
    assert cost("claude-haiku-5-5", 1_000_000, 1_000_000, long_prompt=True) == pytest.approx(3.0)
    assert cost("claude-haiku-5-5", 0, 0, 1_000_000, long_prompt=True) == pytest.approx(0.05)
    assert cost("claude-opus-5-6", 1_000_000, 0, long_prompt=True) == pytest.approx(4.0)
