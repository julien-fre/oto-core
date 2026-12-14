"""Supabase Management API client — `run_query` body and the upstream error.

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
    rows = sb.run_query("abc", "insert into t (a) values ($1) returning *", parameters=["x"],
                        token="sbp_x")
    assert rows == [{"id": 1}]
    method, url, kw = calls[0]
    assert method == "POST"
    assert url == "https://api.supabase.com/v1/projects/abc/database/query"
    assert kw["json"] == {"query": "insert into t (a) values ($1) returning *",
                          "parameters": ["x"]}
    assert kw["headers"]["Authorization"] == "Bearer sbp_x"
    assert kw["allow_redirects"] is False


def test_run_query_read_only_flag_and_empty_body(calls):
    calls.reply = _Resp(None)
    assert sb.run_query("abc", "select 1", read_only=True, token="t") == []
    assert calls[0][2]["json"] == {"query": "select 1", "read_only": True}


def test_sql_error_keeps_postgres_message(calls):
    calls.reply = _Resp({"message": 'relation "nope" does not exist'}, status_code=400)
    with pytest.raises(UpstreamHTTPError) as e:
        sb.run_query("abc", "select * from nope", token="t")
    assert e.value.status_code == 400
    assert "does not exist" in str(e.value.body)
