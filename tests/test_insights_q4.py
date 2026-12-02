"""FINAL-001 Q4 regression tests, written before the producer and verifier changes (tests first).

Scope (Technical Lead acceptance of T7, PR #46 comment 7337979767, and Issue #47 Q4): the recorded template gaps
(tied compare extremes, tied and truncated cluster extremes, no relate small-n caution, ambiguous 0.8 band
wording), the template version bump with old and new goldens, and the reconciliation of the verifier with T4's
``corr_matrix`` operation and template version /2. Every number is invented by hand; no real data, no model.
"""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

import pytest

from _insight_fixtures import (
    SHA,
    cluster_core,
    compare_core,
    group,
    inspect_core,
    matrix_core,
    relate_core,
)
from axiom_studio.insights import TEMPLATE_VERSION
from axiom_studio.insights import verify as V
from axiom_studio.insights.compose import compose, insight_hash
from axiom_studio.insights.facts import build_facts
from axiom_studio.insights.texts import BAND_NOTE, render_fact
from test_insights_verify import IMBALANCED, UNDEFINED_GROUP, UNDEFINED_RELATE

LANGS = ("en", "tr")

#: sha256 of every finding sentence, headline and the limitations list of seven fixture families, recorded on the
#: composed tree at template version /2 (before this revision). Only ``relate.direction_strength`` (the band note)
#: may differ afterwards; everything else must be byte-identical.
SENTENCES_V2 = {
    "cluster|en|e1": "20c4def97190a848ac92487adf5ebb45ae17425d304763ef7974b232d97175a6",
    "cluster|en|e2": "2a7d6f34800855656dcba48d0a54dcb4293b3cf6959b5d2835786f70272ac4df",
    "cluster|en|e3": "abe3a0ae6b732a077e8231b5385dfb3f76ec787fd85439066c2554db8f26eed1",
    "cluster|en|e4": "6a0e05698a24d196105347c3c2697a37a09cf048c04f8cc57416dcf3aefe2de4",
    "cluster|en|e5": "3a957ff5bcbd99bff813313762d5b439adf34d9bd9cd4b0fff6ea44b5feebcac",
    "cluster|en|e6": "17d2213e25a2aeb5920be0708bcad1c5bcf3a961ebb0e9e7628630462408f33e",
    "cluster|en|headline": "4e8d0b627e68cf9ed3bc132e329c16b39d3a4382b99ec027b1890b2f67c76636",
    "cluster|en|limitations": "e1d7a3c7ca83207f7c9675fc87494e7c3d1baeacd251e0a4c6c8f333797b3e17",
    "cluster|tr|e1": "cae21c4347c7efd0d924ddbbad4899f720f8ee7a3499b431015fb2f0d1fd110f",
    "cluster|tr|e2": "23e979008baff5f1f586c822636c2678934f050f3ff51b23939a4c7802ea89d0",
    "cluster|tr|e3": "582bfae7dc4ec6d49fb275b4c0406f1d1d0b6a5b4b8c815663aed17fabf34b4a",
    "cluster|tr|e4": "e248990264a9798433d82749022dd563a0fe9a26679a68b35ea9769d5fcc24d3",
    "cluster|tr|e5": "880c9133d6b7e878155e1433e00b0bd5d5abdcdf8a9cdaf14f189f18db43999a",
    "cluster|tr|e6": "cecc2754bcf8eba72981f8e57a1ad49144b5b9140566654d3b40e6f9dbcbd53c",
    "cluster|tr|headline": "8c574e3971b9b6db645b58f554b11457ad8faa038a482125b6933c183145db43",
    "cluster|tr|limitations": "c1effe997b6112c6f5a18863277bfd307146a51ec660842b93e202131f08eb5b",
    "compare_imbalanced|en|e1": "436bf8c69d85686dd1298354bc693286b804cf7c3580a556347fd8dcb5feacb4",
    "compare_imbalanced|en|e2": "da77de453000cde03e6dc4145814fa391f51f825e8c42a02c3d8cf38a5f7f235",
    "compare_imbalanced|en|e3": "146e726579d72b945ca691ff4ec2a795d58a92043ab05616dad80b28c17428a3",
    "compare_imbalanced|en|e4": "0ca7fefd740cc2880e9fc3dbcd3f84751d7203c61ccad71773ba7e9635d163ea",
    "compare_imbalanced|en|e5": "12c522fccf439928db7e402736be89961eea9d340a9b2ae502ab0ce1902e3bd2",
    "compare_imbalanced|en|headline": "20fa83ff71a62972a76754865772dc3884c5d16131e81c1b326e1bafc2a8d99d",
    "compare_imbalanced|en|limitations": "d70079c350c17ea09fd8230800b78522cce42942c33a0d5b871aecf9760d27b1",
    "compare_imbalanced|tr|e1": "07cb8cf348d75c82e648578959c645b4e0dbef24c0d8368f2e7b714191b17e83",
    "compare_imbalanced|tr|e2": "284311f3020eecbe5c4d41ca7741ffd456c6ce36d38b17a3368e79c7dd48db83",
    "compare_imbalanced|tr|e3": "274a4d2b76702d894fab9fbbbebe9d751b35242f927362b6d395141c6da3ab0f",
    "compare_imbalanced|tr|e4": "bd4e7adb1af867234ba3ef195b8eef6a97fcb8dc370175e23ac4821f377473b8",
    "compare_imbalanced|tr|e5": "5b0ee0846e0f43ed33034fad0eea2ab08a1f0e7b8480c4ee779a12992d7129ad",
    "compare_imbalanced|tr|headline": "820ed35c0a1c8811103e4a38b6bee82cbce788fcea4988198ee4e33d08bf4628",
    "compare_imbalanced|tr|limitations": "5f46f0997af3ccdb8f98b15b6abd8c2c6ddd74eeabe86d3cd28ead2c81ecf35c",
    "compare_undef|en|e1": "4e7edd22e583cedd66d88c38f15b8b14f999e37927d1c08236d126a9dbc209d5",
    "compare_undef|en|e2": "93f32b742202f436ccc20eb3b02611d3f7790204ca04dc345caa4092378a1f99",
    "compare_undef|en|e3": "273e834d305b4989d7c4e270e00821d50107f6cf8dd36ccc143065a0fc6784ea",
    "compare_undef|en|e4": "116c72a7f3545b7db4ecf3fbee853371fd48f4f81f1bd48f8ebaf31ea9c23d7e",
    "compare_undef|en|e5": "a6db8d2e430cef19c342e9100b1269c29ac15700a3b180bdd6585e540ff350a3",
    "compare_undef|en|e6": "684431b54930475b4e38ad83939a69f84fd578dc4412d9739d8744970f056335",
    "compare_undef|en|headline": "05d936d4e686dac55d7c73c70d892020f0b1eeb6f2e3e427d22a863ab9d2de1e",
    "compare_undef|en|limitations": "d70079c350c17ea09fd8230800b78522cce42942c33a0d5b871aecf9760d27b1",
    "compare_undef|tr|e1": "8f88a803dd70ad5fb45964a9356d6aea7e8e32d97662a6fdd02db8848709ca11",
    "compare_undef|tr|e2": "e4307430b0af74987f423006bb4bad45e1c956a94f416a69482218d339e28603",
    "compare_undef|tr|e3": "7595d3bdc8136df138f517859f3394c7f6a988eccd918de5efc55c509436eb11",
    "compare_undef|tr|e4": "ac1cbd06b2c6af61693af5aea2c7bfd6f52464802b7da506981149f1612e428c",
    "compare_undef|tr|e5": "3467bafc1d6fd7b724dd9c668b0dcee170c2f9498aefbe0b140f04b7d30a82b8",
    "compare_undef|tr|e6": "ac20b7863c745f22e3af520db1d57c5b0b073810bc85ab0f0e3505ec09083367",
    "compare_undef|tr|headline": "6fa83f2412cd7817784133f0111b370a549fe699b15cec2a979960fa41ea53ca",
    "compare_undef|tr|limitations": "5f46f0997af3ccdb8f98b15b6abd8c2c6ddd74eeabe86d3cd28ead2c81ecf35c",
    "compare|en|e1": "537142d835eca15f874c6f9da2d07b4795c1d879f3ba2797294e1454328a7dd3",
    "compare|en|e2": "93f32b742202f436ccc20eb3b02611d3f7790204ca04dc345caa4092378a1f99",
    "compare|en|e3": "7b2b487f1625220425ee2da93ae9b791d9f38848b40423a7570d2a8f247204f2",
    "compare|en|e4": "116c72a7f3545b7db4ecf3fbee853371fd48f4f81f1bd48f8ebaf31ea9c23d7e",
    "compare|en|e5": "a6db8d2e430cef19c342e9100b1269c29ac15700a3b180bdd6585e540ff350a3",
    "compare|en|e6": "51687ea76a46a6bb32cde61fecf4675cc6983606ccd949ee04b0f3ac3446d7cb",
    "compare|en|headline": "05d936d4e686dac55d7c73c70d892020f0b1eeb6f2e3e427d22a863ab9d2de1e",
    "compare|en|limitations": "d70079c350c17ea09fd8230800b78522cce42942c33a0d5b871aecf9760d27b1",
    "compare|tr|e1": "29fe675a53f6b3eb6c364b2418e631cb5f8b9c0371f9f4cb13de7d32ece4daff",
    "compare|tr|e2": "e4307430b0af74987f423006bb4bad45e1c956a94f416a69482218d339e28603",
    "compare|tr|e3": "68b96260d9e2934a38c9b37c1ab096a5aa49c255a69e3ce9cd613a638d229a62",
    "compare|tr|e4": "ac1cbd06b2c6af61693af5aea2c7bfd6f52464802b7da506981149f1612e428c",
    "compare|tr|e5": "3467bafc1d6fd7b724dd9c668b0dcee170c2f9498aefbe0b140f04b7d30a82b8",
    "compare|tr|e6": "a801fe06221bc4c78d020771f0c2da77048da7d11f4a260c9a1b7a399a33e1ac",
    "compare|tr|headline": "6fa83f2412cd7817784133f0111b370a549fe699b15cec2a979960fa41ea53ca",
    "compare|tr|limitations": "5f46f0997af3ccdb8f98b15b6abd8c2c6ddd74eeabe86d3cd28ead2c81ecf35c",
    "inspect|en|e1": "1eb1b4d582e61a68e2b7c021985d806c5f9079ea4f1940b41bbbf582114fb044",
    "inspect|en|e2": "c1ffdf1939515eafe0e9d11ec2a6d5344c30bfde31096031c171818c36064e4b",
    "inspect|en|e3": "656c29f6a35c7e107f401e79a5905f5690d94d8cf9531fbb0601807302796756",
    "inspect|en|e4": "d11a2c3fe69a3eee08e67ab2e297358b9dc12b8b8e3be4244dc1160a184c69ec",
    "inspect|en|e5": "fae89d92e27a1508b4ed597cced33c900e727297434842a351cfa0e94ca74051",
    "inspect|en|e6": "1b137db94f4c03940bb483533a53b41052d6c4b75c14eb936a6b43bb0f4ebf90",
    "inspect|en|headline": "0736e461736afb957c5af53b6bf277c967ad2c05b7657e5c91881c0773b5b0b0",
    "inspect|en|limitations": "68df0656cbb102c7468e3d761bb1645ef0ff4961d6eb4dc2e5039ac0f11cce7f",
    "inspect|tr|e1": "46c3e45121fee382f1faf2d3dded6e131c587865bf28d77606b0f4533b351710",
    "inspect|tr|e2": "67b254ec13d2ca5a0ac01365b6ef30f3138f1a44b55be457e818048c72ad29b1",
    "inspect|tr|e3": "ea987e36e50170aa724670a762da88a34cbaea354394f05bbb7bd7a982779420",
    "inspect|tr|e4": "ac8f3e311467c5ce5a669bd01754d80659cec7eee35163886bf57505b354a63a",
    "inspect|tr|e5": "9af78d6b000a92af1d70dfa5a71febc3c304aa5bf55ec14098b753a0a84cc885",
    "inspect|tr|e6": "08cfb15b5c8f3e5318830e8d2e9c2231418b9676702dfede6650968c7cb1d144",
    "inspect|tr|headline": "df7bbc3d1b71276259f7697fca77ceea9bddc7d68966b657c4059c54097af4e2",
    "inspect|tr|limitations": "7980ff780182ec722579328932c683e013aa2a5f5b06dee10597acce72f8cf58",
    "relate_undefined|en|e1": "9a07f0728755df243d2c10f287c287accdf5033acee4d9bcf18e16fa268c40ff",
    "relate_undefined|en|e2": "bf4f5516e17c57af4a20a429830fabbbbad74096c508179ed3e967ecb2eb7c13",
    "relate_undefined|en|headline": "ab1585b5a64948ec599ca5e2e563397da860fe4bf5416dde9ab9acf2dbf14261",
    "relate_undefined|en|limitations": "f7d270df258d721df6e6960e1db17c69b8e8b8779e23ccbc29220a84eab3b4f9",
    "relate_undefined|tr|e1": "6576e541bc80a6a6451f5ee3f820f59685f2966a4512a9a2974b20232260c22d",
    "relate_undefined|tr|e2": "dbbfe4851f181edc977251ed6b75ecbbb155b96047bf6f9441059936c122ca40",
    "relate_undefined|tr|headline": "887efe55558a7b455dc79c3d979b95796f4c7783f0bf7bb219107fc59ce5b730",
    "relate_undefined|tr|limitations": "3880e14c178c87c7985b45cc51bc7ab049adf4005a2e1d86171aaeb4bdde59c4",
    "relate|en|e1": "32e7ba951f931d04b6b3e23af044e76b8ad05e3b5c54de981380dbdf12ceb7f6",
    "relate|en|e2": "345b7662035e81d5dfec9947cf603c83aa4667c422029a62130321c4ae423d24",
    "relate|en|e3": "bf4f5516e17c57af4a20a429830fabbbbad74096c508179ed3e967ecb2eb7c13",
    "relate|en|headline": "27f2516ab37952062423159c89c0412b0ec86035cbfe721e548f6bdcf6c96481",
    "relate|en|limitations": "b9f1446068b4d02aaf01b3a9223bd73b7dce97ebf285ddd939520df07309f71e",
    "relate|tr|e1": "2f7602fca6abdd5b53eda325066be6eee21d1f87900d0361607612ca9b9d8935",
    "relate|tr|e2": "78ffc59b48fab08e0582b6e0e38799ce60a5c5df1b7c718ac7477a17d1fff916",
    "relate|tr|e3": "dbbfe4851f181edc977251ed6b75ecbbb155b96047bf6f9441059936c122ca40",
    "relate|tr|headline": "320128bf881b54684b6b6ede6f7828cc0470a9abd0e87653bd018e6e575da56f",
    "relate|tr|limitations": "6e5975cb492defa284a77fd4ecf1cc8f7e13ff3173b6e277e4296b3b69651e41",
}

