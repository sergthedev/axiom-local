# ADR 0016: Read-only display projections for Studio (STUDIO-005 R1)

- Status: Proposed (awaiting technical review and owner approval)
- Date: 2026-11-30
- Issue / PR: Issue #25 (STUDIO-005), round R1 on draft PR #26 (base `feat/studio-004-insights`)
- Extends ADR 0013 to 0015 (the Core, the Guard, the planner and Insights contracts, the result and plan
  serialization and the Passport are unchanged)

## Context

The owner approved five workflow improvements that the first STUDIO-005 round had put in the backlog, and a
correctness fix. All of them need data the interface does not have: which row is in which cluster, how many
rows a plan will use, whether a log axis is valid for every represented value, whether a file is the one a saved
result was computed from, and the actual extrema of a column. None of them is a new statistic, and none may
change what the Core computes, what the Guard authorizes or what a hash covers.

## Decision

1. **A new module of pure, read-only projections** (`axiom_studio.display_ops`): `display_histogram`,
   `cluster_members`, `eligibility_preview`, `axis_domain`. They read a loaded dataset or a Core result and return
   counts, positions and flags. They never run an operation, build a result, mint or consume a Guard token, or
   write to disk. A failing projection is a `ServiceError`; the result it accompanies is unaffected.
2. **Additive service operations** (allow-list identical in Python, Rust and TypeScript, test-enforced):
   `preview_eligibility`, `cluster_members` and `load_matching_dataset`. `histogram` and `plot_data` gain
   additive fields only (`min`, `max`, `constant`, `unavailable`, `n_missing`; `domain` per axis). A payload
   without the new fields (an older service) is shown honestly: bin edges are labelled "Bin extent", and a log
   axis stays disabled.
3. **Histogram range (defect fix).** NumPy widens the range of a constant series by half a unit, so the first and
   last bin edge are not the data range. The service now reports the actual finite minimum and maximum of the
   same valid values the bins use. A constant column is reported as such and draws no bars; an unbinnable range
   (overflow) reports `unavailable` with the extrema; no valid values reports `min`/`max` as null.
4. **Cluster membership reads the Core's own arrays.** `eligible_row_ordinals` (one-based source rows) and
   `assignments` (zero-based ids, shown as id + 1 like the chart) are validated against each other (lengths and
   counts, strictly increasing ordinals within the row count, ids within 0..k-1, the sizes the Core reported)
   before any page is returned. Nothing is re-fitted or inferred from plotted points. Rows the Core left out are
   the complement of the eligible ordinals and are listed apart, never in a cluster. When the exact dataset is
   open (raw and logical SHA-256 match), an identifying column and the feature values are joined for the rows of
   the requested page only (page limit 200); duplicate and missing identifiers are shown as they are, the row
   number is the identity. Search, cluster filter and paging change only what is listed.
5. **Eligibility preview is bound to the Guard's preview, server side.** `preview_eligibility` accepts only
   `dataset_id`, the preview token and its digest. The service looks up its own record of that preview, requires
   it to be the Guard's current pending preview (older ones were superseded), the digest to match and the active
   dataset to carry the same raw and logical SHA-256, and reads the validated plan from that record. A plan or a
   count supplied by the client is not accepted. The rules mirror the Core operations (Relate: paired complete
   cases, the union of missing rows; Cluster: complete cases across the features; Compare: rows without a group
   value are left out, a missing measure stays inside its group and is counted there; Inspect: per-column cell
   counts, no invented listwise exclusion). A regression test compares the preview with the Core result after
   explicit confirmation for every operation and several missingness patterns (including overlapping missingness,
   zero eligible rows and a constant feature).
6. **Reopening the source file of a saved result.** `load_matching_dataset` reads the file with the explicit
   profile the person confirmed in the normal schema review and registers it only if BOTH the raw and the logical
   SHA-256 equal the saved result's. A mismatch registers nothing and names which of the two differs. A match is
   never activated: the active dataset, the Guard and every open preview stay as they are, the saved result keeps
   its identity and provenance (`saved_file`), and nothing is recomputed. A Passport is not offered for a saved
   result, because it needs the file path and the confirmation of the original run, which a saved result does not
   carry; the interface says so and no historical proof is invented.
7. **Logarithmic display axes** are a per-axis view choice (linear by default) for Relate and Cluster scatter
   plots. The service reports, over *all* represented eligible values (and the centroids), the extent, the number
   of non-positive values and whether the axis is eligible. The interface enables log10 only then, labels ticks
   in original units, says "logarithmic display only", resets an axis whose domain becomes invalid with a visible
   note, and never drops, offsets or transforms a point other than its drawn position.
8. **Typographic minus** (U+2212) for a negative number in visual labels, through the one display formatter
   (leading sign only; exponents, hyphens in identifiers and ranges, hashes and dates are untouched). Exact values
   (`fullNumber` tooltips), exports, plans, canonical JSON and editable inputs stay ASCII. Negative zero is shown as
   0.
9. **Core warnings are shown in the interface language by a code-and-text whitelist.** A warning is translated only
   when its code is known and its text is exactly the text the Core writes for it; anything else is shown
   verbatim. The original text stays one click away. The Core strings and the result hash are not touched.
10. **AX-01 activity is owned by the request that started it** (`beginAx01Activity` returns an id,
    `endAx01Activity(id)` is a no-op for anyone else), the elapsed time uses the monotonic clock, and an
    Insights outcome is stored as a code and re-rendered in the current language.

## Consequences

- The Core result, the plan digest, the Guard digest and the Passport are unchanged; tests compare them with a
  direct Core run before and after every projection, and replay a Passport for each operation.
- Three new read paths exist. Each is bounded (page size, query length, one preview) and validated against server
  state, and none sends the dataset to the interface or to AX-01.
- A saved result can be linked to its file without any state change beyond the dataset list; the cost is one more
  dataset in the session (the existing cap of four applies).
- Limitations: the preview counts are exact but are only a preview of what the Core will do; the Core result
  after confirmation remains the record. Label columns are the person's choice; a suggestion (a name-like text
  column) is only a default. The Insights prose (Core and template text) keeps its ASCII hyphen-minus and its
  wording; only labels, tables and charts use the typographic minus.

## Addendum (Issue #30): the preview is current only if the Guard says so

Decision 5 bound the eligibility preview to "the Guard's current pending preview", which the service tracked in a
private pointer. The pointer was not cleared when a later request, a failed edit or a failed confirmation closed the
preview, and it ignored expiry, so counts could be shown for a preview the Guard would refuse to confirm. No
authorization bypass existed (`confirm_run` refused every such token). The pointer is removed. The service now asks
a new read-only query, `Guard.pending_preview(token)`, which answers from the Guard's own record with its own clock and
TTL, and asks again after the counts are computed. `Guard.ttl_seconds` replaces the service's own copy of the TTL.
Authorization policy, tokens, digest, expiry, plans, results and the Passport are unchanged. Evidence:
[PREVIEW_LIFETIME_ISSUE30.md](../evidence/studio-005/PREVIEW_LIFETIME_ISSUE30.md).
