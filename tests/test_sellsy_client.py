"""Contrat du client Sellsy (API v2, OAuth2 client_credentials).

Mocke `requests.Session.request` / `.post` : vérifie le flux de jeton (frappe,
cache mémoire, ré-auth sur 401), l'encodage PHP des paramètres de liste
(`field[]`, `embed[]`) et la pagination « seek ».
"""
from __future__ import annotations

import pytest

from oto.tools.common.errors import UpstreamHTTPError
from oto.tools.sellsy import client as sc


class _Resp:
    def __init__(self, status_code: int, body, headers=None):
        self.status_code = status_code
        self._body = body
        self.content = b"x"
        self.text = str(body)
        self.headers = headers or {}

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def _clear_token_cache():
    sc._TOKEN_CACHE.clear()
    yield
    sc._TOKEN_CACHE.clear()


@pytest.fixture()
def capture(monkeypatch):
    """Auth toujours OK, appels API capturés (dernier appel + compteur d'auth)."""
    seen = {"auth_calls": 0, "calls": []}

    def fake_post(self, url, **kwargs):
        seen["auth_calls"] += 1
        seen["auth_body"] = kwargs.get("json")
        return _Resp(200, {"access_token": "tok-1", "expires_in": 86400,
                           "token_type": "Bearer"})

    def fake_request(self, method, url, **kwargs):
        seen["calls"].append({"method": method, "url": url, **kwargs})
        seen.update(method=method, url=url, kwargs=kwargs)
        return _Resp(200, {"data": [], "pagination": {"total": 0}})

    monkeypatch.setattr(sc.requests.Session, "post", fake_post)
    monkeypatch.setattr(sc.requests.Session, "request", fake_request)
    return seen


def _client():
    return sc.SellsyClient(client_id="id-1", client_secret="secret-1")


# --- auth ---------------------------------------------------------------------

def test_token_is_minted_with_client_credentials(capture):
    _client().list_records("companies")

    assert capture["auth_body"] == {"grant_type": "client_credentials",
                                    "client_id": "id-1",
                                    "client_secret": "secret-1"}
    assert capture["kwargs"]["headers"]["Authorization"] == "Bearer tok-1"


def test_token_is_reused_across_client_instances(capture):
    """Chaque appel MCP construit un client neuf : sans cache, une frappe de jeton
    par appel (et le quota d'auth Sellsy avec)."""
    _client().list_records("companies")
    _client().list_records("invoices")

    assert capture["auth_calls"] == 1


def test_token_cache_is_keyed_by_credentials(capture):
    """Deux comptes dans le même processus ⟹ deux jetons, jamais l'un pour l'autre."""
    _client().list_records("companies")
    sc.SellsyClient(client_id="id-2", client_secret="secret-2").list_records("companies")

    assert capture["auth_calls"] == 2


