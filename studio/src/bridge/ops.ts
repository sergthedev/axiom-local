/** Operations the shell forwards to the Python service. Mirrors `Service.operations` and the Rust allow-list. */
export const ALLOWED_OPS = [
  "hello", "engine_status", "get_settings", "set_settings", "probe_csv", "load_dataset",
  "list_datasets", "activate_dataset", "close_dataset", "preview_rows", "histogram",
  "preview_eligibility", "load_matching_dataset", "cluster_members",
  "propose_plan", "propose_rules", "edit_plan", "cancel_preview", "confirm_run", "cancel_run",
  "get_analysis", "plot_data", "create_passport", "replay_passport", "export_artifact", "list_recent",
  "open_saved", "open_passport", "ax01_status", "ax01_install", "ax01_remove", "ax01_load",
  "ax01_unload", "ax01_propose", "ax01_cancel", "insight_get", "insight_generate", "insight_cancel",
] as const;
export type Op = (typeof ALLOWED_OPS)[number];
