"""Curated, versioned, bilingual catalogue of hypotheses and follow-up analyses (CATALOGUE_VERSION).

A *hypothesis* is a conditional, clearly labelled possibility to test; it is offered only when its applicability rule
holds for the actual result (and, for economic ones, only when the person has said what the columns mean through the
closed Context vocabulary: column names alone are never used to assume a field, a unit, a period or a place). A
*follow-up* is a supported existing operation with a plan the person can load into the Builder; it is never run
automatically and always passes the normal Guard review. Anything unsupported is shown as future research.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

#: Closed vocabulary of column meanings a person can attach (Context). Nothing else is ever inferred.
CONTEXT_TAGS = (
    "output_per_capita",
    "income",
    "education",
    "unemployment",
    "investment",
    "inflation",
    "population",
    "geographic_region",
)
MAX_CONTEXT_ENTRIES = 8
OUTPUT = {"output_per_capita", "income"}


@dataclass(frozen=True)
class Hypothesis:
    id: str
    ops: tuple[str, ...]
    text: dict[str, str]
    needs: tuple[
        frozenset[str], ...
    ] = ()  # every set must be matched by at least one tagged involved column
    cond: Callable[[list[dict[str, Any]]], bool] | None = None
    priority: int = 50
    economic: bool = False


def _any(facts: list[dict[str, Any]], kind: str, test: Callable[[dict[str, Any]], bool]) -> bool:
    return any(f["kind"] == kind and test(f["values"]) for f in facts)


def _excluded(facts: list[dict[str, Any]]) -> bool:
    return (
        _any(facts, "relate.exclusion", lambda v: True)
        or _any(facts, "cluster.overview", lambda v: (v["n_excluded"] or 0) > 0)
        or _any(facts, "inspect.missing", lambda v: True)
        or _any(facts, "compare.scope", lambda v: (v["n_missing_key"] or 0) > 0)
        or _any(facts, "compare.group", lambda v: (v["n_missing"] or 0) > 0)
    )


HYPOTHESES: tuple[Hypothesis, ...] = (
    Hypothesis(
        "h.confounding",
        ("relate", "compare", "cluster"),
        {
            "en": "A third factor related to the columns involved could produce this pattern without a direct effect between them (confounding). Candidates are factors that differ across rows and are not part of this analysis.",
            "tr": "İlgili sütunlarla ilişkili üçüncü bir etken, aralarında doğrudan bir etki olmadan bu örüntüyü doğurabilir (karıştırıcı etken). Adaylar, satırlar arasında farklılaşan ve bu analizde yer almayan etkenlerdir.",
        },
        priority=10,
    ),
    Hypothesis(
        "h.reverse",
        ("relate",),
        {
            "en": "The influence could run the other way, or in both directions at once (reverse causality, simultaneity). This analysis cannot tell the direction apart.",
            "tr": "Etki ters yönde ya da aynı anda iki yönde işliyor olabilir (ters nedensellik, eşanlılık). Bu analiz yönü ayırt edemez.",
        },
        priority=11,
    ),
    Hypothesis(
        "h.aggregation",
        ("relate", "compare", "cluster"),
        {
            "en": "If each row is itself an aggregate (a region, a firm, a country), a pattern across rows need not hold for the units inside them (ecological fallacy). Whether rows are aggregates is something only you can say.",
            "tr": "Her satır kendisi bir toplamsa (bir bölge, firma, ülke), satırlar arası bir örüntü içlerindeki birimler için geçerli olmak zorunda değildir (ekolojik yanılgı). Satırların toplam olup olmadığını yalnızca siz söyleyebilirsiniz.",
        },
        priority=30,
    ),
    Hypothesis(
        "h.composition",
        ("compare",),
        {
            "en": "Differences between groups may reflect a different composition inside the groups (for example the mix of units or sizes) rather than a property of the groups as such.",
            "tr": "Gruplar arasındaki farklar, grupların kendisinden çok grupların içindeki farklı bileşimi (örneğin birimlerin veya büyüklüklerin karışımı) yansıtıyor olabilir.",
        },
        priority=12,
    ),
    Hypothesis(
        "h.measurement",
        ("relate", "compare", "inspect", "cluster"),
        {
            "en": "Definitions, units, collection methods or time reference may differ across rows or columns in ways this analysis cannot see. Check that the values are comparable before reading differences as substantive.",
            "tr": "Tanımlar, birimler, toplama yöntemleri veya zaman referansı satırlar ya da sütunlar arasında bu analizin göremeyeceği biçimde farklı olabilir. Farkları anlamlı saymadan önce değerlerin karşılaştırılabilir olduğunu kontrol edin.",
        },
        priority=40,
    ),
    Hypothesis(
        "h.outliers_relate",
        ("relate",),
        {
            "en": "A high coefficient can be driven by a few extreme rows. A plot of the two columns shows whether the pattern holds across the whole range or rests on a handful of points.",
            "tr": "Yüksek bir katsayı birkaç uç satırdan kaynaklanabilir. İki sütunun grafiği, örüntünün tüm aralıkta geçerli mi yoksa bir avuç noktaya mı dayandığını gösterir.",
        },
        cond=lambda f: _any(
            f,
            "relate.association",
            lambda v: v["coefficient"] is not None and abs(v["coefficient"]) >= 0.5,
        ),
        priority=20,
    ),
    Hypothesis(
        "h.outliers_inspect",
        ("inspect",),
        {
            "en": "Where the mean sits clearly away from the median, a few unusually large or small values could be pulling the mean. The histogram of that column can show whether that is the case.",
            "tr": "Ortalama ortancadan belirgin biçimde uzaktaysa, olağandışı büyük ya da küçük birkaç değer ortalamayı çekiyor olabilir. O sütunun histogramı durumu gösterebilir.",
        },
        cond=lambda f: _any(f, "inspect.asymmetry", lambda v: v["ratio_to_iqr"] >= 0.25),
        priority=20,
    ),
    Hypothesis(
        "h.small_groups",
        ("compare",),
        {
            "en": "Groups with few values (fewer than 10 here) give unstable means; a large difference involving such a group may mostly reflect chance variation in a small sample.",
            "tr": "Az değerli gruplar (burada 10'dan az) kararsız ortalamalar verir; böyle bir grubu içeren büyük bir fark çoğunlukla küçük örneklemdeki rastlantısal değişimi yansıtıyor olabilir.",
        },
        cond=lambda f: _any(f, "compare.balance", lambda v: v["n_min"] < 10),
        priority=13,
    ),
    Hypothesis(
        "h.selection",
        ("relate", "compare", "cluster", "inspect"),
        {
            "en": "Rows left out because of missing values may differ systematically from the rest. If so, the result describes the complete rows, not all rows.",
            "tr": "Eksik değerler nedeniyle dışarıda kalan satırlar diğerlerinden sistematik olarak farklı olabilir. Öyleyse sonuç tüm satırları değil, eksiksiz satırları betimler.",
        },
        cond=_excluded,
        priority=14,
    ),
    Hypothesis(
        "h.nonlinear",
        ("relate",),
        {
            "en": "A weak Pearson coefficient can hide a curved or step-like relationship. The Spearman coefficient and a plot can show whether a monotonic pattern exists.",
            "tr": "Zayıf bir Pearson katsayısı eğrisel ya da basamaklı bir ilişkiyi gizleyebilir. Spearman katsayısı ve bir grafik, tekdüze bir örüntü olup olmadığını gösterebilir.",
        },
        cond=lambda f: _any(
            f,
            "relate.association",
            lambda v: (
                v["method"] == "pearson"
                and v["coefficient"] is not None
                and abs(v["coefficient"]) < 0.3
            ),
        ),
        priority=21,
    ),
    Hypothesis(
        "h.arbitrary_clusters",
        ("cluster",),
        {
            "en": "Different features, scaling, k or seed could give a different grouping. The grouping shows how this sample divides on these features, not necessarily natural categories.",
            "tr": "Farklı özellikler, ölçekleme, k ya da tohum farklı bir gruplama verebilir. Gruplama, bu örneğin bu özellikler üzerinde nasıl bölündüğünü gösterir; doğal kategorileri göstermesi gerekmez.",
        },
        priority=15,
    ),
    # economic hypotheses: only with explicit context
    Hypothesis(
        "h.human_capital",
        ("relate",),
        {
            "en": "Given your context (an education column and an output or income column), one hypothesis to test is a human-capital channel: more skilled workers may be more productive and earn more. The same pattern could also arise because richer places can afford more education, so the direction is open.",
            "tr": "Verdiğiniz bağlama göre (bir eğitim sütunu ve bir üretim ya da gelir sütunu), sınanacak bir hipotez beşeri sermaye kanalıdır: daha nitelikli çalışanlar daha verimli olabilir ve daha çok kazanabilir. Aynı örüntü, zengin yerlerin eğitime daha çok kaynak ayırabilmesinden de doğabilir; bu yüzden yön açıktır.",
        },
        needs=(frozenset({"education"}), frozenset(OUTPUT)),
        economic=True,
        priority=5,
    ),
    Hypothesis(
        "h.agglomeration",
        ("relate", "compare", "cluster"),
        {
            "en": "Given your context (a population or size column and an output or income column), one hypothesis is agglomeration: larger or denser places can raise productivity through matching, sharing and learning. It could equally reflect which firms and workers choose to locate there.",
            "tr": "Verdiğiniz bağlama göre (bir nüfus ya da büyüklük sütunu ve bir üretim ya da gelir sütunu), bir hipotez yığılma ekonomileridir: daha büyük veya yoğun yerler eşleşme, paylaşım ve öğrenme yoluyla verimliliği artırabilir. Aynı şekilde hangi firma ve çalışanların oraya yerleşmeyi seçtiğini de yansıtabilir.",
        },
        needs=(frozenset({"population"}), frozenset(OUTPUT)),
        economic=True,
        priority=6,
    ),
    Hypothesis(
        "h.sector_mix",
        ("compare", "cluster"),
        {
            "en": "Given your context (regions and an output or income column), differences between regions could reflect a different mix of industries and services (sector composition) rather than different productivity within the same sector. This is a hypothesis; the data here has no sector information.",
            "tr": "Verdiğiniz bağlama göre (bölgeler ve bir üretim ya da gelir sütunu), bölgeler arasındaki farklar aynı sektör içindeki farklı verimlilikten çok farklı sanayi ve hizmet karışımını (sektör bileşimi) yansıtıyor olabilir. Bu bir hipotezdir; buradaki veride sektör bilgisi yoktur.",
        },
        needs=(frozenset({"geographic_region"}), frozenset(OUTPUT)),
        economic=True,
        priority=7,
    ),
    Hypothesis(
        "h.investment",
        ("relate",),
        {
            "en": "Given your context (an investment column and an output or income column), one hypothesis is capital deepening: more capital per worker may raise output per worker. Alternatively, higher-income places may invest more.",
            "tr": "Verdiğiniz bağlama göre (bir yatırım sütunu ve bir üretim ya da gelir sütunu), bir hipotez sermaye derinleşmesidir: çalışan başına daha fazla sermaye, çalışan başına üretimi artırabilir. Alternatif olarak yüksek gelirli yerler daha çok yatırım yapıyor olabilir.",
        },
        needs=(frozenset({"investment"}), frozenset(OUTPUT)),
        economic=True,
        priority=8,
    ),
    Hypothesis(
        "h.labour_market",
        ("relate", "compare", "cluster"),
        {
            "en": "Given your context (an unemployment column and an output or income column), weaker labour markets and lower incomes can accompany each other through demand conditions, skills mismatch or migration. The data here cannot separate these channels.",
            "tr": "Verdiğiniz bağlama göre (bir işsizlik sütunu ve bir üretim ya da gelir sütunu), zayıf işgücü piyasaları ve düşük gelirler talep koşulları, beceri uyumsuzluğu veya göç yoluyla birlikte görülebilir. Buradaki veri bu kanalları ayıramaz.",
        },
        needs=(frozenset({"unemployment"}), frozenset(OUTPUT)),
        economic=True,
        priority=9,
    ),
    Hypothesis(
        "h.price_level",
        ("relate", "compare", "cluster"),
        {
            "en": "Given your context (an output-per-capita or income column), check whether its values are nominal or adjusted for prices and for living costs across places and periods. Differences in price levels can create or hide gaps.",
            "tr": "Verdiğiniz bağlama göre (kişi başına üretim ya da gelir sütunu), değerlerin nominal mi yoksa fiyatlara ve yerler ile dönemler arası yaşam maliyetine göre düzeltilmiş mi olduğunu kontrol edin. Fiyat düzeyi farkları boşlukları yaratabilir ya da gizleyebilir.",
        },
        needs=(frozenset(OUTPUT),),
        economic=True,
        priority=16,
    ),
    Hypothesis(
        "h.inflation",
        ("relate", "compare", "cluster"),
        {
            "en": "Given your context (an inflation column), its relation with real activity can depend on the period and on whether demand or supply shocks dominate. A single cross-section like this one cannot separate these.",
            "tr": "Verdiğiniz bağlama göre (bir enflasyon sütunu), enflasyonun reel faaliyetle ilişkisi döneme ve talep ya da arz şoklarından hangisinin baskın olduğuna bağlı olabilir. Böyle tek bir kesit bunları ayıramaz.",
        },
        needs=(frozenset({"inflation"}),),
        economic=True,
        priority=17,
    ),
)
HYPOTHESIS_BY_ID = {h.id: h for h in HYPOTHESES}


def involved_columns(facts: list[dict[str, Any]]) -> list[str]:
    seen: dict[str, None] = {}
    for f in facts:
        for c in f["columns"]:
            seen[c] = None
    return list(seen)


def applicable_hypotheses(
    op: str, facts: list[dict[str, Any]], context: dict[str, str]
) -> list[Hypothesis]:
    cols = set(involved_columns(facts))
    tags = {tag for name, tag in context.items() if name in cols}
    out = []
    for h in HYPOTHESES:
        if op not in h.ops:
            continue
        if h.needs and not all(tags & need for need in h.needs):
            continue
        if h.cond is not None and not h.cond(facts):
            continue
        out.append(h)
    return sorted(out, key=lambda h: (h.priority, h.id))


@dataclass(frozen=True)
class Followup:
    id: str
    ops: tuple[str, ...]
    text: dict[str, str]
    build: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any] | None] = field(compare=False)
    priority: int = 50


def _cols(core: dict[str, Any]) -> list[dict[str, str]]:
    return core["inputs"]["columns"]


def _numeric(core: dict[str, Any], exclude: set[str]) -> list[str]:
    return [c["name"] for c in _cols(core) if c["kind"] == "numeric" and c["name"] not in exclude]


def _group_col(core: dict[str, Any], hints: dict[str, Any]) -> str | None:
    """A text column with a plausible number of groups (2 to 12), only when the loaded dataset says how many exist."""
    distinct = hints.get("distinct") or {}
    best = None
    for c in _cols(core):
        n = distinct.get(c["name"])
        if (
            c["kind"] == "text"
            and isinstance(n, int)
            and 2 <= n <= 12
            and (best is None or n < distinct[best])
        ):
            best = c["name"]
    return best


def _cluster_plan(features: list[str], k: int) -> dict[str, Any]:
    return {"operation": "cluster", "features": features, "k": k}


FOLLOWUPS: tuple[Followup, ...] = (
    Followup(
        "n.relate_other_method",
        ("relate",),
        {
            "en": "Run the other correlation method on the same two columns to see whether a linear and a rank-based reading agree.",
            "tr": "Doğrusal ve sıra tabanlı okumaların uyuşup uyuşmadığını görmek için aynı iki sütunda diğer korelasyon yöntemini çalıştırın.",
        },
        lambda c, h: {
            "operation": "relate",
            "x": c["plan"]["x"],
            "y": c["plan"]["y"],
            "method": "spearman" if c["plan"]["method"] == "pearson" else "pearson",
        },
        10,
    ),
    Followup(
        "n.inspect_pair",
        ("relate",),
        {
            "en": "Inspect both columns separately (counts, missing values, mean, median, range) before relying on the coefficient.",
            "tr": "Katsayıya güvenmeden önce iki sütunu ayrı ayrı inceleyin (sayılar, eksik değerler, ortalama, ortanca, aralık).",
        },
        lambda c, h: {"operation": "inspect", "columns": [c["plan"]["x"], c["plan"]["y"]]},
        11,
    ),
    Followup(
        "n.compare_by_group",
        ("relate",),
        {
            "en": "Compare the second column across the groups of a text column to see whether the pattern could be a group effect.",
            "tr": "Örüntünün bir grup etkisi olup olmadığını görmek için ikinci sütunu bir metin sütununun grupları arasında karşılaştırın.",
        },
        lambda c, h: (
            {"operation": "compare", "group_by": g, "measure": c["plan"]["y"]}
            if (g := _group_col(c, h))
            else None
        ),
        12,
    ),
    Followup(
        "n.cluster_pair",
        ("relate",),
        {
            "en": "Cluster the rows on the two columns (you choose k) to see whether the sample splits into distinct groups.",
            "tr": "Örneğin ayrı gruplara bölünüp bölünmediğini görmek için satırları iki sütun üzerinde kümeleyin (k'yi siz seçersiniz).",
        },
        lambda c, h: _cluster_plan([c["plan"]["x"], c["plan"]["y"]], 3),
        13,
    ),
    Followup(
        "n.inspect_measure",
        ("compare",),
        {
            "en": "Inspect the measured column on its own to see its overall spread and missing values.",
            "tr": "Genel yayılımını ve eksik değerlerini görmek için ölçülen sütunu tek başına inceleyin.",
        },
        lambda c, h: {"operation": "inspect", "columns": [c["plan"]["measure"]]},
        10,
    ),
    Followup(
        "n.relate_measure",
        ("compare",),
        {
            "en": "Relate the measured column to another numeric column to see whether another variable moves with it.",
            "tr": "Başka bir değişkenin onunla birlikte hareket edip etmediğini görmek için ölçülen sütunu başka bir sayısal sütunla ilişkilendirin.",
        },
        lambda c, h: (
            {"operation": "relate", "x": c["plan"]["measure"], "y": o[0], "method": "spearman"}
            if (o := _numeric(c, {c["plan"]["measure"]}))
            else None
        ),
        11,
    ),
    Followup(
        "n.relate_numeric_pair",
        ("inspect",),
        {
            "en": "Relate the first two numeric columns to see whether they move together.",
            "tr": "Birlikte hareket edip etmediklerini görmek için ilk iki sayısal sütunu ilişkilendirin.",
        },
        lambda c, h: (
            {"operation": "relate", "x": n[0], "y": n[1], "method": "spearman"}
            if len(n := _numeric(c, set())) >= 2
            else None
        ),
        10,
    ),
    Followup(
        "n.compare_numeric_by_group",
        ("inspect",),
        {
            "en": "Compare a numeric column across the groups of a text column to see whether groups differ.",
            "tr": "Grupların farklı olup olmadığını görmek için bir sayısal sütunu bir metin sütununun grupları arasında karşılaştırın.",
        },
        lambda c, h: (
            {"operation": "compare", "group_by": g, "measure": n[0]}
            if (g := _group_col(c, h)) and (n := _numeric(c, set()))
            else None
        ),
        11,
    ),
    Followup(
        "n.inspect_features",
        ("cluster",),
        {
            "en": "Inspect the clustering features on their own to check their spread and missing values.",
            "tr": "Yayılımlarını ve eksik değerlerini kontrol etmek için kümeleme özelliklerini tek başına inceleyin.",
        },
        lambda c, h: {"operation": "inspect", "columns": list(c["plan"]["features"])},
        10,
    ),
    Followup(
        "n.cluster_k_plus",
        ("cluster",),
        {
            "en": "Re-run with one more cluster to see how stable the grouping is to k.",
            "tr": "Gruplamanın k'ye ne kadar duyarlı olduğunu görmek için bir küme fazlasıyla yeniden çalıştırın.",
        },
        lambda c, h: (
            _cluster_plan(list(c["plan"]["features"]), int(c["plan"]["k"]) + 1)
            if int(c["plan"]["k"]) < 20
            else None
        ),
        11,
    ),
    Followup(
        "n.cluster_k_minus",
        ("cluster",),
        {
            "en": "Re-run with one fewer cluster to see how stable the grouping is to k.",
            "tr": "Gruplamanın k'ye ne kadar duyarlı olduğunu görmek için bir küme eksiğiyle yeniden çalıştırın.",
        },
        lambda c, h: (
            _cluster_plan(list(c["plan"]["features"]), int(c["plan"]["k"]) - 1)
            if int(c["plan"]["k"]) > 2
            else None
        ),
        12,
    ),
    Followup(
        "n.relate_features",
        ("cluster",),
        {
            "en": "Relate the first two clustering features to see how strongly they move together.",
            "tr": "Birlikte ne kadar güçlü hareket ettiklerini görmek için ilk iki kümeleme özelliğini ilişkilendirin.",
        },
        lambda c, h: {
            "operation": "relate",
            "x": c["plan"]["features"][0],
            "y": c["plan"]["features"][1],
            "method": "spearman",
        },
        13,
    ),
)
FOLLOWUP_BY_ID = {f.id: f for f in FOLLOWUPS}

#: Shown as future research only: never offered as something this product can run.
FUTURE_RESEARCH = {
    "x.design": {
        "ops": ("relate", "compare", "cluster"),
        "text": {
            "en": "Testing a causal explanation needs a design this product does not provide (for example regression that adjusts for other factors, changes over time, or an experiment). That is future research, not something available here.",
            "tr": "Nedensel bir açıklamayı sınamak, bu ürünün sunmadığı bir tasarım gerektirir (örneğin diğer etkenleri kontrol eden regresyon, zaman içindeki değişimler veya bir deney). Bu, burada mevcut olmayan gelecekteki bir araştırmadır.",
        },
    },
}
