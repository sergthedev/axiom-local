import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useReducer, useRef, type ReactNode } from "react";
import type { Bridge } from "../bridge";
import type {
  AnalysisPayload,
  Ax01Status,
  ColumnKind,
  CsvProfileInput,
  DatasetList,
  DatasetSummary,
  EngineStatus,
  Granted,
  Hello,
  PlanInput,
  Probe,
  RecentItem,
  Reply,
  Review,
  ServiceFailure,
  Settings,
  ShellStatus,
} from "../bridge/types";
import { ALLOWED_OPS } from "../bridge/ops";
import { maybeTranslate, translate, type MessageKey } from "../i18n";

export const EXPECTED_PROTOCOL = "axiom.studio/1";

export type Screen = "overview" | "dataset" | "builder" | "results" | "passports" | "settings";
export type Mode = "manual" | "rules" | "ax01";
export type EngineState = "starting" | "ready" | "stopped" | "failed";

export interface ImportDraft {
  grant: Granted;
  probe: Probe;
  delimiter: "," | ";" | null;
  decimal: "." | "," | null;
  kinds: Record<string, ColumnKind>;
  busy: boolean;
  error?: ServiceFailure | null;
  /** Set when the file is being opened to link it to a saved result (U18): it is checked against that result's two hashes. */
  linkAnalysisId?: string;
}

export interface ReviewState {
  review: Review;
  plan: PlanInput;
  mode: Mode;
  datasetId: string;
  editing: boolean;
}

export interface Notice {
  id: number;
  tone: "error" | "info";
  failure?: ServiceFailure;
  text?: string;
}

export interface StudioState {
  hello: Hello | null;
  engine: EngineState;
  shell: ShellStatus | null;
  settings: Settings;
  persistent: boolean;
  engineStatus: EngineStatus | null;
  ax01: Ax01Status | null;
  screen: Screen;
  datasets: DatasetSummary[];
  activeId: string | null;
  draft: ImportDraft | null;
  review: ReviewState | null;
  reviewing: boolean;
  running: boolean;
  analyses: AnalysisPayload[];
  currentId: string | null;
  recent: RecentItem[];
  notices: Notice[];
  selectedColumn: string | null;
  dragOver: boolean;
  /** The intro has handed over to the workspace (gates the one automatic AX-01 load). */
  introDone: boolean;
  /** A follow-up plan chosen in Insights: the Analysis screen loads it into its form (it is never run for you). */
  prefill: PlanInput | null;
  /** The AX-01 request this interface has dispatched and is waiting for (planner or insight): an owner id (only the owner may end it) and a monotonic start time (performance.now). */
  ax01Activity: { id: number; kind: "planning" | "insight"; since: number } | null;
}

export const DEFAULT_SETTINGS: Settings = {
  theme: "dark",
  language: "en",
  left_collapsed: false,
  inspector_collapsed: false,
  ax01_autoload: true,
  insights_enabled: true,
  insights_auto_model: false,
  left_width: 232,
  inspector_width: 312,
};

const initial: StudioState = {
  hello: null,
  engine: "starting",
  shell: null,
  settings: DEFAULT_SETTINGS,
  persistent: false,
  engineStatus: null,
  ax01: null,
  screen: "overview",
  datasets: [],
  activeId: null,
  draft: null,
  review: null,
  reviewing: false,
  running: false,
  analyses: [],
  currentId: null,
  recent: [],
  notices: [],
  selectedColumn: null,
  dragOver: false,
  introDone: false,
  prefill: null,
  ax01Activity: null,
};

type Action = Partial<StudioState> | ((s: StudioState) => Partial<StudioState>);

function reducer(state: StudioState, action: Action): StudioState {
  const patch = typeof action === "function" ? action(state) : action;
  return { ...state, ...patch };
}