def test_401_invalidates_the_cached_token_and_retries_once(monkeypatch):
    """Un jeton peut être révoqué avant son expiration annoncée : rejouer une fois
    avec un jeton neuf, plutôt que renvoyer un 401 à l'agent."""
    auth = {"n": 0}
    calls = {"n": 0}

    def fake_post(self, url, **kwargs):
        auth["n"] += 1
        return _Resp(200, {"access_token": f"tok-{auth['n']}", "expires_in": 86400})

    def fake_request(self, method, url, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return _Resp(401, {"error": "invalid_token"})
        return _Resp(200, {"data": [{"id": 1}]})

    monkeypatch.setattr(sc.requests.Session, "post", fake_post)
    monkeypatch.setattr(sc.requests.Session, "request", fake_request)

    assert _client().list_records("companies") == {"data": [{"id": 1}]}
    assert auth["n"] == 2 and calls["n"] == 2


def test_401_twice_surfaces_the_upstream_error(monkeypatch):
    monkeypatch.setattr(sc.requests.Session, "post", lambda self, url, **kw: _Resp(
        200, {"access_token": "tok", "expires_in": 86400}))
    monkeypatch.setattr(sc.requests.Session, "request",
                        lambda self, method, url, **kw: _Resp(401, {"error": "nope"}))

    with pytest.raises(UpstreamHTTPError) as e:
        _client().list_records("companies")
    assert e.value.status_code == 401


def test_missing_access_token_in_auth_response_is_explicit(monkeypatch):
    monkeypatch.setattr(sc.requests.Session, "post",
                        lambda self, url, **kw: _Resp(200, {"token_type": "Bearer"}))
    with pytest.raises(ValueError, match="access_token"):
        _client().access_token()


# --- encodage des paramètres --------------------------------------------------

def test_list_uses_php_style_arrays_and_singular_field(capture):
    """`field[]=id` : `fields=` serait ignoré EN SILENCE par Sellsy."""
    _client().list_records("companies", limit=100, order="created",
                           fields=["id", "name"], embed=["smart_tags"])

    params = capture["kwargs"]["params"]
    assert params["field[]"] == ["id", "name"]
    assert params["embed[]"] == ["smart_tags"]
    assert params["limit"] == 100 and params["order"] == "created"
    assert "field" not in params and "fields" not in params


def test_unset_params_are_dropped(capture):
    _client().list_records("companies", limit=10)

    assert set(capture["kwargs"]["params"]) == {"limit"}


def test_booleans_go_as_strings(capture):
    _client().create_record("companies", {"name": "Acme"}, verify=True)

    assert capture["kwargs"]["params"]["verify"] == "true"


def test_search_wraps_filters(capture):
    _client().search_records("invoices", {"status": ["due"]}, limit=50)

    assert capture["method"] == "POST"
    assert capture["url"].endswith("/v2/invoices/search")
    assert capture["kwargs"]["json"] == {"filters": {"status": ["due"]}}


def test_search_without_filters_sends_an_empty_object(capture):
    _client().search_records("invoices")

    assert capture["kwargs"]["json"] == {"filters": {}}


def test_resource_name_is_validated():
    with pytest.raises(ValueError, match="resource"):
        _client().list_records("../accounts")


# --- verbes -------------------------------------------------------------------

def test_crud_paths(capture):
    c = _client()
    c.get_record("companies", 42)
    assert capture["url"].endswith("/v2/companies/42") and capture["method"] == "GET"

    c.update_record("companies", 42, {"name": "Acme"})
    assert capture["method"] == "PUT" and capture["kwargs"]["json"] == {"name": "Acme"}

    c.delete_record("companies", 42)
    assert capture["method"] == "DELETE"

    c.patch_record("opportunities", 7, {"status": "won"})
    assert capture["method"] == "PATCH" and capture["url"].endswith("/opportunities/7")
    assert capture["kwargs"]["params"] == {"only[]": ["status"]}


def test_sub_resources_and_actions(capture):
    c = _client()
    c.list_sub("invoices", 9, "payments")
    assert capture["url"].endswith("/v2/invoices/9/payments")

    c.act("invoices", 9, "validate", payload={"date": "2026-08-05"})
    assert capture["method"] == "POST" and capture["url"].endswith("/invoices/9/validate")

    c.act("estimates", 3, "status", payload={"status": "sent"}, method="PUT")
    assert capture["method"] == "PUT" and capture["url"].endswith("/estimates/3/status")

    c.act("companies", 4, "convert")
    assert capture["method"] == "POST" and capture["kwargs"]["json"] == {}

    c.set_custom_fields("companies", 42, [{"id": 12, "value": "x"}])
    assert capture["kwargs"]["json"] == {"custom_fields": [{"id": 12, "value": "x"}]}

    c.link_contact_to_company(42, 7)
    assert capture["url"].endswith("/companies/42/contacts/7")

    c.global_search("acme", types=["company", "contact"])
    assert capture["url"].endswith("/v2/search")
    assert capture["kwargs"]["params"]["type[]"] == ["company", "contact"]


# --- pagination « seek » ------------------------------------------------------

def test_list_all_follows_the_seek_cursor(monkeypatch):
    pages = [
        _Resp(200, {"data": [{"id": 1}], "pagination": {"total": 3, "offset": "cur-1"}}),
        _Resp(200, {"data": [{"id": 2}], "pagination": {"total": 3, "offset": "cur-2"}}),
        _Resp(200, {"data": [{"id": 3}], "pagination": {"total": 3, "offset": "cur-3"}}),
    ]
    seen = []

    monkeypatch.setattr(sc.requests.Session, "post", lambda self, url, **kw: _Resp(
        200, {"access_token": "tok", "expires_in": 86400}))

    def fake_request(self, method, url, **kwargs):
        seen.append((kwargs.get("params") or {}).get("offset"))
        return pages[len(seen) - 1]

    monkeypatch.setattr(sc.requests.Session, "request", fake_request)

    out = _client().list_all("companies", max_pages=5)
    assert [r["id"] for r in out["data"]] == [1, 2, 3]
    assert seen == [None, "cur-1", "cur-2"]
    assert out["pages"] == 3 and out["truncated"] is False


def test_list_all_reports_truncation(monkeypatch):
    monkeypatch.setattr(sc.requests.Session, "post", lambda self, url, **kw: _Resp(
        200, {"access_token": "tok", "expires_in": 86400}))
    monkeypatch.setattr(sc.requests.Session, "request",
                        lambda self, method, url, **kw: _Resp(
                            200, {"data": [{"id": 1}],
                                  "pagination": {"total": 999, "offset": "cur"}}))

    out = _client().list_all("companies", max_pages=2)
    assert out["pages"] == 2 and out["truncated"] is True


def test_list_all_switches_to_search_when_filtered(capture):
    _client().list_all("invoices", filters={"status": ["due"]}, max_pages=1)

    assert capture["method"] == "POST" and capture["url"].endswith("/invoices/search")


# --- quotas -------------------------------------------------------------------

def test_remaining_quota_is_exposed(monkeypatch):
    monkeypatch.setattr(sc.requests.Session, "post", lambda self, url, **kw: _Resp(
        200, {"access_token": "tok", "expires_in": 86400}))
    monkeypatch.setattr(sc.requests.Session, "request",
                        lambda self, method, url, **kw: _Resp(
                            200, {"data": []},
                            headers={"X-Quota-Remaining-By-Minute": "42",
                                     "X-Quota-Remaining-By-Day": "1000"}))

    c = _client()
    c.list_records("companies")
    assert c.last_quota == {"minute": 42, "day": 1000}


def test_une_307_du_serveur_de_jetons_n_emporte_pas_le_secret(monkeypatch):
    """Un 307/308 rejouerait le corps (client_secret) vers l'hôte du `Location` :
    la réponse 3xx est refusée, jamais suivie, et rien ne part vers l'API."""
    from oto.tools.http import RedirectRefused
    seen = {"api": 0}

    def fake_post(self, url, **kwargs):
        seen["kw"] = kwargs
        return _Resp(307, None, headers={"Location": "https://ailleurs.test/token?client_secret=SECRET#f"})

    def fake_request(self, method, url, **kwargs):
        seen["api"] += 1
        return _Resp(200, {"data": []})

    monkeypatch.setattr(sc.requests.Session, "post", fake_post)
    monkeypatch.setattr(sc.requests.Session, "request", fake_request)
    with pytest.raises(RedirectRefused) as e:
        _client().list_records("companies")
    assert seen["kw"]["allow_redirects"] is False
    assert e.value.location == "https://ailleurs.test/token"
    assert "SECRET" not in str(e.value) and seen["api"] == 0


# --- chemins de ressource -----------------------------------------------------

@pytest.mark.parametrize("path", ["opportunities/pipelines/5/steps", "companies/42/contacts",
                                  "credit-notes", "opportunities/pipelines"])
def test_resource_accepts_numeric_id_segments(path):
    assert sc.SellsyClient._resource(path) == path


@pytest.mark.parametrize("path", ["5/steps", "opportunities//steps", "opportunities/../x",
                                  "opportunities/5/", "/companies", "companies/5.1",
                                  "companies/5a", "companies?x=1", ""])
def test_resource_still_refuses_escapes(path):
    with pytest.raises(ValueError):
        sc.SellsyClient._resource(path)


def test_ref_steps_path_goes_through(capture):
    _client().list_records("opportunities/pipelines/5/steps", limit=10)
    assert capture["url"].endswith("/v2/opportunities/pipelines/5/steps")


# --- jeton d'un consentement (authorization code) ------------------------------

def _seq(monkeypatch, responses):
    """`Session.request` rend `responses` dans l'ordre ; renvoie la liste des appels."""
    calls = []
    it = iter(responses)

    def fake_request(self, method, url, **kwargs):
        calls.append({"method": method, "url": url, **kwargs})
        return next(it)

    monkeypatch.setattr(sc.requests.Session, "request", fake_request)
    return calls


def _no_token_endpoint(monkeypatch):
    def boom(self, *a, **k):
        raise AssertionError("no client_credentials call with an access token")
    monkeypatch.setattr(sc.requests.Session, "post", boom)


def _fast(c, now=1000.5):
    slept = []
    c._sleep = slept.append
    c._clock = lambda: now
    c._rand = lambda: 0.0
    return slept


def test_access_token_is_used_as_bearer_without_client_credentials(monkeypatch):
    _no_token_endpoint(monkeypatch)
    calls = _seq(monkeypatch, [_Resp(200, {"data": []})])
    c = sc.SellsyClient(access_token="at-1")
    c.list_records("companies")
    assert calls[0]["headers"]["Authorization"] == "Bearer at-1"


def test_401_with_access_token_renews_through_the_callback_once(monkeypatch):
    _no_token_endpoint(monkeypatch)
    calls = _seq(monkeypatch, [_Resp(401, {"error": "expired"}), _Resp(200, {"ok": 1})])
    renewed = []

    def renew(old):
        renewed.append(old)
        return "at-2"

    c = sc.SellsyClient(access_token="at-1", renew_token=renew)
    assert c.request("GET", "teams") == {"ok": 1}
    assert renewed == ["at-1"]
    assert [x["headers"]["Authorization"] for x in calls] == ["Bearer at-1", "Bearer at-2"]


def test_401_with_access_token_and_no_callback_surfaces(monkeypatch):
    _no_token_endpoint(monkeypatch)
    calls = _seq(monkeypatch, [_Resp(401, {"error": "expired"})])
    with pytest.raises(UpstreamHTTPError) as e:
        sc.SellsyClient(access_token="at-1").request("GET", "teams")
    assert e.value.status_code == 401 and len(calls) == 1


def test_client_credentials_still_required_without_access_token():
    from oto.tools.common.credentials import MissingCredential
    with pytest.raises(MissingCredential):
        sc.SellsyClient()


# --- 429 et 5xx ------------------------------------------------------------------

def test_429_with_retry_after_waits_that_long(monkeypatch):
    calls = _seq(monkeypatch, [_Resp(429, {}, {"Retry-After": "2"}), _Resp(200, {"ok": 1})])
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c)
    assert c.request("GET", "companies") == {"ok": 1}
    assert slept == [2.0] and len(calls) == 2


