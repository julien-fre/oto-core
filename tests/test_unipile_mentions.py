"""Mentions in a post or a comment, and the reply to a comment (Unipile v2).

v2 dropped the `mentions` body field: a mention is `@<id>` inside `text` —
a member's provider id or public identifier, a company page's NUMERIC id.
The client takes `mentions` + `{{i}}` placeholders, resolves each target to a
real id BEFORE posting (a mention that does not resolve would publish as plain
text), and replies to a comment on `POST /posts/{id}/comments/{comment_id}`.
"""
from unittest.mock import MagicMock

import pytest

from oto.tools.unipile.client import UnipileClient, UnipileError
from oto.tools.unipile._api.content import render_mentions

POST = "urn:li:activity:7251234567890123456"
ACOA = "ACoAAB1234567890abcdefGHIJ"


def _client(profile=None, company=None):
    c = UnipileClient.__new__(UnipileClient)
    c.base_url = "https://api.test/v2"
    c._account_id = "acc"
    c.account_id = lambda: "acc"
    c.session = MagicMock()
    ok = MagicMock(status_code=201, reason="x", headers={}, text="{}")
    ok.json.return_value = {"object": "Post", "id": "p1"}
    c.session.request.return_value = ok
    c.get_profile = MagicMock(return_value=profile or {})
    c.get_company = MagicMock(return_value=company or {})
    return c


def _sent(c):
    args, kwargs = c.session.request.call_args
    return args[0], args[1], kwargs["json"]


def test_sans_mention_le_texte_part_tel_quel():
    c = _client()
    c.create_post("Hello {{0}} @ACoAraw")
    assert _sent(c) == ("POST", "https://api.test/v2/acc/posts",
                        {"text": "Hello {{0}} @ACoAraw"})
    c.get_profile.assert_not_called()


def test_post_mentionne_un_membre_par_son_adresse():
    c = _client(profile={"object": "UserProfile", "provider_id": ACOA})
    c.create_post("Merci {{0}} !", mentions=["https://www.linkedin.com/in/jdupont/"])
    c.get_profile.assert_called_once_with("https://www.linkedin.com/in/jdupont/")
    assert _sent(c)[2] == {"text": f"Merci @{ACOA} !"}


def test_provider_id_et_urn_sans_appel():
    c = _client()
    c.create_post("{{0}} et {{1}}", mentions=[ACOA, f"urn:li:fsd_profile:{ACOA}"])
    c.get_profile.assert_not_called()
    assert _sent(c)[2]["text"] == f"@{ACOA} et @{ACOA}"


def test_page_entreprise_par_adresse_ou_id_numerique():
    c = _client(company={"object": "Company", "id": "1441"})
    c.create_post("{{0}} {{1}}", mentions=["https://www.linkedin.com/company/google/", "2027"])
    c.get_company.assert_called_once_with("google", resolve=False)
    assert _sent(c)[2]["text"] == "@1441 @2027"


def test_commentaire_mentionne():
    c = _client(profile={"provider_id": ACOA})
    c.comment_post(POST, "Bien vu {{0}}", mentions=["jdupont"])
    meth, url, body = _sent(c)
    assert url == "https://api.test/v2/acc/posts/urn%3Ali%3Aactivity%3A7251234567890123456/comments"
    assert body == {"text": f"Bien vu @{ACOA}"}


def test_reponse_a_un_commentaire():
    c = _client()
    c.comment_post(POST, "Merci {{0}}", mentions=[ACOA], comment_id="7300000000000000000")
    meth, url, body = _sent(c)
    assert meth == "POST"
    assert url.endswith("/posts/urn%3Ali%3Aactivity%3A7251234567890123456"
                        "/comments/7300000000000000000")
    assert body == {"text": f"Merci @{ACOA}"}


def test_un_membre_introuvable_ne_publie_rien():
    c = _client(profile={"object": "UserProfile"})
    with pytest.raises(UnipileError) as e:
        c.create_post("Hello {{0}}", mentions=["jdupont"])
    assert e.value.status_code == 400
    c.session.request.assert_not_called()


@pytest.mark.parametrize("text,refs", [("Hello {{1}}", ["@A"]), ("Hello", ["@A"])])
def test_placeholder_et_liste_doivent_concorder(text, refs):
    with pytest.raises(UnipileError):
        render_mentions(text, refs)


def test_une_mention_placee_deux_fois():
    assert render_mentions("{{0}} … {{ 0 }}", ["@X"]) == "@X … @X"


def test_mentions_doit_etre_une_liste():
    with pytest.raises(UnipileError):
        _client().create_post("{{0}}", mentions="jdupont")