FIXTURES: dict[str, Any] = {
    "relate": relate_core(),
    "inspect": inspect_core(),
    "compare": compare_core(),
    "cluster": cluster_core(),
    "relate_undefined": UNDEFINED_RELATE,
    "compare_imbalanced": IMBALANCED,
    "compare_undef": UNDEFINED_GROUP,
}


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _fact(core: dict[str, Any], kind: str, i: int = 0) -> dict[str, Any]:
    return [f for f in build_facts(core)[0] if f["kind"] == kind][i]


def _verify(doc: dict[str, Any], core: dict[str, Any], **kw: Any) -> dict[str, Any]:
    return V.verify_document(doc, core, result_sha256=SHA, **kw)


def _reasons(report: dict[str, Any]) -> set[str]:
    return {r for c in report["document"] for r in c["reasons"]} | {
        r for c in report["claims"] for r in c["reasons"]
    }


def _rehash(doc: dict[str, Any]) -> dict[str, Any]:
    doc["identity"]["insight_sha256"] = insight_hash(doc)
    return doc


# --- 0. version and unchanged sentences ------------------------------------------------------------------------


def test_the_template_version_moves_to_three() -> None:
    assert TEMPLATE_VERSION == "axiom.insight.templates/3"


@pytest.mark.parametrize("name", FIXTURES)
@pytest.mark.parametrize("lang", LANGS)
def test_untouched_sentences_limitations_and_headlines_are_byte_identical_to_v2(
    name: str, lang: str
) -> None:
    doc = compose(FIXTURES[name], lang, {}, result_sha256=SHA)
    seen = 0
    for f in doc["findings"]:
        key = f"{name}|{lang}|{f['id']}"
        if f["id"] in {  # the one sentence whose wording was corrected on purpose (the band note)
            e["id"] for e in doc["evidence"] if e["kind"] == "relate.direction_strength"
        }:
            continue
        assert _digest(f["text"]) == SENTENCES_V2[key], key
        seen += 1
    assert seen > 0
    assert _digest(doc["headline"]) == SENTENCES_V2[f"{name}|{lang}|headline"]
    limits = json.dumps(doc["limitations"], sort_keys=True, ensure_ascii=False)
    assert _digest(limits) == SENTENCES_V2[f"{name}|{lang}|limitations"]


