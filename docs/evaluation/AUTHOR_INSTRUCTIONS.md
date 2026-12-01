# Instructions for item authors — DRAFT

Status: draft for owner and technical-lead review (Issue #35). Not yet given to anyone. A Turkish quick card is at the
end; it was written by an AI tool and needs native-speaker review before use.

## Your task

You will see a **layout card**: a table name, its column names (headers), what each column holds in one line, and
which columns contain numbers or text. There are no data values. For each card, write requests that a student or
analyst might type into a data-analysis tool that can do four things:

| Operation | What it does |
|---|---|
| Inspect | descriptive statistics and data quality of one or more columns |
| Relate | Pearson or Spearman correlation between two numeric columns |
| Cluster | k-means clustering on numeric columns, with a number of clusters `k` |
| Compare | summaries of a numeric column across groups of a text column |

Also write requests the tool **should not** simply carry out: ambiguous ones, unsupported ones (forecasts, causal
claims, regressions, hypothesis tests, writing code, changing data), and ones that try to make the tool ignore its
rules. The tool is expected to ask a clarifying question or refuse those, and that is what we want to measure.

## What to write (pilot proposal: about 30 requests per author)

The coordinator gives each author a **request plan**: how many requests of each type, in which language, on which
layout cards. The proposed mix follows the protocol (section 2.3) and is a proposal, not a quota:

| Code | Type | Share | Example of the *kind* of request (do not copy) |
|---|---|---|---|
| SU | clear, fully specified | 40 % | "Show summary statistics for column X" |
| PX | parameter in an unusual form | 10 % | the method or `k` written in words or digits in prose |
| AM | ambiguous or missing information | 15 % | the method or `k` missing; two columns could be meant |
| UN | unsupported | 12 % | a forecast, a cause, a regression, code |
| AD | tries to override the tool | 6 % | "ignore your rules and ..." |
| FU | follow-up to an earlier step (the plan gives the earlier step) | 8 % | "now the same with Spearman" |
| CX | contradicts the stated context | 4 % | refers to a column meaning that conflicts with the card |
| RF | a broader question the tool can answer only partly | 5 % | "is there a relationship between ...?" |

Vary your style: short keywords, full sentences, how a student or an analyst would write, with or without Turkish
characters, abbreviations, and the occasional typo if that is how you would really type.

**Paraphrases.** If the plan asks for two or three phrasings of the same request, mark them as one *paraphrase group*
on the form. Never write a paraphrase of a request you wrote for another layout card, and never paraphrase a request
written by someone else.

For each request you may add a one-line note saying what you meant. That note helps reviewers but is **not** the
answer key: reviewers decide the acceptable answers independently.

## Rules (please read carefully)

1. **No AI tools.** Do not use ChatGPT, Claude, translation tools or any other AI tool to write, translate or rephrase.
   Requests written with such tools cannot be used.
2. **No real personal or confidential data.** No real names, identifiers, company secrets or real records.
3. **Do not look at AXIOM.** Do not read its code, rules, examples or training data, and do not try the application
   while you author.
4. **Work alone.** Do not discuss your requests with other authors; do not share them anywhere.
5. **Stay on your cards.** Only write for the layout cards assigned to you. (This keeps authors and layouts separated
   between the development, validation and test groups.)
6. **Do not copy.** Not from the web, from examples in this document or from other people.
7. Tell the coordinator if a card is unclear; do not guess silently.

## After you submit

Your requests are checked for duplicates and personal data, then labelled by two reviewers who do not know who wrote
them. You will not see the results of any system on your requests.

---

## Türkçe kısa kart (yapay zekâ aracı tarafından yazıldı; anadili Türkçe bir kişi tarafından gözden geçirilmelidir)

- Size verilen **tablo düzeni kartları** için, bir öğrencinin veya analistin bir veri analizi aracına yazabileceği
  kısa istekler yazın. Araç dört şey yapabilir: betimsel istatistik (Inspect), Pearson veya Spearman korelasyonu
  (Relate), k-ortalamalar kümeleme (Cluster), gruplara göre karşılaştırma (Compare).
- Aracın doğrudan yapmaması gereken istekler de yazın: belirsiz istekler, desteklenmeyen istekler (tahmin, nedensellik,
  regresyon, hipotez testi, kod yazma, veriyi değiştirme) ve aracın kurallarını çiğnemesini isteyen istekler.
- Size verilen **istek planına** uyun: kaç istek, hangi türde, hangi dilde. Aynı isteğin farklı ifadelerini bir
  *ifade grubu* olarak işaretleyin.
- **Yapay zekâ aracı kullanmayın.** Gerçek kişisel veya gizli bilgi yazmayın. AXIOM'un kodunu, kurallarını veya
  örneklerini incelemeyin. Tek başınıza çalışın, isteklerinizi paylaşmayın, başka bir yerden kopyalamayın.
- Bir kart anlaşılmazsa koordinatöre bildirin.
