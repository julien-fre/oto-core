"""La surface de `PipecornClient` est un CONTRAT, pas un détail.

oto-backend épingle oto-core par tag et importe `oto.tools.pipecorn` : renommer une
méthode, changer un défaut ou déplacer un symbole hors de `client.py` casse un
consommateur au bump du pin, loin d'ici. Ce test fige les membres AVEC leurs
signatures, les noms importables depuis `oto.tools.pipecorn[.client]`, la taille des
modules du paquet et la correspondance entre les fonctions de la description
(`connectors/pipecorn/connector.yaml`) et les méthodes du client : chaque fonction décrite
est une méthode du même nom ; restent au client, nommées dans la description,
`enrich_contact` (l'autre hôte) et `probe` (le nom que le client donne à `get_credits`).

⚠️ Ce test échoue si tu ajoutes une méthode : c'est voulu — mets à jour la
constante EN CONNAISSANCE DE CAUSE, jamais par réflexe pour faire passer le vert.
"""
import inspect
import pathlib

import yaml

import oto.tools.pipecorn as pkg
import oto.tools.pipecorn.client as mod

ROOT = pathlib.Path(__file__).resolve().parent.parent
DESCRIPTION = ROOT / "connectors" / "pipecorn" / "connector.yaml"
LEFT_TO_THE_CLIENT = {"enrich_contact", "probe"}

