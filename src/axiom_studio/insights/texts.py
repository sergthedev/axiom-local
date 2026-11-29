"""Localized templates (English and Turkish) for findings, limitations, hypotheses and follow-ups.

All wording is fixed here and versioned (TEMPLATE_VERSION). A finding sentence only restates values taken from a fact;
a hypothesis sentence is always conditional ("could", "may", "one possibility to test") and never states a cause;
nothing claims significance, an effect size, a forecast or a causal conclusion that the Core did not compute.
"""

from __future__ import annotations

from typing import Any

from . import fmt

METHOD = {
    "pearson": {"en": "Pearson", "tr": "Pearson"},
    "spearman": {"en": "Spearman rank", "tr": "Spearman sıra"},
}
UNDEFINED = {
    "insufficient_data": {"en": "too few usable rows", "tr": "yeterli kullanılabilir satır yok"},
    "constant_input": {"en": "one variable is constant", "tr": "değişkenlerden biri sabit"},
    "near_constant_input": {
        "en": "one variable is almost constant",
        "tr": "değişkenlerden biri neredeyse sabit",
    },
    "requires_n_ge_2": {"en": "needs at least two values", "tr": "en az iki değer gerekir"},
    "overflow_exceeds_float64": {
        "en": "the exact value exceeds the number range",
        "tr": "kesin değer sayı aralığını aşıyor",
    },
    "underflow_to_zero": {"en": "the result rounds to zero", "tr": "sonuç sıfıra yuvarlanıyor"},
}
STRENGTH = {
    "negligible": {"en": "negligible", "tr": "ihmal edilebilir"},
    "weak": {"en": "weak", "tr": "zayıf"},
    "moderate": {"en": "moderate", "tr": "orta"},
    "strong": {"en": "strong", "tr": "güçlü"},
    "very_strong": {"en": "very strong", "tr": "çok güçlü"},
}
BAND_NOTE = {
    "en": "|coefficient| under 0.1 negligible, 0.1 to 0.3 weak, 0.3 to 0.5 moderate, 0.5 to 0.8 strong, above 0.8 very strong",
    "tr": "|katsayı| 0,1 altı ihmal edilebilir, 0,1-0,3 zayıf, 0,3-0,5 orta, 0,5-0,8 güçlü, 0,8 üstü çok güçlü",
}
SCALING = {
    "standard_ddof0": {
        "en": "features standardized to mean 0 and unit variance",
        "tr": "özellikler ortalaması 0 ve varyansı 1 olacak şekilde standartlaştırıldı",
    },
}


def _l(d: dict[str, str], lang: str) -> str:
    return d[lang]


def _join(items: list[str], lang: str) -> str:
    if len(items) <= 1:
        return "".join(items)
    word = "and" if lang == "en" else "ve"
    return ", ".join(items[:-1]) + f" {word} " + items[-1]


def _s(v: Any, lang: str) -> str:
    return fmt.stat(v, lang) if isinstance(v, (int, float)) else "—"