export interface StudioApi {
  state: StudioState;
  bridge: Bridge;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
  describeFailure: (failure: ServiceFailure) => string;
  go: (screen: Screen) => void;
  openCsv: () => Promise<void>;
  openSample: () => Promise<void>;
  importGrant: (grant: Granted, linkAnalysisId?: string) => Promise<void>;
  updateDraft: (patch: { delimiter?: "," | ";"; decimal?: "." | ","; kind?: [string, ColumnKind] }) => Promise<void>;
  cancelImport: () => void;
  confirmImport: () => Promise<void>;
  activateDataset: (id: string) => Promise<void>;
  closeDataset: (id: string) => Promise<void>;
  selectColumn: (name: string | null) => void;
  propose: (plan: PlanInput) => Promise<void>;
  proposeRules: (text: string) => Promise<void>;
  /** AX-01: install a pack (folder chosen in a native dialog), load, unload, remove, ask, cancel. */
  ax01Install: () => Promise<void>;
  ax01Remove: () => Promise<void>;
  ax01Load: () => Promise<void>;
  ax01Unload: () => Promise<void>;
  ax01Refresh: () => Promise<void>;
  /** Called by the shell when the intro has finished (or is skipped): allows the one automatic AX-01 load. */
  markIntroDone: () => void;
  proposeAx01: (text: string) => Promise<void>;
  cancelAx01: () => Promise<void>;
  /** Ask the running Core analysis to stop (only operations that check for cancellation stop early). */
  cancelRun: () => Promise<void>;
  discardPlan: () => Promise<void>;
  editPlan: () => void;
  runPlan: (event?: { isTrusted?: boolean }) => Promise<void>;
  createPassport: (analysisId: string) => Promise<void>;
  replayPassport: (analysisId: string) => Promise<void>;
  exportArtifact: (analysisId: string, kind: "result" | "passport") => Promise<void>;
  openMatchingFile: (analysisId: string) => Promise<void>;
  refreshAnalyses: () => Promise<void>;
  openRecent: (item: RecentItem) => Promise<void>;
  openSavedPassport: (sha: string) => Promise<unknown>;
  setSettings: (patch: Partial<Settings>) => Promise<void>;
  restartEngine: () => Promise<void>;
  dismissNotice: (id: number) => void;
  notify: (text: string) => void;
  loadEngineStatus: () => Promise<void>;
  setCurrent: (id: string) => void;
  /** Load a suggested follow-up plan into the Analysis form and open it. Nothing runs until the person reviews and confirms. */
  prefillBuilder: (plan: PlanInput, datasetId?: string | null) => Promise<void>;
  consumePrefill: () => void;
  /** A dispatched AX-01 request (planner or insight) reports its start and end, so every AX-01 status shows it. */
  beginAx01Activity: (kind: "planning" | "insight") => number;
  /** Ends an activity only if `id` still owns it: a late completion can never clear a newer request. */
  endAx01Activity: (id: number) => void;
}

const Ctx = createContext<StudioApi | null>(null);

export function useStudio(): StudioApi {
  const api = useContext(Ctx);
  if (!api) throw new Error("useStudio outside StudioProvider");
  return api;
}

let noticeSeq = 0;
let activitySeq = 0;

