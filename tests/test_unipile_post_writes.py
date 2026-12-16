"""Écrire sur un post en v2 : référence du post, repost, image d'un commentaire,
types de réaction.

Les routes d'écriture v2 prennent l'`id` que Unipile sert pour un post ; une
référence LinkedIn (URN, adresse, numéro d'activité) se lit une fois en
`GET /posts/activity:<n>` pour l'obtenir. Une réaction est un type
`linkedin_*` ; les noms de LinkedIn (LIKE, PRAISE…) y sont ramenés.
"""
import base64
from unittest.mock import MagicMock

import pytest

from oto.tools.unipile.client import UnipileClient, UnipileError
from oto.tools.unipile.post_refs import (COMMENT_IMAGE_MAX_BYTES, LINKEDIN_REACTIONS,
                                         comment_image, native_post_id, reaction_type)

PID = "WyJhY3Rpdml0eTo3MjUxIl0="  # an id Unipile serves (opaque)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _resp(body):
    r = MagicMock(status_code=200, reason="x", headers={}, text="{}")
    r.json.return_value = body
    return r


def _client(served_id=PID):
    c = UnipileClient.__new__(UnipileClient)
    c.base_url = "https://api.test/v2"
    c._account_id = "acc"
    c.account_id = lambda: "acc"
    c.session = MagicMock()

    def answer(method, url, **kw):
        if method == "GET":
            return _resp({"object": "Post", "id": served_id})
        return _resp({"object": "PostCreated", "id": "new"})
    c.session.request.side_effect = answer
    return c


def _calls(c):
    return [(a[0], a[1].split("/v2/acc", 1)[1], kw.get("json"))
            for a, kw in c.session.request.call_args_list]


@pytest.mark.parametrize("ref,native", [
    ("urn:li:activity:7251234567890123456", "activity:7251234567890123456"),
    ("urn:li:ugcPost:7251", "ugcPost:7251"),
    ("activity:7251", "activity:7251"),
    ("urn:li:share:7251", "share:7251"),
    ("7251234567890123456", "activity:7251234567890123456"),
    ("https://www.linkedin.com/feed/update/urn:li:activity:7251/", "activity:7251"),
    ("https://www.linkedin.com/feed/update/urn%3Ali%3Aactivity%3A7251", "activity:7251"),
    ("https://www.linkedin.com/posts/jdupont_titre-du-post-activity-7251234-AbCd/",
     "activity:7251234"),
    ("https://www.linkedin.com/posts/acme_x-ugcPost-7251-zz?utm=1", "ugcPost:7251"),
    (PID, None),
])
def test_reference_native(ref, native):
    assert native_post_id(ref) == native


def test_une_urn_se_lit_puis_le_commentaire_part_sur_l_id_servi():
    c = _client()
    c.comment_post("urn:li:activity:7251", "Bravo")
    assert _calls(c) == [("GET", "/posts/activity%3A7251", None),
                         ("POST", f"/posts/{PID.replace('=', '%3D')}/comments",
                          {"text": "Bravo"})]


def test_un_id_servi_passe_sans_lecture():
    c = _client()
    c.react_post(PID)
    assert _calls(c) == [("POST", f"/posts/{PID.replace('=', '%3D')}/reactions",
                          {"reaction": "linkedin_like"})]


def test_une_urn_sans_post_est_refusee_avant_l_ecriture():
    c = _client(served_id=None)
    with pytest.raises(UnipileError) as e:
        c.react_post("urn:li:activity:1")
    assert e.value.status_code == 404
    assert [m for m, *_ in _calls(c)] == ["GET"]


@pytest.mark.parametrize("value,expected", [
    ("LIKE", "linkedin_like"), ("PRAISE", "linkedin_celebrate"),
    ("APPRECIATION", "linkedin_support"), ("EMPATHY", "linkedin_love"),
    ("INTEREST", "linkedin_insightful"), ("ENTERTAINMENT", "linkedin_funny"),
    ("celebrate", "linkedin_celebrate"), ("linkedin_funny", "linkedin_funny"),
    (None, "linkedin_like"),
])
def test_types_de_reaction(value, expected):
    assert reaction_type(value) == expected


def test_un_type_inconnu_est_refuse_en_citant_les_vrais():
    with pytest.raises(UnipileError) as e:
        reaction_type("MAYBE")
    assert e.value.status_code == 400
    assert all(r in str(e.value) for r in LINKEDIN_REACTIONS)


def test_repost_simple_et_repost_commente():
    c = _client()
    c.create_post("", quoted_post_id="urn:li:activity:7251")
    assert _calls(c)[-1] == ("POST", "/posts", {"text": "", "quoted_post_id": PID})
    c = _client()
    c.create_post("Bien vu {{0}}", mentions=["ACoAAB1"], quoted_post_id=PID)
    assert _calls(c) == [("POST", "/posts",
                          {"text": "Bien vu @ACoAAB1", "quoted_post_id": PID})]


def test_un_post_sans_texte_ni_repost_est_refuse():
    c = _client()
    with pytest.raises(UnipileError):
        c.create_post("")
    assert _calls(c) == []


def test_image_d_un_commentaire():
    c = _client()
    c.comment_post(PID, "Voilà", image=PNG)
    body = _calls(c)[-1][2]
    assert body["text"] == "Voilà"
    assert body["attachments"] == [{"content": base64.b64encode(PNG).decode(),
                                    "content_type": "image/png", "filename": "image.png"}]


@pytest.mark.parametrize("data,mime", [(b"\xff\xd8\xff\xe0xx", "image/jpeg"),
                                       (b"GIF89a....", "image/gif"),
                                       (b"GIF87a....", "image/gif")])
def test_types_d_image(data, mime):
    assert comment_image(data)["content_type"] == mime


@pytest.mark.parametrize("data,status", [
    (b"<html>not an image</html>", 415),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", 415),
    (b"", 400),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * COMMENT_IMAGE_MAX_BYTES, 413),
])
def test_image_refusee_avant_l_envoi(data, status):
    c = _client()
    with pytest.raises(UnipileError) as e:
        c.comment_post(PID, "x", image=data)
    assert e.value.status_code == status
    assert _calls(c) == []