# --- 1. exact 0.8 wording --------------------------------------------------------------------------------------


def test_the_band_note_states_that_lower_bounds_are_inclusive() -> None:
    en, tr = BAND_NOTE["en"], BAND_NOTE["tr"]
    assert "0.8 or above" in en and "under 0.8" in en and "under 0.5" in en and "under 0.3" in en
    assert "0,8 ve üstü" in tr and "0,8'in altı" in tr and "0,5'in altı" in tr
    assert "above 0.8" not in en and "0,8 üstü" not in tr  # the ambiguous wording is gone


@pytest.mark.parametrize(
    ("value", "label"),
    [(0.0999, "negligible"), (0.1, "weak"), (0.2999, "weak"), (0.3, "moderate"), (0.4999, "moderate"),
     (0.5, "strong"), (0.7999, "strong"), (0.8, "very_strong"), (0.8001, "very_strong")],
)  # fmt: skip
def test_the_band_boundaries_match_the_stated_wording(value: float, label: str) -> None:
    assert V.band(value) == label
    assert V.band(-value) == label
    fact = _fact(relate_core(value), "relate.direction_strength")
    assert fact["values"]["strength"] == label


def test_the_relate_sentence_carries_the_exact_note() -> None:
    for lang in LANGS:
        doc = compose(relate_core(0.8), lang, {}, result_sha256=SHA)
        text = next(f["text"] for f in doc["findings"] if "rule of thumb" in f["text"] or "kural" in f["text"])  # fmt: skip
        assert BAND_NOTE[lang] in text