export function StudioProvider({ bridge, children }: { bridge: Bridge; children: ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initial);
  const stateRef = useRef(state);
  const apiRef = useRef<StudioApi | null>(null);
  const locks = useRef({ run: false, load: false });
  useLayoutEffect(() => {
    stateRef.current = state;
  }, [state]);

  const lang = state.settings.language;
  const t = useCallback(
    (key: MessageKey, vars?: Record<string, string | number>) => translate(lang, key, vars),
    [lang],
  );
  const describeFailure = useCallback(
    (f: ServiceFailure) => maybeTranslate(lang, `err.${f.code}`) ?? f.message,
    [lang],
  );

  const fail = useCallback((failure: ServiceFailure) => {
    dispatch((s) => ({ notices: [...s.notices.slice(-3), { id: ++noticeSeq, tone: "error", failure }] }));
  }, []);
  const notify = useCallback((text: string) => {
    dispatch((s) => ({ notices: [...s.notices.slice(-3), { id: ++noticeSeq, tone: "info", text }] }));
  }, []);

  /** Call the service; an error reply is shown to the person and returned as null. */
  const ask = useCallback(
    async <T,>(op: Parameters<Bridge["call"]>[0], params: Record<string, unknown> = {}, fileId?: string, quiet = false) => {
      let reply: Reply<T>;
      try {
        reply = await bridge.call<T>(op, params, fileId);
      } catch {
        reply = { ok: false, error: { code: "service_unavailable", message: "bridge failure", type: "ShellError", details: {} } };
      }
      if (reply.ok) return reply.result;
      if (!quiet) fail(reply.error);
      return null;
    },
    [bridge, fail],
  );

  /* ------------------------------------------------------------------ lifecycle */

  const refreshRecent = useCallback(async () => {
    const r = await ask<{ persistent: boolean; items: RecentItem[] }>("list_recent", {}, undefined, true);
    if (r) dispatch({ recent: r.items, persistent: r.persistent });
  }, [ask]);

  const initialise = useCallback(async () => {
    const hello = await ask<Hello>("hello", {}, undefined, true);
    if (!hello) {
      const shell = await bridge.status().catch(() => null);
      dispatch({ engine: shell && shell.state === "starting" ? "starting" : "failed", shell });
      return false;
    }
    // Versioned handshake: refuse a service that does not speak what this interface needs.
    const supported = hello.protocol === EXPECTED_PROTOCOL && ALLOWED_OPS.every((op) => hello.capabilities?.operations.includes(op));
    if (!supported) {
      dispatch((s) => ({
        hello,
        engine: "failed",
        notices: [...s.notices.slice(-3), { id: ++noticeSeq, tone: "error", text: translate(s.settings.language, "err.incompatible_service") }],
      }));
      return true; // answered, but not usable: do not keep retrying
    }
    dispatch({ hello, settings: hello.settings, persistent: hello.persistence.available, engine: "ready" });
    const [list, ax01] = await Promise.all([
      ask<DatasetList>("list_datasets", {}, undefined, true),
      ask<Ax01Status>("ax01_status", {}, undefined, true),
    ]);
    if (list) dispatch({ datasets: list.datasets, activeId: list.active });
    if (ax01) dispatch({ ax01 });
    await refreshRecent();
    return true;
  }, [ask, bridge, refreshRecent]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      // The engine may still be importing numerical libraries: retry readiness a few times.
      for (let attempt = 0; attempt < 40 && !cancelled; attempt += 1) {
        if (await initialise()) return;
        const shell = await bridge.status().catch(() => null);
        if (shell && (shell.state === "failed" || shell.state === "exited")) {
          dispatch({ engine: shell.state === "failed" ? "failed" : "stopped", shell });
          return;
        }
        await new Promise((r) => setTimeout(r, 500));
      }
      if (!cancelled) dispatch({ engine: "failed" });
    })();
    const offStatus = bridge.onStatus((shell) => {
      dispatch((s) => ({
        shell,
        engine: shell.state === "exited" ? "stopped" : shell.state === "failed" ? "failed" : s.engine,
      }));
    });
    const offDrag = bridge.onDrag((over) => dispatch({ dragOver: over }));
    const offDrop = bridge.onFileDropped((d) => {
      if (d.rejected || !d.file_id) {
        dispatch((s) => ({ notices: [...s.notices.slice(-3), { id: ++noticeSeq, tone: "info", text: translate(s.settings.language, "welcome.dropRejected") }] }));
        return;
      }
      void apiRef.current?.importGrant({ file_id: d.file_id, name: d.name });
    });
    return () => {
      cancelled = true;
      offStatus();
      offDrag();
      offDrop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ------------------------------------------------------------------ actions */

  const go = useCallback((screen: Screen) => dispatch({ screen }), []);

  const importGrant = useCallback(
    async (grant: Granted, linkAnalysisId?: string) => {
      const probe = await ask<Probe>("probe_csv", {}, grant.file_id);
      if (!probe) return;
      const kinds: Record<string, ColumnKind> = {};
      probe.columns.forEach((c) => (kinds[c.name] = c.proposed_kind));
      dispatch({
        draft: { grant, probe, delimiter: probe.delimiter, decimal: probe.decimal, kinds, busy: false, ...(linkAnalysisId ? { linkAnalysisId } : {}) },
        screen: "dataset",
      });
    },
    [ask],
  );

  const openCsv = useCallback(async () => {
    const grant = await bridge.pickCsv().catch(() => null);
    if (grant) await importGrant(grant);
  }, [bridge, importGrant]);

  const openSample = useCallback(async () => {
    const grant = await bridge.grantSample().catch(() => null);
    if (grant) await importGrant(grant);
  }, [bridge, importGrant]);

  /**
   * Reopen the source file of a saved result. The person picks the file in the native dialog and reviews how it is
   * read, exactly as for any import; the service then links it only if BOTH the raw and the typed (logical) SHA-256
   * equal the saved result's, and never activates it or touches the open dataset and previews.
   */
  const openMatchingFile = useCallback(
    async (analysisId: string) => {
      const grant = await bridge.pickCsv().catch(() => null);
      if (grant) await importGrant(grant, analysisId);
    },
    [bridge, importGrant],
  );

  const refreshAnalyses = useCallback(async () => {
    const current = stateRef.current.analyses;
    const fresh = await Promise.all(current.map((a) => ask<AnalysisPayload>("get_analysis", { analysis_id: a.analysis_id }, undefined, true)));
    dispatch((s) => ({
      analyses: s.analyses.map((a) => fresh.find((f) => f?.analysis_id === a.analysis_id) ?? a),
    }));
  }, [ask]);

  const updateDraft = useCallback(
    async (patch: { delimiter?: "," | ";"; decimal?: "." | ","; kind?: [string, ColumnKind] }) => {
      const draft = stateRef.current.draft;
      if (!draft) return;
      if (patch.kind) {
        const [name, kind] = patch.kind;
        dispatch({ draft: { ...draft, kinds: { ...draft.kinds, [name]: kind }, error: null } });
        return;
      }
      const delimiter = patch.delimiter ?? draft.delimiter;
      const decimal = patch.decimal ?? draft.decimal;
      dispatch({ draft: { ...draft, delimiter, decimal, busy: true } });
      const params: Record<string, unknown> = {};
      if (delimiter) params.delimiter = delimiter;
      if (decimal) params.decimal = decimal;
      const probe = await ask<Probe>("probe_csv", params, draft.grant.file_id);
      const current = stateRef.current.draft;
      if (!current) return;
      if (!probe) {
        dispatch({ draft: { ...current, busy: false } });
        return;
      }
      const kinds: Record<string, ColumnKind> = {};
      probe.columns.forEach((c) => (kinds[c.name] = c.proposed_kind));
      dispatch({ draft: { ...current, probe, delimiter: probe.delimiter, decimal: probe.decimal, kinds, busy: false } });
    },
    [ask],
  );

  const cancelImport = useCallback(() => dispatch({ draft: null }), []);

  const confirmImport = useCallback(async () => {
    const draft = stateRef.current.draft;
    if (!draft || !draft.delimiter || !draft.decimal || draft.probe.header_error) return;
    if (draft.busy || locks.current.load) return;
    locks.current.load = true;
    dispatch({ draft: { ...draft, busy: true } });
    const profile: CsvProfileInput = {
      encoding: draft.probe.encoding,
      delimiter: draft.delimiter,
      decimal: draft.decimal,
      columns: draft.probe.columns.map((c) => ({ name: c.name, kind: draft.kinds[c.name] ?? c.proposed_kind })),
    };
    let failure: ServiceFailure | null = null;
    let summary: DatasetSummary | null = null;
    let linked: { dataset: DatasetSummary; already_open: boolean } | null = null;
    try {
      if (draft.linkAnalysisId) {
        const reply = await bridge.call<{ dataset: DatasetSummary; already_open: boolean }>("load_matching_dataset", { profile, analysis_id: draft.linkAnalysisId }, draft.grant.file_id);
        if (reply.ok) linked = reply.result;
        else failure = reply.error;
      } else {
        const reply = await bridge.call<DatasetSummary>("load_dataset", { profile }, draft.grant.file_id);
        if (reply.ok) summary = reply.result;
        else failure = reply.error;
      }
    } catch {
      failure = { code: "service_unavailable", message: "bridge failure", type: "ShellError", details: {} };
    } finally {
      locks.current.load = false;
    }
    const current = stateRef.current.draft;
    if (linked && draft.linkAnalysisId) {
      // Linked, not activated: the open dataset, its Guard and every preview stay as they were.
      const list = await ask<DatasetList>("list_datasets", {}, undefined, true);
      dispatch({ draft: null, datasets: list ? list.datasets : stateRef.current.datasets, currentId: draft.linkAnalysisId, screen: "results" });
      await refreshAnalyses();
      dispatch((s) => ({ notices: [...s.notices.slice(-3), { id: ++noticeSeq, tone: "info", text: translate(s.settings.language, "link.done") }] }));
      return;
    }
    if (!summary) {
      if (failure) fail(failure); // shown as a notice and beside the affected column
      if (current) dispatch({ draft: { ...current, busy: false, error: failure } });
      return;
    }
    const list = await ask<DatasetList>("list_datasets", {}, undefined, true);
    dispatch({
      draft: null,
      review: null,
      datasets: list ? list.datasets : [...stateRef.current.datasets, summary],
      activeId: summary.dataset_id,
      screen: "dataset",
      selectedColumn: null,
    });
    await refreshAnalyses(); // saved results can now find their plots and members
  }, [bridge, fail, ask, refreshAnalyses]);

  const refreshDatasets = useCallback(async () => {
    const list = await ask<DatasetList>("list_datasets", {}, undefined, true);
    if (list) dispatch({ datasets: list.datasets, activeId: list.active });
  }, [ask]);

  const activateDataset = useCallback(
    async (id: string) => {
      if (stateRef.current.activeId === id) {
        dispatch({ screen: "dataset" });
        return;
      }
      const ok = await ask<DatasetSummary>("activate_dataset", { dataset_id: id });
      if (!ok) return;
      // The Guard invalidated every open preview; the interface drops its copy of the review too.
      dispatch({ review: null, selectedColumn: null, screen: "dataset" });
      await refreshDatasets();
    },
    [ask, refreshDatasets],
  );

  const closeDataset = useCallback(
    async (id: string) => {
      const r = await ask("close_dataset", { dataset_id: id });
      if (!r) return;
      dispatch({ review: null, selectedColumn: null });
      await refreshDatasets();
      await refreshAnalyses();
    },
    [ask, refreshDatasets, refreshAnalyses],
  );

  const selectColumn = useCallback((name: string | null) => dispatch({ selectedColumn: name }), []);

  const applyReview = useCallback(
    (review: Review, plan: PlanInput, mode: Mode, datasetId: string) => {
      dispatch({ reviewing: false, review: { review, plan, mode, datasetId, editing: false } });
    },
    [],
  );

  const propose = useCallback(
    async (plan: PlanInput) => {
      const s = stateRef.current;
      if (!s.activeId) return;
      dispatch({ reviewing: true });
      const existing = s.review?.review.confirmation?.token;
      const review = existing
        ? await ask<Review>("edit_plan", { dataset_id: s.activeId, token: existing, plan })
        : await ask<Review>("propose_plan", { dataset_id: s.activeId, plan });
      if (!review) {
        dispatch({ reviewing: false });
        return;
      }
      applyReview(review, plan, "manual", s.activeId);
    },
    [ask, applyReview],
  );

  const proposeRules = useCallback(
    async (text: string) => {
      const s = stateRef.current;
      if (!s.activeId) return;
      dispatch({ reviewing: true });
      const review = await ask<Review>("propose_rules", { dataset_id: s.activeId, request: text });
      if (!review) {
        dispatch({ reviewing: false });
        return;
      }
      applyReview(review, { operation: "inspect", columns: [] }, "rules", s.activeId);
    },
    [ask, applyReview],
  );

  /* ------------------------------------------------------------------ AX-01 (optional local model) */

  const ax01Refresh = useCallback(async () => {
    const status = await ask<Ax01Status>("ax01_status", {}, undefined, true);
    if (status) dispatch({ ax01: status });
  }, [ask]);

  /** A model operation: it can take many seconds, so the status is polled meanwhile (real state, no guess). */
  const withAx01Poll = useCallback(
    async <T,>(work: () => Promise<T>): Promise<T> => {
      const timer = window.setInterval(() => void ax01Refresh(), 1000);
      try {
        return await work();
      } finally {
        window.clearInterval(timer);
        await ax01Refresh();
      }
    },
    [ax01Refresh],
  );

  const ax01Install = useCallback(async () => {
    const grant = await bridge.pickPackFolder();
    if (!grant) return;
    await withAx01Poll(() => ask<{ installed: boolean }>("ax01_install", {}, grant.file_id));
  }, [bridge, ask, withAx01Poll]);
  const ax01Remove = useCallback(async () => {
    await ask("ax01_remove");
    await ax01Refresh();
  }, [ask, ax01Refresh]);
  const ax01Load = useCallback(async () => {
    // an error reply is shown as a notice; the panel shows the service's own error state either way
    await withAx01Poll(() => ask("ax01_load"));
  }, [ask, withAx01Poll]);
  const ax01Unload = useCallback(async () => {
    await withAx01Poll(() => ask("ax01_unload"));
  }, [ask, withAx01Poll]);

  const markIntroDone = useCallback(() => dispatch({ introDone: true }), []);

  const beginAx01Activity = useCallback((kind: "planning" | "insight") => {
    const id = ++activitySeq;
    dispatch({ ax01Activity: { id, kind, since: performance.now() } });
    return id;
  }, []);
  const endAx01Activity = useCallback((id: number) => {
    dispatch((s) => (s.ax01Activity?.id === id ? { ax01Activity: null } : {}));
  }, []);
  const proposeAx01 = useCallback(
    async (text: string) => {
      const s = stateRef.current;
      if (!s.activeId) return;
      dispatch({ reviewing: true });
      const activity = beginAx01Activity("planning");
      const review = await (async () => {
        try {
          return await withAx01Poll(() => ask<Review>("ax01_propose", { dataset_id: s.activeId!, request: text }));
        } finally {
          endAx01Activity(activity); // only if this request still owns the status
        }
      })();
      if (!review) {
        dispatch({ reviewing: false });
        return;
      }
      if (review.status === "cancelled") {
        dispatch({ reviewing: false, review: null });
        return;
      }
      applyReview(review, { operation: "inspect", columns: [] }, "ax01", s.activeId);
    },
    [ask, applyReview, withAx01Poll, beginAx01Activity, endAx01Activity],
  );
  const cancelAx01 = useCallback(async () => {
    await ask("ax01_cancel", {}, undefined, true);
  }, [ask]);
  const cancelRun = useCallback(async () => {
    await ask("cancel_run", {}, undefined, true);
  }, [ask]);

  const discardPlan = useCallback(async () => {
    const s = stateRef.current;
    const token = s.review?.review.confirmation?.token;
    dispatch({ review: null });
    if (token && s.activeId) await ask("cancel_preview", { dataset_id: s.activeId, token }, undefined, true);
  }, [ask]);

  const editPlan = useCallback(() => {
    // Keep the pending token so a re-proposal goes through the Guard's edit(): the old preview dies.
    dispatch((s) => (s.review ? { review: { ...s.review, editing: true } } : {}));
  }, []);

  const runPlan = useCallback(
    async (event?: { isTrusted?: boolean }) => {
      const s = stateRef.current;
      const view = s.review?.review.confirmation;
      if (event && event.isTrusted === false) return; // only a real user gesture can confirm
      if (!view || !s.activeId || s.running || locks.current.run) return;
      locks.current.run = true; // synchronous: a double click can never send two confirmations
      dispatch({ running: true });
      const out = await ask<AnalysisPayload>("confirm_run", {
        dataset_id: s.activeId,
        token: view.token,
        digest: view.confirmation_digest,
      }).finally(() => {
        locks.current.run = false;
      });
      if (!out) {
        // A refusal means the preview can no longer be used: drop it and ask for a fresh review.
        dispatch({ running: false, review: null });
        return;
      }
      dispatch((cur) => ({
        running: false,
        review: null,
        analyses: [out, ...cur.analyses.filter((a) => a.analysis_id !== out.analysis_id)].slice(0, 24),
        currentId: out.analysis_id,
        screen: "results",
      }));
      await refreshRecent();
    },
    [ask, refreshRecent],
  );

  const mergeAnalysis = useCallback((out: AnalysisPayload) => {
    dispatch((cur) => ({
      analyses: cur.analyses.map((a) => (a.analysis_id === out.analysis_id ? out : a)),
    }));
  }, []);

  const createPassport = useCallback(
    async (analysisId: string) => {
      const out = await ask<AnalysisPayload>("create_passport", { analysis_id: analysisId });
      if (!out) return;
      mergeAnalysis(out);
      dispatch({ screen: "passports" });
      await refreshRecent();
    },
    [ask, mergeAnalysis, refreshRecent],
  );

  const replayPassport = useCallback(
    async (analysisId: string) => {
      const out = await ask<AnalysisPayload>("replay_passport", { analysis_id: analysisId });
      if (out) mergeAnalysis(out);
    },
    [ask, mergeAnalysis],
  );

  const exportArtifact = useCallback(
    async (analysisId: string, kind: "result" | "passport") => {
      const analysis = stateRef.current.analyses.find((a) => a.analysis_id === analysisId);
      const stem = (analysis?.result_sha256 ?? "axiom").slice(0, 12);
      const grant = await bridge.pickSave(kind === "result" ? `axiom-result-${stem}.json` : `axiom-passport-${stem}.json`).catch(() => null);
      if (!grant) return;
      const info = await ask<{ file_sha256: string; identity: string }>("export_artifact", { analysis_id: analysisId, kind }, grant.file_id);
      if (info) notify(translate(stateRef.current.settings.language, "results.exported"));
    },
    [ask, bridge, notify],
  );

  const openRecent = useCallback(
    async (item: RecentItem) => {
      const existing = stateRef.current.analyses.find((a) => a.result_sha256 === item.result_sha256);
      if (existing) {
        dispatch({ currentId: existing.analysis_id, screen: "results" });
        return;
      }
      const out = await ask<AnalysisPayload>("open_saved", { result_sha256: item.result_sha256 });
      if (!out) return;
      dispatch((cur) => ({ analyses: [out, ...cur.analyses].slice(0, 24), currentId: out.analysis_id, screen: "results" }));
    },
    [ask],
  );

  const openSavedPassport = useCallback((sha: string) => ask("open_passport", { passport_sha256: sha }), [ask]);

  const setSettings = useCallback(
    async (patch: Partial<Settings>) => {
      dispatch((s) => ({ settings: { ...s.settings, ...patch } }));
      const r = await ask<{ settings: Settings; persistent: boolean }>("set_settings", { patch }, undefined, true);
      if (r) dispatch({ settings: r.settings, persistent: r.persistent });
    },
    [ask],
  );

  const restartEngine = useCallback(async () => {
    dispatch({ engine: "starting", running: false, review: null });
    const shell = await bridge.restart().catch(() => null);
    dispatch({ shell });
    for (let attempt = 0; attempt < 40; attempt += 1) {
      if (await initialise()) return;
      await new Promise((r) => setTimeout(r, 500));
    }
    dispatch({ engine: "failed" });
  }, [bridge, initialise]);

  const dismissNotice = useCallback(
    (id: number) => dispatch((s) => ({ notices: s.notices.filter((n) => n.id !== id) })),
    [],
  );

  const loadEngineStatus = useCallback(async () => {
    const status = await ask<EngineStatus>("engine_status", {}, undefined, true);
    if (status) dispatch({ engineStatus: status });
  }, [ask]);

  const setCurrent = useCallback((id: string) => dispatch({ currentId: id }), []);

  const prefillBuilder = useCallback(
    async (plan: PlanInput, datasetId?: string | null) => {
      const s = stateRef.current;
      if (s.review) await discardPlan(); // a pending preview belongs to another plan: it is withdrawn, not reused
      if (datasetId && datasetId !== s.activeId) await activateDataset(datasetId);
      dispatch({ prefill: plan, screen: "builder" });
    },
    [discardPlan, activateDataset],
  );
  const consumePrefill = useCallback(() => dispatch({ prefill: null }), []);

  // Automatic AX-01 load: ONE decision per launch, taken when the intro has handed over AND the Core has answered its
  // handshake (settings known) AND the model status is known. It loads only a verified, installed, not-yet-loaded
  // pack and only if the person's setting allows it; it never retries, and a later manual unload is respected
  // because no second decision is ever taken. The load itself is asynchronous on the service's model lane.
  const autoloadDecided = useRef(false);
  useEffect(() => {
    if (autoloadDecided.current) return;
    if (!state.introDone || state.engine !== "ready" || !state.hello || !state.ax01) return;
    autoloadDecided.current = true;
    if (state.settings.ax01_autoload && state.ax01.state === "installed") void ax01Load();
  }, [state.introDone, state.engine, state.hello, state.ax01, state.settings.ax01_autoload, ax01Load]);

  // A loaded model is polled lightly so a worker that disappears is shown as such, not as ready.
  const modelState = state.ax01?.state;
  useEffect(() => {
    if (modelState !== "ready") return;
    const timer = window.setInterval(() => void ax01Refresh(), 5000);
    return () => window.clearInterval(timer);
  }, [modelState, ax01Refresh]);

  const api = useMemo<StudioApi>(
    () => ({
      state, bridge, t, describeFailure, go, openCsv, openSample, importGrant, updateDraft, cancelImport,
      confirmImport, openMatchingFile, refreshAnalyses, activateDataset, closeDataset, selectColumn, propose, proposeRules, discardPlan, editPlan,
      ax01Install, ax01Remove, ax01Load, ax01Unload, ax01Refresh, markIntroDone, proposeAx01, cancelAx01, cancelRun,
      runPlan, createPassport, replayPassport, exportArtifact, openRecent, openSavedPassport, setSettings,
      restartEngine, dismissNotice, notify, loadEngineStatus, setCurrent, prefillBuilder, consumePrefill,
      beginAx01Activity, endAx01Activity,
    }),
    [
      state, bridge, t, describeFailure, go, openCsv, openSample, importGrant, updateDraft, cancelImport,
      confirmImport, openMatchingFile, refreshAnalyses, activateDataset, closeDataset, selectColumn, propose, proposeRules, discardPlan, editPlan,
      ax01Install, ax01Remove, ax01Load, ax01Unload, ax01Refresh, markIntroDone, proposeAx01, cancelAx01, cancelRun,
      runPlan, createPassport, replayPassport, exportArtifact, openRecent, openSavedPassport, setSettings,
      restartEngine, dismissNotice, notify, loadEngineStatus, setCurrent, prefillBuilder, consumePrefill,
      beginAx01Activity, endAx01Activity,
    ],
  );
  useLayoutEffect(() => {
    apiRef.current = api;
  }, [api]);

  return <Ctx.Provider value={api}>{children}</Ctx.Provider>;
}