def render_fact(fact: dict[str, Any], lang: str) -> str:
    """The sentence for one fact. Every number comes from ``fact['values']`` through ``fmt``."""
    k, v = fact["kind"], fact["values"]
    en = lang == "en"
    if k == "relate.association":
        m = _l(METHOD[v["method"]], lang)
        if v["coefficient"] is None:
            why = _l(
                UNDEFINED.get(
                    v["undefined"], {"en": str(v["undefined"]), "tr": str(v["undefined"])}
                ),
                lang,
            )
            return (f"The {m} correlation between {v['x']} and {v['y']} is undefined ({why}); the Core computed no coefficient."
                    if en else f"{v['x']} ile {v['y']} arasındaki {m} korelasyonu tanımsız ({why}); Core bir katsayı hesaplamadı.")  # fmt: skip
        c = fmt.fixed(v["coefficient"], 3, lang)
        n, t = fmt.integer(v["n_used"], lang), fmt.integer(v["n_total"], lang)
        return (f"{m} correlation between {v['x']} and {v['y']}: {c} (based on {n} of {t} rows)."
                if en else f"{v['x']} ile {v['y']} arasındaki {m} korelasyonu: {c} ({t} satırın {n} tanesine dayanır).")  # fmt: skip
    if k == "relate.direction_strength":
        s = _l(STRENGTH[v["strength"]], lang)
        if v["sign"] == "positive":
            d = (
                f"positive (higher {v['x']} goes with higher {v['y']} in this sample)"
                if en
                else f"pozitif (bu örnekte {v['x']} yükseldikçe {v['y']} de yüksek)"
            )
        elif v["sign"] == "negative":
            d = (
                f"negative (higher {v['x']} goes with lower {v['y']} in this sample)"
                if en
                else f"negatif (bu örnekte {v['x']} yükseldikçe {v['y']} düşük)"
            )
        else:
            d = "zero in this sample" if en else "bu örnekte sıfır"
        band = BAND_NOTE[lang]
        return (f"The association is {d} and {s} by a conventional rule of thumb ({band}). That rule depends on the field and is not a significance test."
                if en else f"İlişki {d} ve alışılmış bir pratik kurala göre {s} ({band}). Bu kural alana göre değişir ve bir anlamlılık testi değildir.")  # fmt: skip
    if k == "relate.exclusion":
        n, xo, yo, bo = (
            fmt.integer(v[a] or 0, lang) for a in ("n_excluded", "x_only", "y_only", "both")
        )
        return (f"{n} rows were left out because of missing values: {xo} missing only {v['x']}, {yo} missing only {v['y']}, {bo} missing both."
                if en else f"{n} satır eksik değerler nedeniyle dışarıda kaldı: yalnızca {v['x']} eksik {xo}, yalnızca {v['y']} eksik {yo}, ikisi de eksik {bo}.")  # fmt: skip
    if k == "inspect.scope":
        note = ""
        if v["n_shown"] < v["n_columns"]:
            note = (
                f" (the first {v['n_shown']} are described here)"
                if en
                else f" (burada ilk {v['n_shown']} tanesi anlatılıyor)"
            )
        return (f"{fmt.integer(v['n_rows'], lang)} rows; {fmt.integer(v['n_columns'], lang)} columns inspected{note}."
                if en else f"{fmt.integer(v['n_rows'], lang)} satır; {fmt.integer(v['n_columns'], lang)} sütun incelendi{note}.")  # fmt: skip
    if k == "inspect.numeric":
        head = (f"{v['name']}: {fmt.integer(v['n_valid'], lang)} valid of {fmt.integer(v['n_total'], lang)} values ({fmt.integer(v['n_missing'], lang)} missing)"
                if en else f"{v['name']}: {fmt.integer(v['n_total'], lang)} değerin {fmt.integer(v['n_valid'], lang)} tanesi geçerli ({fmt.integer(v['n_missing'], lang)} eksik)")  # fmt: skip
        parts = []
        if v["mean"] is not None:
            parts.append(f"mean {_s(v['mean'], lang)}" if en else f"ortalama {_s(v['mean'], lang)}")
        if v["median"] is not None:
            parts.append(
                f"median {_s(v['median'], lang)}" if en else f"ortanca {_s(v['median'], lang)}"
            )
        if v["q1"] is not None and v["q3"] is not None:
            parts.append(
                f"quartiles {_s(v['q1'], lang)} and {_s(v['q3'], lang)}"
                if en
                else f"çeyrekler {_s(v['q1'], lang)} ve {_s(v['q3'], lang)}"
            )
        if v["min"] is not None and v["max"] is not None:
            parts.append(
                f"range {_s(v['min'], lang)} to {_s(v['max'], lang)}"
                if en
                else f"aralık {_s(v['min'], lang)} - {_s(v['max'], lang)}"
            )
        if v["sample_sd"] is not None:
            parts.append(
                f"sample standard deviation {_s(v['sample_sd'], lang)}"
                if en
                else f"örneklem standart sapması {_s(v['sample_sd'], lang)}"
            )
        text = head + ("; " + "; ".join(parts) if parts else "") + "."
        if v["undefined"]:
            names = ", ".join(v["undefined"])
            text += (
                f" Not defined by the Core: {names}."
                if en
                else f" Core tarafından tanımlanmayanlar: {names}."
            )
        return text
    if k == "inspect.asymmetry":
        pct = fmt.percent(v["ratio_to_iqr"], lang)
        if v["direction"] == "equal":
            return (
                f"{v['name']}: the mean equals the median."
                if en
                else f"{v['name']}: ortalama ortancaya eşit."
            )
        d = fmt.stat(abs(v["difference"]), lang)
        if en:
            return f"{v['name']}: the mean is {d} {v['direction']} the median ({pct} of the interquartile range). This compares two computed values; it is not a skewness estimate."
        word = "üstünde" if v["direction"] == "above" else "altında"
        return f"{v['name']}: ortalama ortancanın {d} {word} (çeyrekler arası genişliğin {pct} kadarı). Bu, hesaplanmış iki değerin karşılaştırmasıdır; çarpıklık tahmini değildir."
    if k == "inspect.text":
        return (f"{v['name']}: text column, {fmt.integer(v['n_valid'], lang)} valid of {fmt.integer(v['n_total'], lang)} values ({fmt.integer(v['n_missing'], lang)} missing)."
                if en else f"{v['name']}: metin sütunu, {fmt.integer(v['n_total'], lang)} değerin {fmt.integer(v['n_valid'], lang)} tanesi geçerli ({fmt.integer(v['n_missing'], lang)} eksik).")  # fmt: skip
    if k == "inspect.missing":
        items = ", ".join(
            f"{c['name']} ({fmt.integer(c['n_missing'], lang)})" for c in v["columns"]
        )
        return f"Missing values: {items}." if en else f"Eksik değerler: {items}."
    if k == "compare.scope":
        note = ""
        if v["n_shown"] < v["n_groups"]:
            note = (
                f" (the first {v['n_shown']} groups are listed here)"
                if en
                else f" (burada ilk {v['n_shown']} grup listeleniyor)"
            )
        nm = fmt.integer(v["n_missing_key"] or 0, lang)
        return (f"{v['measure']} compared across {fmt.integer(v['n_groups'], lang)} groups of {v['group_by']}, from {fmt.integer(v['n_rows'], lang)} rows; {nm} rows without a group value were left out{note}."
                if en else f"{v['measure']}, {v['group_by']} sütununun {fmt.integer(v['n_groups'], lang)} grubu arasında {fmt.integer(v['n_rows'], lang)} satırdan karşılaştırıldı; grup değeri olmayan {nm} satır dışarıda bırakıldı{note}.")  # fmt: skip
    if k == "compare.group":
        base = (f"{v['key']}: n = {fmt.integer(v['n_valid'], lang)} ({fmt.integer(v['n_missing'], lang)} missing)" if en else f"{v['key']}: n = {fmt.integer(v['n_valid'], lang)} ({fmt.integer(v['n_missing'], lang)} eksik)")  # fmt: skip
        parts = []
        if v["mean"] is not None:
            parts.append(f"mean {_s(v['mean'], lang)}" if en else f"ortalama {_s(v['mean'], lang)}")
        if v["median"] is not None:
            parts.append(
                f"median {_s(v['median'], lang)}" if en else f"ortanca {_s(v['median'], lang)}"
            )
        if v["sample_sd"] is not None:
            parts.append(
                f"sample standard deviation {_s(v['sample_sd'], lang)}"
                if en
                else f"örneklem standart sapması {_s(v['sample_sd'], lang)}"
            )
        if v["min"] is not None and v["max"] is not None:
            parts.append(
                f"range {_s(v['min'], lang)} to {_s(v['max'], lang)}"
                if en
                else f"aralık {_s(v['min'], lang)} - {_s(v['max'], lang)}"
            )
        return base + ("; " + "; ".join(parts) if parts else "") + "."
    if k == "compare.extremes":
        ratio = ""
        if v["ratio"] is not None:
            r = fmt.fixed(v["ratio"], 2, lang)
            ratio = (
                f", the highest is {r} times the lowest"
                if en
                else f", en yükseği en düşüğün {r} katıdır"
            )
        return (f"Highest group mean of {v['measure']}: {v['hi_key']} ({_s(v['hi_mean'], lang)}); lowest: {v['lo_key']} ({_s(v['lo_mean'], lang)}); the difference is {_s(v['difference'], lang)}{ratio}. These are descriptive sample values, not tested differences."
                if en else f"{v['measure']} için en yüksek grup ortalaması: {v['hi_key']} ({_s(v['hi_mean'], lang)}); en düşük: {v['lo_key']} ({_s(v['lo_mean'], lang)}); fark {_s(v['difference'], lang)}{ratio}. Bunlar betimleyici örneklem değerleridir, sınanmış farklar değildir.")  # fmt: skip
    if k == "compare.balance":
        if v["n_min"] == v["n_max"]:
            return (
                f"Every group has {fmt.integer(v['n_max'], lang)} valid values."
                if en
                else f"Her grupta {fmt.integer(v['n_max'], lang)} geçerli değer var."
            )
        flag = ""
        if v["imbalanced"]:
            r = fmt.integer(v["ratio_rule"], lang)
            flag = (f"; the largest group holds more than {r} times as many values as the smallest, so group means rest on very different amounts of data"
                    if en else f"; en büyük grup en küçüğün {r} katından fazla değer içeriyor, bu yüzden grup ortalamaları çok farklı miktarda veriye dayanıyor")  # fmt: skip
        return (f"Group sizes (valid values) range from {fmt.integer(v['n_min'], lang)} ({v['key_min']}) to {fmt.integer(v['n_max'], lang)} ({v['key_max']}){flag}."
                if en else f"Grup büyüklükleri (geçerli değerler) {fmt.integer(v['n_min'], lang)} ({v['key_min']}) ile {fmt.integer(v['n_max'], lang)} ({v['key_max']}) arasında{flag}.")  # fmt: skip
    if k == "cluster.overview":
        feats = _join(v["features"], lang)
        sc = _l(SCALING.get(v["scaling"], {"en": str(v["scaling"]), "tr": str(v["scaling"])}), lang)
        inertia = fmt.stat(v["inertia"], lang) if v["inertia"] is not None else "—"
        return (f"K-means with k = {v['k']} on {feats} ({sc}; seed {v['seed']}, {v['n_init']} restarts) used {fmt.integer(v['n_eligible'], lang)} of {fmt.integer(v['n_total'], lang)} rows ({fmt.integer(v['n_excluded'] or 0, lang)} left out for missing values); standardized inertia {inertia}."
                if en else f"{feats} üzerinde k = {v['k']} ile K-means ({sc}; tohum {v['seed']}, {v['n_init']} yeniden başlatma) {fmt.integer(v['n_total'], lang)} satırın {fmt.integer(v['n_eligible'], lang)} tanesini kullandı ({fmt.integer(v['n_excluded'] or 0, lang)} satır eksik değerler nedeniyle dışarıda kaldı); standartlaştırılmış eylemsizlik {inertia}.")  # fmt: skip
    if k == "cluster.sizes":
        items = "; ".join(
            f"{c['id']}: {fmt.integer(c['size'], lang)} ({fmt.percent(c['share'], lang) if c['share'] is not None else '—'})"
            for c in v["clusters"]
        )
        return (
            f"Cluster sizes (cluster number: rows): {items}."
            if en
            else f"Küme büyüklükleri (küme numarası: satır): {items}."
        )
    if k == "cluster.centroid":
        means = "; ".join(f"{name} {_s(val, lang)}" for name, val in v["means"].items())
        std = ", ".join(_s(x, lang) for x in v["standardized"])
        share = fmt.percent(v["share"], lang) if v["share"] is not None else "—"
        return (f"Cluster {v['id']} ({fmt.integer(v['size'], lang)} rows, {share}): mean {means}. Standardized centroid ({_join(v['features'], lang)}): {std}."
                if en else f"Küme {v['id']} ({fmt.integer(v['size'], lang)} satır, {share}): ortalama {means}. Standartlaştırılmış merkez ({_join(v['features'], lang)}): {std}.")  # fmt: skip
    if k == "cluster.extremes":
        return (f"{v['feature']}: highest cluster mean in cluster {v['hi_id']} ({_s(v['hi_mean'], lang)}), lowest in cluster {v['lo_id']} ({_s(v['lo_mean'], lang)})."
                if en else f"{v['feature']}: en yüksek küme ortalaması küme {v['hi_id']} ({_s(v['hi_mean'], lang)}), en düşüğü küme {v['lo_id']} ({_s(v['lo_mean'], lang)}).")  # fmt: skip
    raise KeyError(k)