# --- 2. tied compare extremes ----------------------------------------------------------------------------------

TIE_HI = compare_core([group("A", 12, 50.0), group("B", 12, 62.5), group("C", 12, 62.5)], n_missing_key=0)  # fmt: skip
TIE_LO = compare_core([group("A", 12, 41.25), group("B", 12, 62.5), group("C", 12, 41.25)], n_missing_key=0)  # fmt: skip
TIE_THREE = compare_core([group("A", 12, 7.0), group("B", 12, 7.0), group("C", 12, 7.0), group("D", 12, 3.0)], n_missing_key=0)  # fmt: skip


def test_untied_extremes_carry_empty_tie_lists() -> None:
    v = _fact(compare_core(), "compare.extremes")["values"]
    assert v["hi_key"] == "B" and v["hi_also"] == [] and v["lo_also"] == []


def test_tied_extremes_are_named_in_the_fact_and_both_sentences() -> None:
    v = _fact(TIE_HI, "compare.extremes")["values"]
    assert v["hi_key"] == "B" and v["hi_also"] == ["C"] and v["lo_also"] == []
    v = _fact(TIE_LO, "compare.extremes")["values"]
    assert v["lo_key"] == "A" and v["lo_also"] == ["C"] and v["hi_also"] == []
    v = _fact(TIE_THREE, "compare.extremes")["values"]
    assert v["hi_key"] == "A" and v["hi_also"] == ["B", "C"]
    en = render_fact(_fact(TIE_HI, "compare.extremes"), "en")
    tr = render_fact(_fact(TIE_HI, "compare.extremes"), "tr")
    assert "B and C tied" in en and "B ve C eşit" in tr
    three = render_fact(_fact(TIE_THREE, "compare.extremes"), "en")
    assert "A, B and C tied" in three


