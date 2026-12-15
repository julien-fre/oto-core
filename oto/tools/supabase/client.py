"""
Supabase Management API client.

Auth: SUPABASE_ACCESS_TOKEN (Personal Access Token `sbp_...`, created at
https://supabase.com/dashboard/account/tokens), supplied by the consumer.
API docs: https://api.supabase.com

Requires: requests
"""

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

from ..common.credentials import require
from ..common.errors import UpstreamHTTPError

BASE = "https://api.supabase.com"
# Explicit UA: the analytics endpoint returns a Cloudflare 403 (1010) on the
# default python-urllib User-Agent; a non-empty UA gets through.
_UA = "oto-supabase-client/1.0"
# A project ref, as the Management API defines it: 20 lowercase letters.
_PROJECT_REF = re.compile(r"^[a-z]{20}$")
# Bound of the error body kept in `UpstreamHTTPError`: a Postgres error may quote row values.
_ERROR_BODY_MAX = 2048


def _project_path(project_ref: str, rest: str) -> str:
    """`/v1/projects/{ref}{rest}`, after checking that `project_ref` is a project ref."""
    if not isinstance(project_ref, str) or not _PROJECT_REF.fullmatch(project_ref):
        raise ValueError(
            f"invalid Supabase project_ref {project_ref!r}: expected 20 lowercase letters (a-z)"
        )
    return f"/v1/projects/{project_ref}{rest}"


def _bounded_body(resp: Any) -> Any:
    """The error body of `resp` (JSON, else raw text), kept whole up to `_ERROR_BODY_MAX`
    bytes; past that, its text cut at the bound and marked as truncated."""
    try:
        body: Any = resp.json()
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
    except Exception:
        body = text = resp.text or ""
    raw = text.encode("utf-8")
    if len(raw) <= _ERROR_BODY_MAX:
        return body
    kept = raw[:_ERROR_BODY_MAX].decode("utf-8", errors="ignore")
    return f"{kept}… [truncated: {len(raw)} bytes, {_ERROR_BODY_MAX} kept]"


def _headers(token: Optional[str] = None) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {require(token, 'SUPABASE_ACCESS_TOKEN')}",
        "User-Agent": _UA,
        "Accept": "application/json",
    }


def _request(
    method: str,
    path: str,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
) -> Any:
    resp = requests.request(
        method, f"{BASE}{path}", headers=_headers(token),
        params=params, json=json_body, timeout=30, allow_redirects=False,
    )
    # UpstreamHTTPError carries the body, bounded: a SQL error comes back with Postgres's message.
    if resp.status_code >= 400:
        raise UpstreamHTTPError.from_response(resp, service="supabase", body=_bounded_body(resp))
    return resp.json() if resp.content else None


def list_projects(token: Optional[str] = None) -> List[Dict[str, Any]]:
    """List the projects accessible with this PAT."""
    return _request("GET", "/v1/projects", token=token)


def get_auth_config(project_ref: str, token: Optional[str] = None) -> Dict[str, Any]:
    """Auth config of a project (site_url, uri_allow_list, providers, etc.)."""
    return _request("GET", _project_path(project_ref, "/config/auth"), token=token)


def query_logs(
    project_ref: str,
    sql: Optional[str] = None,
    source: str = "auth_logs",
    limit: int = 50,
    minutes: int = 120,
    token: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Query a project's logs (Logflare via the Management API).

    Args:
        project_ref: project ref (e.g. doebdriroupduqpggcsj).
        sql: Logflare SQL query. If None, latest lines of `source`.
        source: log table (auth_logs, edge_logs, function_edge_logs,
                function_logs, postgres_logs, postgrest_logs, storage_logs...).
        limit: number of lines (if sql is None).
        minutes: time window (the API requires an iso_timestamp_* range).

    Returns:
        List of rows (dict). Each row typically has `timestamp` + `event_message`.
    """
    if sql is None:
        sql = (
            f"select timestamp, event_message from {source} "
            f"order by timestamp desc limit {limit}"
        )
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=minutes)
    params = {
        "sql": sql,
        # RFC3339 format with Z suffix (the API rejects the +00:00 offset).
        "iso_timestamp_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "iso_timestamp_end": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    data = _request(
        "GET", _project_path(project_ref, "/analytics/endpoints/logs.all"),
        params=params, token=token,
    )
    if isinstance(data, dict):
        return data.get("result", [])
    return data or []


def run_query(
    project_ref: str,
    query: str,
    parameters: Optional[List[Any]] = None,
    read_only: bool = False,
    disable_statement_timeout: bool = False,
    token: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Run SQL on a project's Postgres through the Management API (a **Beta**
    endpoint of Supabase).

    No SQL is filtered here: any statement the role allows runs, DDL included.
    A consumer that exposes this function applies its own policy (which
    statements, which projects, who may call).

    - `read_only=False`: `POST /v1/projects/{ref}/database/query`, with the
      project's privileged role, not under RLS.
    - `read_only=True`: `POST /v1/projects/{ref}/database/query/read-only`, as
      `supabase_read_only_user`; every table must be schema-qualified
      (`public.t`, not `t`).

    `parameters` bind to `$1`, `$2`… in `query` (values never spliced into the
    SQL text). `disable_statement_timeout` is always sent, `False` by default,
    so the statement timeout stays on (Supabase turns it off when the field is
    omitted).

    Raises:
        ValueError: `project_ref` is not a project ref (20 lowercase letters);
            nothing is sent.
        UpstreamHTTPError: Supabase refused; its body (e.g. Postgres's message)
            is attached, cut past the error body bound.

    Returns:
        The rows the statement returns (empty list for a statement without
        RETURNING / result set).
    """
    path = _project_path(
        project_ref, "/database/query/read-only" if read_only else "/database/query"
    )
    body: Dict[str, Any] = {
        "query": query,
        "disable_statement_timeout": disable_statement_timeout,
    }
    if parameters is not None:
        body["parameters"] = parameters
    data = _request("POST", path, json_body=body, token=token)
    return data if isinstance(data, list) else ([] if data is None else [data])
