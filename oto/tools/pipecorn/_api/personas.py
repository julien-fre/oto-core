"""The account's personas: who a search targets — job titles, industries, locations, company sizes.

- **`list_personas`** (`GET /personas`) and **`get_persona`** (`GET /personas/{uuid}`) — free reads,
  {uuid, name, description, included_job_titles, excluded_job_titles, included_industries,
  excluded_industries, included_locations, excluded_locations, company_size, sales_nav_url…}.
- **`create_persona`** (`POST /personas`) — a name and at least one job title; the rest optional.
- **`update_persona`** (`PUT /personas/{uuid}`) — what is given REPLACES the current value (a list whole);
  what is omitted is kept. The persona keeps one included job title at least.
- **`delete_persona`** (`DELETE /personas/{uuid}`) — for good.

A persona's `persona_id` feeds `advanced_search`. No credit anywhere.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ._common import uuid
from .search import _texts

#: The company size bands a persona accepts.
PERSONA_SIZES = ("Self-employed", "1-10", "11-50", "51-200", "201-500", "501-1000", "1001-5000",
                 "5001-10000", "10001+")
#: The languages `ai_expand_job_titles` writes variations in.
TITLE_LANGUAGES = ("fr", "en", "es", "de", "it", "pt", "nl")


def _persona_body(name, description, job_titles, excluded_job_titles, ai_expand_job_titles,
                  job_title_languages, included_industries, excluded_industries, included_locations,
                  excluded_locations, company_size) -> Dict[str, Any]:
    body: Dict[str, Any] = {}
    for key, value in (("name", name), ("description", description)):
        if value is not None:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"`{key}` must be a non-empty text.")
            body[key] = value.strip()
    if job_titles is not None:
        body["job_titles"] = _texts("job_titles", job_titles)
    # An exclusion or a filter may be emptied (`[]`).
    for key, value in (("excluded_job_titles", excluded_job_titles),
                       ("included_industries", included_industries),
                       ("excluded_industries", excluded_industries),
                       ("included_locations", included_locations),
                       ("excluded_locations", excluded_locations)):
        if value is not None:
            body[key] = [] if value == [] else _texts(key, value)
    if ai_expand_job_titles is not None:
        if not isinstance(ai_expand_job_titles, bool):
            raise ValueError("`ai_expand_job_titles` must be true or false.")
        body["ai_expand_job_titles"] = ai_expand_job_titles
    if job_title_languages is not None:
        langs = _texts("job_title_languages", job_title_languages)
        bad = [x for x in langs if x not in TITLE_LANGUAGES]
        if bad:
            raise ValueError(f"`job_title_languages` holds {bad}: accepted {', '.join(TITLE_LANGUAGES)}.")
        body["job_title_languages"] = langs
    if company_size is not None:
        sizes = [] if company_size == [] else _texts("company_size", company_size)
        bad = [x for x in sizes if x not in PERSONA_SIZES]
        if bad:
            raise ValueError(f"`company_size` holds unknown bands {bad}: accepted {', '.join(PERSONA_SIZES)}.")
        body["company_size"] = sizes
    return body


class PersonasMixin:
    """The account's personas."""

    def list_personas(self) -> Dict[str, Any]:
        """`GET /personas` — the account's personas, newest first: {personas: [{uuid, name, description,
        included_job_titles, excluded_job_titles, included_industries, excluded_industries,
        included_locations, excluded_locations, company_size, created_at, updated_at}]}. Free."""
        return self._call("GET", f"{self.BASE_URL}/personas")

    def get_persona(self, persona_id: str) -> Dict[str, Any]:
        """`GET /personas/{persona_id}` — one persona. Free."""
        return self._call("GET", f"{self.BASE_URL}/personas/{uuid('persona_id', persona_id)}")

    def create_persona(self, *, name: str, job_titles: List[str], description: Optional[str] = None,
                       excluded_job_titles: Optional[List[str]] = None,
                       ai_expand_job_titles: Optional[bool] = None,
                       job_title_languages: Optional[List[str]] = None,
                       included_industries: Optional[List[str]] = None,
                       excluded_industries: Optional[List[str]] = None,
                       included_locations: Optional[List[str]] = None,
                       excluded_locations: Optional[List[str]] = None,
                       company_size: Optional[List[str]] = None) -> Dict[str, Any]:
        """`POST /personas` — a persona: `name` and `job_titles` (one at least); `excluded_job_titles`,
        `included_industries` / `excluded_industries` (LinkedIn industry ids), `included_locations` /
        `excluded_locations` (location ids), `company_size` (bands), `description`.
        `ai_expand_job_titles=True` has Pipecorn add title variations, in `job_title_languages`. Answers
        the persona (its `uuid`)."""
        if name is None or job_titles is None:
            raise ValueError("A persona needs a `name` and `job_titles`.")
        body = _persona_body(name, description, job_titles, excluded_job_titles, ai_expand_job_titles,
                             job_title_languages, included_industries, excluded_industries,
                             included_locations, excluded_locations, company_size)
        return self._call("POST", f"{self.BASE_URL}/personas", json=body)

    def update_persona(self, persona_id: str, *, name: Optional[str] = None,
                       description: Optional[str] = None,
                       job_titles: Optional[List[str]] = None,
                       excluded_job_titles: Optional[List[str]] = None,
                       ai_expand_job_titles: Optional[bool] = None,
                       job_title_languages: Optional[List[str]] = None,
                       included_industries: Optional[List[str]] = None,
                       excluded_industries: Optional[List[str]] = None,
                       included_locations: Optional[List[str]] = None,
                       excluded_locations: Optional[List[str]] = None,
                       company_size: Optional[List[str]] = None) -> Dict[str, Any]:
        """`PUT /personas/{persona_id}` — what is given REPLACES the current value (a list whole, `[]`
        empties an exclusion or a filter); what is omitted is kept. Answers the persona."""
        ident = uuid("persona_id", persona_id)
        body = _persona_body(name, description, job_titles, excluded_job_titles, ai_expand_job_titles,
                             job_title_languages, included_industries, excluded_industries,
                             included_locations, excluded_locations, company_size)
        if not body:
            raise ValueError("Nothing to update: give at least one field.")
        return self._call("PUT", f"{self.BASE_URL}/personas/{ident}", json=body)

    def delete_persona(self, persona_id: str) -> Dict[str, Any]:
        """`DELETE /personas/{persona_id}` — delete a persona, for good. {message}."""
        return self._call("DELETE", f"{self.BASE_URL}/personas/{uuid('persona_id', persona_id)}")