def test_429_second_quota_waits_to_the_next_second(monkeypatch):
    _seq(monkeypatch, [_Resp(429, {}, {"X-Quota-Remaining-By-Second": "0",
                                       "X-Quota-Remaining-By-Minute": "50"}),
                       _Resp(200, {"ok": 1})])
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c, now=1000.5)
    c.request("POST", "companies", json={"name": "x"})   # a 429 is retried for a POST too
    assert slept == [pytest.approx(0.75)]


def test_429_minute_quota_waits_to_the_minute_boundary(monkeypatch):
    _seq(monkeypatch, [_Resp(429, {}, {"X-Quota-Remaining-By-Second": "3",
                                       "X-Quota-Remaining-By-Minute": "0"}),
                       _Resp(200, {"ok": 1})])
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c, now=1200 + 50.0)   # 10 s before the minute ends
    c.request("GET", "companies")
    assert slept == [pytest.approx(10.25)]


def test_429_minute_wait_beyond_budget_fails_fast_with_retry_after(monkeypatch):
    calls = _seq(monkeypatch, [_Resp(429, {}, {"X-Quota-Remaining-By-Minute": "0"})])
    c = sc.SellsyClient(access_token="t", retry=sc.RetryPolicy(max_total_wait=5))
    slept = _fast(c, now=1200 + 10.0)   # 50 s to go
    with pytest.raises(sc.SellsyQuotaExhausted) as e:
        c.request("GET", "companies")
    assert slept == [] and len(calls) == 1
    assert e.value.status_code == 429 and e.value.window == "minute"
    assert e.value.retry_after == pytest.approx(50.25)