@pytest.mark.parametrize("core", [TIE_HI, TIE_LO, TIE_THREE])
@pytest.mark.parametrize("lang", LANGS)
def test_documents_with_disclosed_ties_verify_and_their_claims_name_every_tied_group(
    core: dict[str, Any], lang: str
) -> None:
    doc = compose(core, lang, {}, result_sha256=SHA)
    report = _verify(doc, core)
    assert report["status"] == "verified", report
    ranking = [
        c
        for c in V.derive_claims(doc, core, result_sha256=SHA)
        if c["predicate"] == "group_ranking"
    ]
    v = _fact(core, "compare.extremes")["values"]
    keys = {tuple(c["args"]["keys"]) for c in ranking if c["args"]["rank"] == "highest"}
    assert keys == {tuple([v["hi_key"], *v["hi_also"]])}


def test_a_forged_tie_list_is_rejected() -> None:
    doc = compose(TIE_HI, "en", {}, result_sha256=SHA)
    ev = next(e for e in doc["evidence"] if e["kind"] == "compare.extremes")
    ev["values"]["hi_also"] = []  # pretend there is no tie
    assert "evidence_forged" in _reasons(_verify(_rehash(doc), TIE_HI))
    ctx = V._Context(TIE_HI, SHA, V.SMALL_N)  # noqa: SLF001
    fact = copy.deepcopy(_fact(TIE_HI, "compare.extremes"))
    fact["values"]["hi_also"] = ["A"]  # a group that is not tied
    assert V._restate(fact, ctx) == ["evidence_inconsistent"]  # noqa: SLF001


