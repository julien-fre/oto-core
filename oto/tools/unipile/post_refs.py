"""Post references, reaction types and comment images of the v2 write endpoints.

Pure helpers, no transport: the `_ContentMixin` calls them before it sends.
"""

from __future__ import annotations

import base64
import re
from typing import Any, Optional

from .errors import UnipileError

# The v2 write endpoints (comment, react, quote) take the post id that Unipile
# serves (`id` of a post object). A LinkedIn-native reference is turned into
# that id by reading the post, which also takes `activity:<n>` / `ugcPost:<n>`.
_KINDS = {"activity": "activity", "ugcpost": "ugcPost", "share": "share"}
_NATIVE = re.compile(r"^(?:urn:li:)?(activity|ugcPost|share):(\d+)$", re.IGNORECASE)
# `…/feed/update/urn:li:activity:<n>/`, raw or percent-encoded.
_URN_IN_URL = re.compile(r"urn(?::|%3A)li(?::|%3A)(activity|ugcPost|share)(?::|%3A)(\d+)",
                         re.IGNORECASE)
# `…/posts/<author>_<words>-activity-<n>-<suffix>/`.
_SLUG_IN_URL = re.compile(r"[-_](activity|ugcPost|share)-(\d+)(?:-|/|$)", re.IGNORECASE)


def native_post_id(ref: Any) -> Optional[str]:
    """`activity:<n>` / `ugcPost:<n>` / `share:<n>` for a LinkedIn-native post
    reference — a URN, a post address, or a bare activity number — or None when
    `ref` is not one (an id Unipile served, passed on unchanged)."""
    s = str(ref or "").strip()
    m = _NATIVE.match(s)
    if not m and "linkedin.com/" in s.lower():
        m = _URN_IN_URL.search(s) or _SLUG_IN_URL.search(s)
    if m:
        return f"{_KINDS[m.group(1).lower()]}:{m.group(2)}"
    if s.isdigit():
        return f"activity:{s}"
    return None


#: The reaction types a LinkedIn post takes on v2.
LINKEDIN_REACTIONS = ("linkedin_like", "linkedin_celebrate", "linkedin_support",
                      "linkedin_love", "linkedin_insightful", "linkedin_funny")
# LinkedIn's own reaction names (LIKE, PRAISE, EMPATHY…) and the displayed ones.
_REACTION_ALIASES = {
    "like": "linkedin_like",
    "praise": "linkedin_celebrate", "celebrate": "linkedin_celebrate",
    "appreciation": "linkedin_support", "support": "linkedin_support",
    "empathy": "linkedin_love", "love": "linkedin_love",
    "interest": "linkedin_insightful", "insightful": "linkedin_insightful",
    "entertainment": "linkedin_funny", "funny": "linkedin_funny",
}


def reaction_type(value: Any) -> str:
    """The v2 reaction type of `value`: a `linkedin_*` type as is, or one of
    LinkedIn's names (LIKE, PRAISE, APPRECIATION, EMPATHY, INTEREST,
    ENTERTAINMENT) or displayed names (celebrate, support, love…), any case."""
    v = str(value or "like").strip().lower()
    if v in LINKEDIN_REACTIONS:
        return v
    if v in _REACTION_ALIASES:
        return _REACTION_ALIASES[v]
    raise UnipileError(
        f"Unipile reaction: unknown type {value!r}; expected one of "
        + ", ".join(LINKEDIN_REACTIONS), status_code=400)


#: Our cap on the image of a comment (one image per comment).
COMMENT_IMAGE_MAX_BYTES = 5 * 1024 * 1024
_IMAGE_TYPES = ((b"\xff\xd8\xff", "image/jpeg", "jpg"),
                (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
                (b"GIF87a", "image/gif", "gif"),
                (b"GIF89a", "image/gif", "gif"))


def comment_image(data: bytes) -> dict:
    """The `attachments` item of a comment image: JPEG, PNG or GIF, judged on
    the bytes themselves, at most `COMMENT_IMAGE_MAX_BYTES`."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise UnipileError("Unipile comment image: empty image", status_code=400)
    if len(data) > COMMENT_IMAGE_MAX_BYTES:
        raise UnipileError(
            f"Unipile comment image: {len(data)} bytes, more than the "
            f"{COMMENT_IMAGE_MAX_BYTES} allowed", status_code=413)
    for magic, mime, ext in _IMAGE_TYPES:
        if bytes(data[:len(magic)]) == magic:
            return {"content": base64.b64encode(bytes(data)).decode("ascii"),
                    "content_type": mime, "filename": f"image.{ext}"}
    raise UnipileError("Unipile comment image: only JPEG, PNG or GIF",
                       status_code=415)
