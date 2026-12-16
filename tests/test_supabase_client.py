"""Supabase Management API client — `run_query` body and endpoint, the project ref
check, and the upstream error with its bounded body.

Transport stubbed (`requests.request` patched): no network, no real token.
"""
import json

import pytest

from oto.tools.common import UpstreamHTTPError
from oto.tools.supabase import client as sb


class _Resp:
    def __init__(self, payload=None, status_code=200):
        self.status_code = status_code
        self._payload = payload
        self.content = json.dumps(payload).encode() if payload is not None else b""
        self.text = self.content.decode()
        self.headers = {"content-type": "application/json"}
        self.request = None

    def json(self):
        return self._payload


REF = "abcdefghijklmnopqrst"


class _Calls(list):
    reply = None


@pytest.fixture
def calls(monkeypatch):
    seen = _Calls()

    def fake(method, url, **kw):
        seen.append((method, url, kw))
        return seen.reply

    seen.reply = _Resp([])
    monkeypatch.setattr(sb.requests, "request", fake)
    return seen


def test_run_query_posts_query_and_parameters(calls):
    calls.reply = _Resp([{"id": 1}])
    rows = sb.run_query(REF, "insert into t (a) values ($1) returning *", parameters=["x"],
                        token="sbp_x")
    assert rows == [{"id": 1}]
    method, url, kw = calls[0]
    assert method == "POST"
    assert url == f"https://api.supabase.com/v1/projects/{REF}/database/query"
    assert kw["json"] == {"query": "insert into t (a) values ($1) returning *",
                          "parameters": ["x"], "disable_statement_timeout": False}
    assert kw["headers"]["Authorization"] == "Bearer sbp_x"
    assert kw["allow_redirects"] is False


def test_run_query_sends_statement_timeout_kept_by_default(calls):
    """Supabase lifts the statement timeout when the field is omitted: it is always sent."""
    sb.run_query(REF, "select 1", token="t")
    assert calls[0][2]["json"]["disable_statement_timeout"] is False
    sb.run_query(REF, "select 1", disable_statement_timeout=True, token="t")
    assert calls[1][2]["json"]["disable_statement_timeout"] is True


def test_run_query_read_only_uses_read_only_endpoint_and_empty_body(calls):
    calls.reply = _Resp(None)
    assert sb.run_query(REF, "select 1 from public.t", read_only=True, token="t") == []
    method, url, kw = calls[0]
    assert method == "POST"
    assert url == f"https://api.supabase.com/v1/projects/{REF}/database/query/read-only"
    assert kw["json"] == {"query": "select 1 from public.t", "disable_statement_timeout": False}


@pytest.mark.parametrize("ref", [
    "abc", "ABCDEFGHIJKLMNOPQRST", "abcdefghijklmnopqrs1", "abcdefghijklmnopqrstu",
    "abcdefghijklmnopqrs/", "../abcdefghijklmnopqr", "abcdefghijklmnopqrst\n", "", None,
])
def test_invalid_project_ref_refused_before_any_call(calls, ref):
    with pytest.raises(ValueError, match="project_ref"):
        sb.run_query(ref, "select 1", token="t")
    with pytest.raises(ValueError, match="project_ref"):
        sb.get_auth_config(ref, token="t")
    with pytest.raises(ValueError, match="project_ref"):
        sb.query_logs(ref, token="t")
    assert calls == []


def test_sql_error_keeps_postgres_message(calls):
    calls.reply = _Resp({"message": 'relation "nope" does not exist'}, status_code=400)
    with pytest.raises(UpstreamHTTPError) as e:
        sb.run_query(REF, "select * from nope", token="t")
    assert e.value.status_code == 400
    assert e.value.body == {"message": 'relation "nope" does not exist'}


def test_error_body_bounded_and_marked_truncated(calls):
    calls.reply = _Resp({"message": "x" * 10_000}, status_code=400)
    with pytest.raises(UpstreamHTTPError) as e:
        sb.run_query(REF, "select 1", token="t")
    body = e.value.body
    assert isinstance(body, str)
    assert body.startswith('{"message": "xxx')
    full = len(json.dumps({"message": "x" * 10_000}).encode())
    assert body.endswith(f"… [truncated: {full} bytes, 2048 kept]")
    assert len(body.encode()) < sb._ERROR_BODY_MAX + 100
    assert len(str(e.value)) < sb._ERROR_BODY_MAX + 200


def test_error_body_truncation_keeps_valid_utf8(calls):
    class _Text(_Resp):
        def json(self):
            raise ValueError("not JSON")

    reply = _Text(status_code=500)
    reply.text = "a" + "é" * 3000  # 6001 bytes: the 2048-byte cut falls inside an « é »
    calls.reply = reply
    with pytest.raises(UpstreamHTTPError) as e:
        sb.run_query(REF, "select 1", token="t")
    assert e.value.body == "a" + "é" * 1023 + "… [truncated: 6001 bytes, 2048 kept]"