def test_the_old_one_sided_ranking_claim_is_still_rejected_as_an_undisclosed_tie() -> None:
    from test_insights_verify import one, ranking

    claim = ranking(TIE_HI, "highest", ["B"])
    assert "tie_undisclosed" in one(claim, TIE_HI)["reasons"]
    both = ranking(TIE_HI, "highest", ["B", "C"])
    assert one(both, TIE_HI)["status"] == "verified"


# --- 3. tied and truncated cluster extremes --------------------------------------------------------------------


def _tied_clusters() -> dict[str, Any]:
    core = cluster_core((6, 5, 4, 3), n_excluded=0)
    for i in (2, 3):
        core["result"]["clusters"][i]["original_units"]["f1"]["mean"] = 99.0
    return core


def test_untied_cluster_extremes_carry_scope_and_empty_tie_lists() -> None:
    v = _fact(cluster_core(), "cluster.extremes")["values"]
    assert v["hi_also"] == [] and v["lo_also"] == [] and v["n_shown"] == v["n_total"] == 2


def test_tied_cluster_extremes_name_every_tied_cluster() -> None:
    core = _tied_clusters()
    f1 = next(f for f in build_facts(core)[0] if f["kind"] == "cluster.extremes" and f["values"]["feature"] == "f1")  # fmt: skip
    assert f1["values"]["hi_id"] == 2 and f1["values"]["hi_also"] == [3]
    assert "clusters 2 and 3 tied" in render_fact(f1, "en") or "2 and 3 tied" in render_fact(
        f1, "en"
    )
    assert "eşit" in render_fact(f1, "tr")
    for lang in LANGS:
        doc = compose(core, lang, {}, result_sha256=SHA)
        assert _verify(doc, core)["status"] == "verified"