def headline(op: str, facts: list[dict[str, Any]], lang: str) -> str:
    en = lang == "en"
    first = facts[0]["values"]
    if op == "relate":
        if first["coefficient"] is None:
            return (
                f"{first['x']} and {first['y']}: correlation undefined"
                if en
                else f"{first['x']} ve {first['y']}: korelasyon tanımsız"
            )
        strength = next((f for f in facts if f["kind"] == "relate.direction_strength"), None)
        c = fmt.fixed(first["coefficient"], 3, lang)
        label = ""
        if strength:
            s = _l(STRENGTH[strength["values"]["strength"]], lang)
            sign = {
                "positive": ("positive", "pozitif"),
                "negative": ("negative", "negatif"),
                "zero": ("zero", "sıfır"),
            }[strength["values"]["sign"]][0 if en else 1]
            label = f", {s} {sign}" if en else f", {s} {sign}"
        return (f"{first['x']} and {first['y']}: {_l(METHOD[first['method']], lang)} correlation {c}{label}" if en else f"{first['x']} ve {first['y']}: {_l(METHOD[first['method']], lang)} korelasyonu {c}{label}")  # fmt: skip
    if op == "inspect":
        return (f"Descriptive summary of {fmt.integer(first['n_columns'], lang)} columns across {fmt.integer(first['n_rows'], lang)} rows" if en else f"{fmt.integer(first['n_rows'], lang)} satırda {fmt.integer(first['n_columns'], lang)} sütunun betimleyici özeti")  # fmt: skip
    if op == "compare":
        ext = next((f for f in facts if f["kind"] == "compare.extremes"), None)
        tail = ""
        if ext:
            e = ext["values"]
            tail = (
                f"; highest {e['hi_key']}, lowest {e['lo_key']}"
                if en
                else f"; en yüksek {e['hi_key']}, en düşük {e['lo_key']}"
            )
        return (f"{first['measure']} across {fmt.integer(first['n_groups'], lang)} groups of {first['group_by']}{tail}" if en else f"{first['measure']}, {first['group_by']} sütununun {fmt.integer(first['n_groups'], lang)} grubunda{tail}")  # fmt: skip
    return (f"{first['k']} clusters on {_join(first['features'], lang)} from {fmt.integer(first['n_eligible'], lang)} rows" if en else f"{fmt.integer(first['n_eligible'], lang)} satırdan {_join(first['features'], lang)} üzerinde {first['k']} küme")  # fmt: skip


