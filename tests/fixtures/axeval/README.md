# AXEVAL test fixtures (fictional)

Every record here is **invented for unit tests** of `src/axeval`. None is an evaluation item, a
paraphrase of one, or drawn from any real request, dataset, author or annotator. Requests carry a
`[FIXTURE]` / `[FİKSTÜR]` prefix, columns are named `fx_*`, and every item has
`"fictional_fixture": true`; the loader refuses to mix such records with real items. These files
must never be copied into a development, validation or test split.

- `items_feasible.jsonl`: 10 items in 5 disjoint author/family blocks (a feasible 40/20/40 split).
- `items_entangled.jsonl`: the same plus 4 items by one author across every family (one component,
  so no split is feasible).
- `labels.jsonl`: invented action-class votes of two fictional raters on the 10 feasible items.