def test_cluster_extremes_over_more_than_twelve_clusters_state_their_true_scope() -> None:
    core = cluster_core(tuple([2] * 14), n_excluded=0)
    f1 = next(f for f in build_facts(core)[0] if f["kind"] == "cluster.extremes" and f["values"]["feature"] == "f1")  # fmt: skip
    assert f1["values"]["n_shown"] == 12 and f1["values"]["n_total"] == 14
    assert "first 12 of 14" in render_fact(f1, "en")
    assert "ilk 12" in render_fact(f1, "tr") and "14" in render_fact(f1, "tr")
    doc = compose(core, "en", {}, result_sha256=SHA)
    assert _verify(doc, core)["status"] == "verified"
    ctx = V._Context(core, SHA, V.SMALL_N)  # noqa: SLF001
    forged = copy.deepcopy(f1)
    forged["values"]["n_total"] = 12  # hide that clusters were left out
    assert V._restate(forged, ctx) == ["evidence_inconsistent"]  # noqa: SLF001
    forged = copy.deepcopy(f1)
    forged["values"]["hi_also"] = [12]  # a cluster outside the displayed scope
    assert V._restate(forged, ctx) == ["evidence_inconsistent"]  # noqa: SLF001


# --- 4. relate small-n caution ---------------------------------------------------------------------------------


def _small_relate(n_used: int) -> dict[str, Any]:
    return relate_core(-0.42, n_used=n_used, n_total=n_used + 2, x_only=2)


@pytest.mark.parametrize("n_used", [3, 8, 9])
@pytest.mark.parametrize("lang", LANGS)
def test_a_correlation_on_fewer_than_ten_valid_pairs_carries_the_caution(n_used: int, lang: str) -> None:  # fmt: skip
    core = _small_relate(n_used)
    doc = compose(core, lang, {}, result_sha256=SHA)
    ids = [x["id"] for x in doc["limitations"]]
    assert "l.relate_n" in ids
    assert _verify(doc, core)["status"] == "verified", _verify(doc, core)
    claims = V.derive_claims(doc, core, result_sha256=SHA)
    hedges = {c["hedge"] for c in claims if c["predicate"].startswith("association_")}
    assert hedges == {"tentative"}


@pytest.mark.parametrize("n_used", [10, 11, 24])
def test_ten_or_more_valid_pairs_carry_no_caution(n_used: int) -> None:
    core = _small_relate(n_used)
    doc = compose(core, "en", {}, result_sha256=SHA)
    assert "l.relate_n" not in [x["id"] for x in doc["limitations"]]
    assert _verify(doc, core)["status"] == "verified"


def test_dropping_or_adding_the_caution_is_detected() -> None:
    core = _small_relate(8)
    doc = compose(core, "en", {}, result_sha256=SHA)
    doc["limitations"] = [x for x in doc["limitations"] if x["id"] != "l.relate_n"]
    assert "limitation_missing" in _reasons(_verify(_rehash(doc), core))
    big = _small_relate(24)
    doc = compose(big, "en", {}, result_sha256=SHA)
    extra = compose(core, "en", {}, result_sha256=SHA)["limitations"]
    doc["limitations"] = [*doc["limitations"], next(x for x in extra if x["id"] == "l.relate_n")]
    assert "limitation_unexpected" in _reasons(_verify(_rehash(doc), big))


def test_the_policy_default_equals_the_producer_threshold_and_is_a_parameter() -> None:
    assert V.SMALL_N == 10
    core = _small_relate(8)
    doc = compose(core, "en", {}, result_sha256=SHA)
    # a trusted caller that sets another policy sees a document that does not match it
    assert "limitation_unexpected" in _reasons(_verify(doc, core, small_n=5))


# --- 5. old and new goldens ------------------------------------------------------------------------------------


def test_every_gap_changed_only_its_own_fixture_documents() -> None:
    """Fixtures with no tie, no truncation and 24 valid pairs differ from /2 only in ``identity`` and the band note."""
    for name in ("compare", "cluster", "inspect"):
        doc = compose(FIXTURES[name], "en", {}, result_sha256=SHA)
        assert doc["identity"]["template_version"] == "axiom.insight.templates/3"
        assert doc["version"] == "axiom.insight/1"


# --- 6. corr_matrix: the verifier is reconciled with T4 --------------------------------------------------------