LIMITATIONS: dict[str, list[tuple[str, dict[str, str]]]] = {
    "all": [
        (
            "l.scope",
            {
                "en": "This text explains results the Core already computed; it does not verify them and it is not a statistical test. Explanations below are hypotheses to test, not findings.",
                "tr": "Bu metin Core'un zaten hesapladığı sonuçları açıklar; onları doğrulamaz ve bir istatistiksel test değildir. Aşağıdaki açıklamalar sınanacak hipotezlerdir, bulgu değildir.",
            },
        ),
        (
            "l.sample",
            {
                "en": "Everything refers to this sample of rows. No significance test, confidence interval, forecast or causal estimate was computed.",
                "tr": "Her şey bu satır örneği için geçerlidir. Anlamlılık testi, güven aralığı, tahmin veya nedensel etki hesaplanmadı.",
            },
        ),
    ],
    "relate": [
        (
            "l.relate_causal",
            {
                "en": "A correlation coefficient does not establish causation, and it does not say which variable influences the other.",
                "tr": "Bir korelasyon katsayısı nedensellik kanıtlamaz ve hangi değişkenin diğerini etkilediğini söylemez.",
            },
        ),
        (
            "l.relate_shape",
            {
                "en": "Pearson measures linear association only; Spearman measures monotonic association on ranks. A coefficient near zero does not mean the variables are independent, and a high one can be driven by a few extreme rows.",
                "tr": "Pearson yalnızca doğrusal ilişkiyi, Spearman sıralar üzerinde tekdüze (monoton) ilişkiyi ölçer. Sıfıra yakın bir katsayı bağımsızlık demek değildir; yüksek bir katsayı birkaç uç satırdan kaynaklanabilir.",
            },
        ),
    ],
    "compare": [
        (
            "l.compare_desc",
            {
                "en": "Group summaries are descriptive. Differences between groups were not tested and do not carry over to a wider population.",
                "tr": "Grup özetleri betimleyicidir. Gruplar arasındaki farklar sınanmadı ve daha geniş bir evrene genellenemez.",
            },
        ),
        (
            "l.compare_n",
            {
                "en": "Groups with few values give unstable means; compare group sizes before reading differences.",
                "tr": "Az değerli gruplar kararsız ortalamalar verir; farkları okumadan önce grup büyüklüklerine bakın.",
            },
        ),
    ],
    "inspect": [
        (
            "l.inspect_desc",
            {
                "en": "Summaries describe each column separately. They say nothing about relationships between columns, outliers, distribution shape or trends.",
                "tr": "Özetler her sütunu ayrı ayrı betimler. Sütunlar arası ilişkiler, aykırı değerler, dağılım biçimi veya eğilimler hakkında bir şey söylemez.",
            },
        ),
    ],
    "cluster": [
        (
            "l.cluster_desc",
            {
                "en": "Clusters are a descriptive partition of this sample, not validated classes. Cluster numbers are arbitrary labels, and the result depends on the chosen features, their scaling, k and the seed.",
                "tr": "Kümeler bu örneğin betimleyici bir bölünmesidir, doğrulanmış sınıflar değildir. Küme numaraları keyfi etiketlerdir; sonuç seçilen özelliklere, ölçeklemeye, k değerine ve tohuma bağlıdır.",
            },
        ),
        (
            "l.cluster_local",
            {
                "en": "K-means finds a local solution; no claim is made that k is optimal or that the partition is the best one.",
                "tr": "K-means yerel bir çözüm bulur; k'nin en uygun olduğu veya bölünmenin en iyisi olduğu iddia edilmez.",
            },
        ),
    ],
}