@pytest.mark.parametrize("window", ["Day", "Month"])
def test_429_day_or_month_quota_is_never_retried(monkeypatch, window):
    calls = _seq(monkeypatch, [_Resp(429, {}, {f"X-Quota-Remaining-By-{window}": "0",
                                               "X-Quota-Remaining-By-Second": "0"})])
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c)
    with pytest.raises(sc.SellsyQuotaExhausted) as e:
        c.request("GET", "companies")
    assert slept == [] and len(calls) == 1
    assert e.value.window == window.lower()
    assert ("daily" if window == "Day" else "monthly") in str(e.value)


def test_429_without_headers_backs_off_exponentially_then_gives_up(monkeypatch):
    calls = _seq(monkeypatch, [_Resp(429, {})] * 4)
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c)
    with pytest.raises(sc.SellsyQuotaExhausted):
        c.request("GET", "companies")
    assert len(calls) == 4               # max_attempts
    assert slept == [0.5, 1.0, 2.0]      # base 0.5, doubling, no jitter (rand=0)


def test_jitter_adds_at_most_half_the_delay(monkeypatch):
    _seq(monkeypatch, [_Resp(503, {}), _Resp(200, {})])
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c)
    c._rand = lambda: 0.999
    c.request("GET", "companies")
    assert 0.5 < slept[0] < 0.75