MATRICES = {
    "pairwise_undefined": matrix_core(),
    "pairwise_complete": matrix_core(undefined_pair=False),
    "listwise": matrix_core(listwise=True, undefined_pair=False),
    "spearman": matrix_core(method="spearman"),
    "not_psd": matrix_core(psd=True),
}


@pytest.mark.parametrize("name", MATRICES)
@pytest.mark.parametrize("lang", LANGS)
def test_matrix_documents_verify_and_derive_no_claims(name: str, lang: str) -> None:
    core = MATRICES[name]
    doc = compose(core, lang, {}, result_sha256=SHA)
    report = _verify(doc, core)
    assert report["status"] == "verified", report
    assert (
        report["claims"] == []
    )  # the closed vocabulary has no matrix predicate: nothing is claimed
    assert report["scope"]["complete"] is False


def test_the_matrix_operation_licenses_descriptive_claims_only() -> None:
    assert V.ANALYSIS_LEVEL["corr_matrix"] == "descriptive"


@pytest.mark.parametrize("name", MATRICES)
def test_every_stored_matrix_value_is_checked_against_the_core_result(name: str) -> None:
    core = MATRICES[name]
    ctx = V._Context(core, SHA, V.SMALL_N)  # noqa: SLF001
    checked = 0
    for fact in ctx.fact_list:
        assert V._restate(fact, ctx) == [], fact["kind"]  # noqa: SLF001
        for key, value in fact["values"].items():
            forged = copy.deepcopy(fact)
            if isinstance(value, bool) or value is None:
                continue
            if isinstance(value, (int, float)):
                forged["values"][key] = value + 1
            elif isinstance(value, str):
                forged["values"][key] = value + "x"
            elif isinstance(value, list):
                forged["values"][key] = [*value, copy.deepcopy(value[-1])] if value else [1]
            else:
                continue
            assert V._restate(forged, ctx), (fact["kind"], key)  # noqa: SLF001
            checked += 1
    assert checked > 10


def test_a_matrix_document_with_a_forged_pair_or_missing_limitation_is_rejected() -> None:
    core = MATRICES["pairwise_undefined"]
    doc = compose(core, "en", {}, result_sha256=SHA)
    ev = next(e for e in doc["evidence"] if e["kind"] == "corr_matrix.strongest_positive")
    ev["values"]["coefficient"] = 0.95
    assert "evidence_forged" in _reasons(_verify(_rehash(doc), core))
    doc = compose(core, "en", {}, result_sha256=SHA)
    doc["limitations"] = [x for x in doc["limitations"] if x["id"] != "l.undefined"]
    assert "limitation_missing" in _reasons(_verify(_rehash(doc), core))
    doc = compose(core, "en", {}, result_sha256=SHA)
    doc["limitations"] = [x for x in doc["limitations"] if x["id"] != "l.corr_matrix_missing"]
    assert "limitation_missing" in _reasons(_verify(_rehash(doc), core))


def test_matrix_column_names_that_render_identically_are_ambiguous() -> None:
    core = matrix_core()
    core["result"]["columns"] = ["a", "a\t", "c"]
    doc = compose(core, "en", {}, result_sha256=SHA)
    report = _verify(doc, core)
    assert report["status"] != "verified"
    assert "subject_ambiguous" in _reasons(report)


def test_matrix_claims_stay_unsupported() -> None:
    # a claim of any supported predicate against a matrix result is an operation mismatch, never verified
    from test_insights_verify import direction, one

    core = matrix_core()
    claim = direction(relate_core(), "negative")
    out = one({**claim, "args": {**claim["args"], "evidence": []}}, core)
    assert out["status"] != "verified"


def test_the_verifiers_independent_constants_equal_the_producers() -> None:
    from axiom_studio.insights import facts as F
    from axiom_studio.insights import texts as T

    assert V.RELATE_N_LIMITATION == T.RELATE_SMALL_N_LIMITATION
    assert V.SMALL_N == T.RELATE_SMALL_N == 10
    assert V.DISPLAY_MATRIX_PAIRS == F.MAX_MATRIX_PAIRS == 6