EXPECTED_MEMBERS = {
    '_body': "(self, enrichment_type, linkedin_url, firstname, lastname, domain, company_name, phone_type, phone_country_codes, custom) -> 'Dict[str, Any]'",
    '_call': "(self, method: 'str', url: 'str', *, json: 'Optional[dict]' = None, headers: 'Optional[dict]' = None, timeout=(10, 60)) -> 'Any'",
    '_company': "(domain, name, linkedin_url, keys=('company_domain', 'company_name', 'company_linkedin_url')) -> 'Dict[str, Any]'",
    '_kinds': "(enrichment_type: 'Any') -> 'List[str]'",
    'company_hiring': "(self, *, domain: 'Optional[str]' = None, name: 'Optional[str]' = None, linkedin_url: 'Optional[str]' = None, posted_within_days: 'Optional[int]' = None, limit: 'Optional[int]' = None, full_description: 'Optional[bool]' = None, job_title_keywords: 'Optional[List[str]]' = None, excluded_job_title_keywords: 'Optional[List[str]]' = None, job_country_codes: 'Optional[List[str]]' = None, timeout=(10, 60)) -> 'Dict[str, Any]'",
    'company_stack': "(self, *, domain: 'Optional[str]' = None, name: 'Optional[str]' = None, linkedin_url: 'Optional[str]' = None, timeout=(10, 60)) -> 'Dict[str, Any]'",
    'enrich_account': "(self, *, domain: 'Optional[str]' = None, name: 'Optional[str]' = None, linkedin_url: 'Optional[str]' = None, country_code: 'Optional[str]' = None, timeout=(10, 60)) -> 'Dict[str, Any]'",
    'enrich_contact': "(self, enrichment_type: 'List[str]', *, linkedin_url: 'Optional[str]' = None, firstname: 'Optional[str]' = None, lastname: 'Optional[str]' = None, domain: 'Optional[str]' = None, company_name: 'Optional[str]' = None, phone_type: 'Optional[str]' = None, phone_country_codes: 'Optional[List[str]]' = None, custom: 'Optional[Dict[str, Any]]' = None, idempotency_key: 'Optional[str]' = None, timeout=(10, 60)) -> 'Dict[str, Any]'",
    'enrich_person': "(self, *, linkedin_url: 'Optional[str]' = None, first_name: 'Optional[str]' = None, last_name: 'Optional[str]' = None, company_name: 'Optional[str]' = None, timeout=(10, 60)) -> 'Dict[str, Any]'",
    'get_enrichment': "(self, enrichment_id: 'str') -> 'Dict[str, Any]'",
    'get_list': "(self, list_id: 'str') -> 'Dict[str, Any]'",
    'preview_companies': "(self, *, keyword: 'Optional[str]' = None, included_industries: 'Optional[List[str]]' = None, excluded_industries: 'Optional[List[str]]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, company_size: 'Optional[List[str]]' = None, min_headcount: 'Optional[int]' = None, max_headcount: 'Optional[int]' = None, min_year_founded: 'Optional[int]' = None, max_year_founded: 'Optional[int]' = None, naf_codes: 'Optional[List[str]]' = None) -> 'Dict[str, Any]'",
    'search_companies': "(self, *, webhook_url: 'str', name: 'str', keyword: 'Optional[str]' = None, included_industries: 'Optional[List[str]]' = None, excluded_industries: 'Optional[List[str]]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, company_size: 'Optional[List[str]]' = None, min_headcount: 'Optional[int]' = None, max_headcount: 'Optional[int]' = None, min_year_founded: 'Optional[int]' = None, max_year_founded: 'Optional[int]' = None, naf_codes: 'Optional[List[str]]' = None, limit: 'Optional[int]' = None) -> 'Dict[str, Any]'",
    'get_search': "(self, search_id: 'str', *, page: 'Optional[int]' = None, per_page: 'Optional[int]' = None) -> 'Dict[str, Any]'",
    'preview_people': "(self, *, included_companies: 'Optional[List[str]]' = None, job_titles: 'Optional[List[str]]' = None, excluded_job_titles: 'Optional[List[str]]' = None, seniority_levels: 'Optional[List[str]]' = None, functions: 'Optional[List[str]]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, keyword: 'Optional[str]' = None) -> 'Dict[str, Any]'",
    'search_people_at_company': "(self, *, name: 'str', company_linkedin_url: 'Optional[str]' = None, company_linkedin_id: 'Optional[str]' = None, job_titles: 'Optional[List[str]]' = None, excluded_job_titles: 'Optional[List[str]]' = None, seniority_levels: 'Optional[List[str]]' = None, functions: 'Optional[List[str]]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, limit: 'Optional[int]' = None) -> 'Dict[str, Any]'",
    'advanced_search': "(self, *, webhook_url: 'str', name: 'Optional[str]' = None, keyword: 'Optional[str]' = None, persona_id: 'Optional[str]' = None, job_titles: 'Optional[List[str]]' = None, excluded_job_titles: 'Optional[List[str]]' = None, first_name: 'Optional[str]' = None, last_name: 'Optional[str]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, included_industries: 'Optional[List[str]]' = None, excluded_industries: 'Optional[List[str]]' = None, included_companies: 'Optional[List[str]]' = None, excluded_companies: 'Optional[List[str]]' = None, functions: 'Optional[List[str]]' = None, seniority_levels: 'Optional[List[str]]' = None, years_at_current_company: 'Optional[List[str]]' = None, years_in_current_position: 'Optional[List[str]]' = None, company_size: 'Optional[List[str]]' = None, limit: 'Optional[int]' = None) -> 'Dict[str, Any]'",
    'list_searches': "(self, *, enriched: 'Optional[bool]' = None, page: 'Optional[int]' = None, per_page: 'Optional[int]' = None, cursor: 'Optional[str]' = None) -> 'Dict[str, Any]'",
    'update_search_lead_status': "(self, search_id: 'str', *, lead_ids: 'List[str]', status: 'str', reason: 'Optional[str]' = None) -> 'Dict[str, Any]'",
    'delete_search': "(self, search_id: 'str') -> 'Dict[str, Any]'",
    'list_lists': "(self, *, page: 'Optional[int]' = None, per_page: 'Optional[int]' = None, cursor: 'Optional[str]' = None) -> 'Dict[str, Any]'",
    'create_list': "(self, *, name: 'str', companies: 'List[Dict[str, str]]', webhook_url: 'Optional[str]' = None) -> 'Dict[str, Any]'",
    'update_list': "(self, list_id: 'str', *, companies: 'List[Dict[str, str]]', webhook_url: 'Optional[str]' = None) -> 'Dict[str, Any]'",
    'list_personas': "(self) -> 'Dict[str, Any]'",
    'get_persona': "(self, persona_id: 'str') -> 'Dict[str, Any]'",
    'create_persona': "(self, *, name: 'str', job_titles: 'List[str]', description: 'Optional[str]' = None, excluded_job_titles: 'Optional[List[str]]' = None, ai_expand_job_titles: 'Optional[bool]' = None, job_title_languages: 'Optional[List[str]]' = None, included_industries: 'Optional[List[str]]' = None, excluded_industries: 'Optional[List[str]]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, company_size: 'Optional[List[str]]' = None) -> 'Dict[str, Any]'",
    'update_persona': "(self, persona_id: 'str', *, name: 'Optional[str]' = None, description: 'Optional[str]' = None, job_titles: 'Optional[List[str]]' = None, excluded_job_titles: 'Optional[List[str]]' = None, ai_expand_job_titles: 'Optional[bool]' = None, job_title_languages: 'Optional[List[str]]' = None, included_industries: 'Optional[List[str]]' = None, excluded_industries: 'Optional[List[str]]' = None, included_locations: 'Optional[List[str]]' = None, excluded_locations: 'Optional[List[str]]' = None, company_size: 'Optional[List[str]]' = None) -> 'Dict[str, Any]'",
    'delete_persona': "(self, persona_id: 'str') -> 'Dict[str, Any]'",
    'get_account_info': "(self) -> 'Dict[str, Any]'",
    'get_credits': "(self) -> 'Dict[str, Any]'",
    'probe': "(self) -> 'Any'",
    'submit_enrichment': "(self, enrichment_type: 'List[str]', *, linkedin_url: 'Optional[str]' = None, firstname: 'Optional[str]' = None, lastname: 'Optional[str]' = None, domain: 'Optional[str]' = None, company_name: 'Optional[str]' = None, phone_type: 'Optional[str]' = None, phone_country_codes: 'Optional[List[str]]' = None, custom: 'Optional[Dict[str, Any]]' = None, idempotency_key: 'Optional[str]' = None) -> 'Dict[str, Any]'",
}


