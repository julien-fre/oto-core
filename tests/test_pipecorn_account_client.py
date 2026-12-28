"""PipecornClient, the account's searches, lists and personas (1.3.0), and `advanced_search`: the route, the
body sent (`live: false` always where Pipecorn would default to Sales Navigator), the local refusals."""
import json
from unittest.mock import MagicMock

import pytest

from oto.tools.pipecorn import PipecornClient

BASE = PipecornClient.BASE_URL
ID = "9d8c7b6a-5f4e-4d3c-8b2a-1f0e9d8c7b6a"
HOOK = "https://hooks.example.com/pipecorn"


@pytest.fixture
def client():
    c = PipecornClient(api_key="pc_test_demo")
    r = MagicMock(status_code=200, headers={}, content=b"{}", text="{}")
    r.json.return_value = {}
    c.session.request = MagicMock(return_value=r)
    return c


def _sent(c):
    (method, url), kwargs = c.session.request.call_args
    return method, url, kwargs.get("json")


def test_list_searches_pages_and_writes_booleans_lowercase(client):
    client.list_searches(enriched=False, per_page=50, cursor="WyIyMDI2Il0")
    assert _sent(client) == ("GET", f"{BASE}/searches?enriched=false&per_page=50&cursor=WyIyMDI2Il0", None)
    client.list_searches()
    assert _sent(client)[1] == f"{BASE}/searches"


@pytest.mark.parametrize("kwargs", [{"per_page": 501}, {"page": 0}, {"cursor": "a/b"}, {"enriched": "no"}])
def test_list_searches_refuses_a_bad_page(client, kwargs):
    with pytest.raises(ValueError):
        client.list_searches(**kwargs)
    client.session.request.assert_not_called()


def test_update_search_lead_status(client):
    client.update_search_lead_status(ID, lead_ids=[ID, ID], status="disqualified", reason=" Not ICP ")
    assert _sent(client) == ("PATCH", f"{BASE}/searches/{ID}/leads/status",
                             {"lead_ids": [ID], "status": "disqualified", "reason": "Not ICP"})


@pytest.mark.parametrize("kwargs", [{"lead_ids": [], "status": "qualified"},
                                    {"lead_ids": [ID] * 1001, "status": "qualified"},
                                    {"lead_ids": ["../x"], "status": "qualified"},
                                    {"lead_ids": [ID], "status": "maybe"}])
def test_update_search_lead_status_refuses(client, kwargs):
    with pytest.raises(ValueError):
        client.update_search_lead_status(ID, **kwargs)
    client.session.request.assert_not_called()


def test_delete_search_and_a_path_that_cannot_be_reshaped(client):
    client.delete_search(ID)
    assert _sent(client) == ("DELETE", f"{BASE}/searches/{ID}", None)
    with pytest.raises(ValueError):
        client.delete_search("../personas")


def test_lists(client):
    client.list_lists(page=2)
    assert _sent(client) == ("GET", f"{BASE}/lists?page=2", None)
    client.create_list(name=" Targets ", companies=[{"name": "Example", "domain": "example.com",
                                                      "country_code": "FR"}])
    assert _sent(client) == ("POST", f"{BASE}/lists", {
        "name": "Targets", "companies": [{"name": "Example", "domain": "example.com", "country_code": "FR"}],
        "live": False})
    client.update_list(ID, companies=[{"name": "Other"}], webhook_url=HOOK)
    assert _sent(client) == ("PUT", f"{BASE}/lists/{ID}",
                             {"companies": [{"name": "Other"}], "webhook_url": HOOK, "live": False})


@pytest.mark.parametrize("companies", [[], [{"domain": "example.com"}], [{"name": "x", "country_code": "fr"}],
                                       [{"name": "x", "employees": 3}], {"name": "x"}])
def test_create_list_refuses_bad_companies(client, companies):
    with pytest.raises(ValueError):
        client.create_list(name="x", companies=companies)
    client.session.request.assert_not_called()


def test_personas(client):
    client.list_personas()
    assert _sent(client) == ("GET", f"{BASE}/personas", None)
    client.get_persona(ID)
    assert _sent(client) == ("GET", f"{BASE}/personas/{ID}", None)
    client.create_persona(name="VP Eng", job_titles=["CTO", "CTO"], company_size=["Self-employed"],
                          ai_expand_job_titles=True, job_title_languages=["fr"])
    assert _sent(client) == ("POST", f"{BASE}/personas", {
        "name": "VP Eng", "job_titles": ["CTO"], "ai_expand_job_titles": True, "job_title_languages": ["fr"],
        "company_size": ["Self-employed"]})
    client.update_persona(ID, excluded_job_titles=[])
    assert _sent(client) == ("PUT", f"{BASE}/personas/{ID}", {"excluded_job_titles": []})
    client.delete_persona(ID)
    assert _sent(client) == ("DELETE", f"{BASE}/personas/{ID}", None)


@pytest.mark.parametrize("call", [
    lambda c: c.create_persona(name="x", job_titles=[]),
    lambda c: c.create_persona(name="x", job_titles=["a"], job_title_languages=["ru"]),
    lambda c: c.create_persona(name="x", job_titles=["a"], company_size=["50-200"]),
    lambda c: c.update_persona(ID),
])
def test_personas_refuse(client, call):
    with pytest.raises(ValueError):
        call(client)
    client.session.request.assert_not_called()


def test_advanced_search_runs_on_the_database(client):
    client.advanced_search(webhook_url=HOOK, persona_id=ID, included_locations=["country:fr"],
                           years_in_current_position=["3"], included_companies=[1441], limit=50)
    method, url, body = _sent(client)
    assert (method, url) == ("POST", f"{BASE}/leads/advanced_search")
    assert body == {"webhook_url": HOOK, "included_locations": ["country:fr"], "persona_id": ID,
                    "included_companies": ["1441"], "years_in_current_position": ["3"], "limit": 50,
                    "live": False}
    assert json.dumps(body)


@pytest.mark.parametrize("kwargs", [
    {},                                                    # no filter
    {"persona_id": ID, "job_titles": ["a"]},               # a persona brings its titles
    {"job_titles": ["a"], "limit": 2501},
    {"company_size": ["50-200"]},
    {"included_companies": ["acme"]},
])
def test_advanced_search_refuses(client, kwargs):
    with pytest.raises(ValueError):
        client.advanced_search(webhook_url=HOOK, **kwargs)
    client.session.request.assert_not_called()