NOTICES = {
    "legend": {
        "en": "Observations are computed by the Core from your data. A hypothesis is a possible explanation to test, not a finding. No causal conclusion is drawn here.",
        "tr": "Gözlemler Core tarafından verinizden hesaplanır. Hipotez, sınanacak olası bir açıklamadır, bulgu değildir. Burada nedensel bir sonuç çıkarılmaz.",
    },
    "source.deterministic": {"en": "Deterministic summary", "tr": "Deterministik özet"},
    "source.ax01": {"en": "AX-01-assisted interpretation", "tr": "AX-01 destekli yorum"},
    "ax01_note": {
        "en": "AX-01 (an exploratory adapter, accuracy unmeasured) only selected and ordered the items below by id; every number and sentence comes from Core results and curated templates, and was validated.",
        "tr": "AX-01 (deneysel bir adaptör, doğruluğu ölçülmedi) aşağıdaki öğeleri yalnızca kimlikle seçti ve sıraladı; her sayı ve cümle Core sonuçlarından ve düzenlenmiş şablonlardan gelir ve doğrulanmıştır.",
    },
    "context_hint": {
        "en": "Domain-specific hypotheses appear only when you say what the columns mean (Context). Names alone are never used to assume a field, unit, period or place.",
        "tr": "Alana özgü hipotezler yalnızca sütunların ne anlama geldiğini siz belirttiğinizde (Bağlam) görünür. Yalnızca adlara bakılarak alan, birim, dönem veya yer varsayılmaz.",
    },
}
FALLBACK_REASONS = {
    "not_requested": {
        "en": "Deterministic summary. AX-01 was not asked.",
        "tr": "Deterministik özet. AX-01'e sorulmadı.",
    },
    "model_unavailable": {
        "en": "Deterministic summary: AX-01 is not loaded.",
        "tr": "Deterministik özet: AX-01 yüklü değil.",
    },
    "model_busy": {
        "en": "Deterministic summary: AX-01 was busy with another request.",
        "tr": "Deterministik özet: AX-01 başka bir istekle meşguldü.",
    },
    "validation_failed": {
        "en": "Deterministic summary: the AX-01 response was not validated.",
        "tr": "Deterministik özet: AX-01 yanıtı doğrulanamadı.",
    },
    "timeout": {
        "en": "Deterministic summary: AX-01 did not answer in time.",
        "tr": "Deterministik özet: AX-01 zamanında yanıt vermedi.",
    },
    "model_error": {
        "en": "Deterministic summary: AX-01 failed.",
        "tr": "Deterministik özet: AX-01 başarısız oldu.",
    },
    "cancelled": {"en": "Cancelled.", "tr": "İptal edildi."},
}