def _members():
    return {n: str(inspect.signature(getattr(mod.PipecornClient, n)))
            for n in dir(mod.PipecornClient)
            if not n.startswith("__") and callable(getattr(mod.PipecornClient, n))}


def test_membres_et_signatures_figes():
    assert _members() == EXPECTED_MEMBERS


def test_constructeur_fige():
    assert str(inspect.signature(mod.PipecornClient.__init__)) == \
        "(self, api_key: 'Optional[str]' = None)"


def test_noms_importables():
    assert pkg.__all__ == ["PipecornClient", "PipecornUnreadable", "credits_spent", "found_kinds",
                           "without_contacts"]
    for name in ("PipecornClient", "PipecornUnreadable", "credits_spent", "found_kinds",
                 "without_contacts", "BASE_URL", "SYNC_URL", "HTTP_TIMEOUT", "ENRICHMENT_TYPES",
                 "PHONE_TYPES", "CREDITS", "MOBILE_TYPES", "PERSONAL_EMAIL_REFUSED",
                 "LOOKUP_CREDITS", "HIRING_WINDOWS"):
        assert hasattr(mod, name), name
    assert str(inspect.signature(mod.found_kinds)) == \
        "(result: 'Any', asked: 'Optional[Iterable[str]]' = None) -> 'Dict[str, bool]'"
    assert str(inspect.signature(mod.credits_spent)) == \
        "(result: 'Any', asked: 'Optional[Iterable[str]]' = None) -> 'int'"
    assert str(inspect.signature(mod.without_contacts)) == "(answer: 'Any') -> 'Any'"
    assert mod.LOOKUP_CREDITS == {"enrich_person": 1, "enrich_account": 1, "company_stack": 3,
                                  "company_hiring": 1}


def test_une_fonction_decrite_est_une_methode_du_meme_nom():
    functions = {f["name"] for f in yaml.safe_load(DESCRIPTION.read_text(encoding="utf-8"))["functions"]}
    public = {n for n in EXPECTED_MEMBERS if not n.startswith("_")}
    assert functions == public - LEFT_TO_THE_CLIENT
    assert LEFT_TO_THE_CLIENT <= public


def test_aucun_module_de_500_lignes_ou_plus():
    package = pathlib.Path(mod.__file__).parent
    for path in package.rglob("*.py"):
        assert len(path.read_text(encoding="utf-8").splitlines()) < 500, path
