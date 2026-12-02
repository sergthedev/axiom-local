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
    "en": "|coefficient| under 0.1 negligible, from 0.1 to under 0.3 weak, from 0.3 to under 0.5 moderate, from 0.5 to under 0.8 strong, 0.8 or above very strong",
    "tr": "|katsayı| 0,1'in altı ihmal edilebilir, 0,1 ile 0,3'ün altı zayıf, 0,3 ile 0,5'in altı orta, 0,5 ile 0,8'in altı güçlü, 0,8 ve üstü çok güçlü",
}
#: FINAL-001 Q4: a correlation on fewer than this many valid pairs carries ``l.relate_n``. A provisional
#: descriptive caution policy (mirrors the compare rule ``h.small_groups``), not an inferential threshold.
RELATE_SMALL_N = 10
RELATE_SMALL_N_LIMITATION = {
    "en": "Fewer than 10 rows were valid for this correlation, so the coefficient is unstable. Read its sign and size as a description of this small sample only, and check it with more data.",
    "tr": "Bu korelasyon için 10'dan az geçerli satır vardı; bu nedenle katsayı kararsızdır. İşaretini ve büyüklüğünü yalnızca bu küçük örneğin bir betimlemesi olarak okuyun ve daha fazla veriyle sınayın.",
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


def _tie(first: str, also: list[str], lang: str) -> str:
    """One name, or ``A and B tied`` when several share the extreme value (FINAL-001 Q4)."""
    if not also:
        return first
    return _join([first, *also], lang) + (" tied" if lang == "en" else " eşit")


def _s(v: Any, lang: str) -> str:
    return fmt.stat(v, lang) if isinstance(v, (int, float)) else "—"


MISSING_POLICY = {
    "pairwise": {"en": "pairwise", "tr": "ikili (pairwise)"},
    "listwise": {"en": "listwise", "tr": "tam satır (listwise)"},
}


def _pairs(pairs: list[dict[str, Any]], lang: str) -> str:
    word = "and" if lang == "en" else "ile"
    return "; ".join(f"{q['x']} {word} {q['y']}" for q in pairs)


def _corr_matrix_fact(k: str, v: dict[str, Any], lang: str) -> str:
    en = lang == "en"
    if k == "corr_matrix.scope":
        m, pol = _l(METHOD[v["method"]], lang), _l(MISSING_POLICY[v["missing"]], lang)
        cols, pairs = fmt.integer(v["n_columns"], lang), fmt.integer(v["n_pairs"], lang)
        ok, bad, t = (
            fmt.integer(v["n_defined"], lang),
            fmt.integer(v["n_undefined"], lang),
            fmt.integer(v["n_total"], lang),
        )
        if v["missing"] == "listwise":
            used, ex = fmt.integer(v["n_used"], lang), fmt.integer(v["n_excluded"], lang)
            rows = (f"{used} of {t} rows are used for every pair ({ex} rows with a missing value excluded)."
                    if en else f"Her çift için {t} satırın {used} tanesi kullanıldı (eksik değerli {ex} satır dışarıda).")  # fmt: skip
        else:
            lo, hi = fmt.integer(v["n_min"], lang), fmt.integer(v["n_max"], lang)
            rows = (f"Rows per pair range from {lo} to {hi} of {t}; pairs can describe different rows."
                    if en else f"Çift başına satır sayısı {t} satırın {lo} ile {hi} arasında; çiftler farklı satırları anlatabilir.")  # fmt: skip
        return (f"{m} correlation matrix of {cols} columns ({pairs} pairs, {pol} missing-data handling): {ok} pairs defined, {bad} undefined. {rows}"
                if en else f"{cols} sütunun {m} korelasyon matrisi ({pairs} çift, {pol} eksik veri işlemi): {ok} çift tanımlı, {bad} tanımsız. {rows}")  # fmt: skip
    if k in ("corr_matrix.strongest_positive", "corr_matrix.strongest_negative"):
        c = fmt.fixed(v["coefficient"], 3, lang)
        s = _l(STRENGTH[v["strength"]], lang)
        positive = k.endswith("positive")
        direction = (
            ("positive" if positive else "negative")
            if en
            else ("pozitif" if positive else "negatif")
        )
        pairs = _pairs(v["pairs"], lang)
        ns = ", ".join(fmt.integer(q["n"], lang) for q in v["pairs"])
        if v["n_tied"] > 1:
            more = (
                ""
                if v["n_tied"] <= len(v["pairs"])
                else (
                    f" (and {v['n_tied'] - len(v['pairs'])} more)"
                    if en
                    else f" (ve {v['n_tied'] - len(v['pairs'])} çift daha)"
                )
            )
            return (f"{v['n_tied']} pairs share the strongest {direction} coefficient {c} ({s}): {pairs}{more}; rows used: {ns}."
                    if en else f"{v['n_tied']} çift en güçlü {direction} katsayıyı ({c}, {s}) paylaşıyor: {pairs}{more}; kullanılan satır: {ns}.")  # fmt: skip
        return (f"Strongest {direction} pair: {pairs}, coefficient {c} ({s}), {ns} rows. Largest stored value, not a significance ranking."
                if en else f"En güçlü {direction} çift: {pairs}, katsayı {c} ({s}), {ns} satır. Saklanan en büyük değerdir, bir anlamlılık sıralaması değildir.")  # fmt: skip
    if k == "corr_matrix.undefined":
        items = "; ".join(
            f"{q['x']} {'and' if en else 'ile'} {q['y']} ({_l(UNDEFINED.get(q['code'], {'en': q['code'], 'tr': q['code']}), lang)})"
            for q in v["pairs"]
        )
        count = fmt.integer(v["n_undefined"], lang)
        more = (
            ""
            if v["n_undefined"] <= len(v["pairs"])
            else ("; and more in the table" if en else "; diğerleri tabloda")
        )
        return (f"{count} pairs are undefined and have no coefficient: {items}{more}."
                if en else f"{count} çift tanımsız ve katsayısı yok: {items}{more}.")  # fmt: skip
    if k == "corr_matrix.not_psd":
        e, tol = fmt.stat(v["min_eigenvalue"], lang), fmt.stat(v["tolerance"], lang)
        return (f"The pairwise matrix has a smallest eigenvalue of {e}, below minus the tolerance {tol}: it is not the correlation matrix of one data set, because its cells use different rows. It is shown unchanged, not repaired."
                if en else f"İkili matrisin en küçük özdeğeri {e}; eksi tolerans {tol} değerinin altında: hücreler farklı satırları kullandığı için tek bir veri kümesinin korelasyon matrisi değildir. Değiştirilmeden, onarılmadan gösterilir.")  # fmt: skip
    raise KeyError(k)


def render_fact(fact: dict[str, Any], lang: str) -> str:
    """The sentence for one fact. Every number comes from ``fact['values']`` through ``fmt``."""
    k, v = fact["kind"], fact["values"]
    en = lang == "en"
    if k.startswith("corr_matrix."):
        return _corr_matrix_fact(k, v, lang)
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
        hi_tie = _tie(v["hi_key"], v.get("hi_also") or [], lang)
        lo_tie = _tie(v["lo_key"], v.get("lo_also") or [], lang)
        return (f"Highest group mean of {v['measure']}: {hi_tie} ({_s(v['hi_mean'], lang)}); lowest: {lo_tie} ({_s(v['lo_mean'], lang)}); the difference is {_s(v['difference'], lang)}{ratio}. These are descriptive sample values, not tested differences."
                if en else f"{v['measure']} için en yüksek grup ortalaması: {hi_tie} ({_s(v['hi_mean'], lang)}); en düşük: {lo_tie} ({_s(v['lo_mean'], lang)}); fark {_s(v['difference'], lang)}{ratio}. Bunlar betimleyici örneklem değerleridir, sınanmış farklar değildir.")  # fmt: skip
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
        hi_t = _tie(str(v["hi_id"]), [str(i) for i in v.get("hi_also") or []], lang)
        lo_t = _tie(str(v["lo_id"]), [str(i) for i in v.get("lo_also") or []], lang)
        hi_w = ("cluster" if not v.get("hi_also") else "clusters") if en else "küme"
        lo_w = ("cluster" if not v.get("lo_also") else "clusters") if en else "küme"
        scope = ""
        if (
            v.get("n_total") is not None
            and v.get("n_shown") is not None
            and v["n_total"] > v["n_shown"]
        ):
            ns, nt = fmt.integer(v["n_shown"], lang), fmt.integer(v["n_total"], lang)
            scope = (f" Among the first {ns} of {nt} clusters only (the others are not listed)."
                     if en else f" Yalnızca ilk {ns} / {nt} küme arasında (diğerleri listelenmedi).")  # fmt: skip
        return (f"{v['feature']}: highest cluster mean in {hi_w} {hi_t} ({_s(v['hi_mean'], lang)}), lowest in {lo_w} {lo_t} ({_s(v['lo_mean'], lang)}).{scope}"
                if en else f"{v['feature']}: en yüksek küme ortalaması {hi_w} {hi_t} ({_s(v['hi_mean'], lang)}), en düşüğü {lo_w} {lo_t} ({_s(v['lo_mean'], lang)}).{scope}")  # fmt: skip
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
    if op == "corr_matrix":
        m = _l(METHOD[first["method"]], lang)
        cols = fmt.integer(first["n_columns"], lang)
        sides = [
            f
            for f in facts
            if f["kind"] in ("corr_matrix.strongest_positive", "corr_matrix.strongest_negative")
        ]
        if not sides:
            return (f"{m} correlation matrix of {cols} columns: no pair has a coefficient"
                    if en else f"{cols} sütunun {m} korelasyon matrisi: hiçbir çiftin katsayısı yok")  # fmt: skip
        peak = max(abs(f["values"]["coefficient"]) for f in sides)
        top = [f for f in sides if abs(f["values"]["coefficient"]) == peak]
        tv = top[0]["values"]
        q, c = tv["pairs"][0], fmt.fixed(tv["coefficient"], 3, lang)
        tie = "" if len(top) == 1 and tv["n_tied"] == 1 else (" (tied)" if en else " (eşit)")
        return (f"{m} correlation matrix of {cols} columns; largest absolute coefficient {q['x']} and {q['y']} ({c}){tie}"
                if en else f"{cols} sütunun {m} korelasyon matrisi; mutlak değerce en büyük katsayı {q['x']} ile {q['y']} ({c}){tie}")  # fmt: skip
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
    "corr_matrix": [
        (
            "l.corr_matrix_pairwise_only",
            {
                "en": "Each cell is a pairwise association between two columns. It does not establish causation, does not say which variable influences the other, and is not adjusted for the other columns.",
                "tr": "Her hücre iki sütun arasındaki ikili bir ilişkidir. Nedensellik kanıtlamaz, hangi değişkenin diğerini etkilediğini söylemez ve diğer sütunlara göre düzeltilmemiştir.",
            },
        ),
        (
            "l.corr_matrix_shape",
            {
                "en": "Pearson measures linear association only; Spearman measures monotonic association on ranks. A coefficient near zero does not mean the variables are independent, and a high one can be driven by a few extreme rows.",
                "tr": "Pearson yalnızca doğrusal ilişkiyi, Spearman sıralar üzerinde tekdüze (monoton) ilişkiyi ölçer. Sıfıra yakın bir katsayı bağımsızlık demek değildir; yüksek bir katsayı birkaç uç satırdan kaynaklanabilir.",
            },
        ),
        (
            "l.corr_matrix_missing",
            {
                "en": "With pairwise handling, cells can describe different rows and the matrix need not be a valid correlation matrix (positive semi-definite); with listwise handling, rows with any missing value are left out. No p-value or interval was computed, and the strongest pair is not a significance ranking.",
                "tr": "İkili (pairwise) işlemde hücreler farklı satırları anlatabilir ve matris geçerli bir korelasyon matrisi (pozitif yarı tanımlı) olmayabilir; tam satır (listwise) işlemde eksik değeri olan satırlar dışarıda kalır. p-değeri veya aralık hesaplanmadı; en güçlü çift bir anlamlılık sıralaması değildir.",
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
    "deterministic_only": {
        "en": "Deterministic summary: this analysis is described by fixed templates only; AX-01 is not asked.",
        "tr": "Deterministik özet: bu analiz yalnızca sabit şablonlarla anlatılır; AX-01'e sorulmaz.",
    },
}