def test_total_wait_is_bounded_across_requests_of_one_client(monkeypatch):
    _seq(monkeypatch, [_Resp(429, {}, {"Retry-After": "4"}), _Resp(200, {}),
                       _Resp(429, {}, {"Retry-After": "4"})])
    c = sc.SellsyClient(access_token="t", retry=sc.RetryPolicy(max_total_wait=6))
    slept = _fast(c)
    c.request("GET", "companies")
    with pytest.raises(sc.SellsyQuotaExhausted):
        c.request("GET", "companies")    # 4 s more would overrun the 6 s budget
    assert slept == [4.0] and c.waited == 4.0


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
@pytest.mark.parametrize("status", [502, 503, 504])
def test_5xx_on_idempotent_request_is_retried(monkeypatch, method, status):
    calls = _seq(monkeypatch, [_Resp(status, {}), _Resp(200, {"ok": 1})])
    c = sc.SellsyClient(access_token="t")
    _fast(c)
    assert c.request(method, "companies/1") == {"ok": 1}
    assert len(calls) == 2


@pytest.mark.parametrize("status", [502, 503, 504])
def test_5xx_on_creating_post_is_not_replayed(monkeypatch, status):
    calls = _seq(monkeypatch, [_Resp(status, {})])
    c = sc.SellsyClient(access_token="t")
    slept = _fast(c)
    with pytest.raises(UpstreamHTTPError) as e:
        c.create_record("companies", {"name": "x"})
    assert e.value.status_code == status and len(calls) == 1 and slept == []


def test_5xx_on_search_post_is_retried_as_a_read(monkeypatch):
    calls = _seq(monkeypatch, [_Resp(503, {}), _Resp(200, {"data": []})])
    c = sc.SellsyClient(access_token="t")
    _fast(c)
    c.search_records("companies", {"name": "acme"})
    assert [x["method"] for x in calls] == ["POST", "POST"]


def test_500_is_not_retried(monkeypatch):
    calls = _seq(monkeypatch, [_Resp(500, {})])
    c = sc.SellsyClient(access_token="t")
    _fast(c)
    with pytest.raises(UpstreamHTTPError):
        c.request("GET", "companies")
    assert len(calls) == 1


def test_5xx_retries_are_bounded(monkeypatch):
    calls = _seq(monkeypatch, [_Resp(503, {})] * 10)
    c = sc.SellsyClient(access_token="t")
    _fast(c)
    with pytest.raises(UpstreamHTTPError) as e:
        c.request("GET", "companies")
    assert e.value.status_code == 503 and len(calls) == 4
