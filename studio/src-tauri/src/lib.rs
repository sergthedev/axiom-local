//! AXIOM Studio desktop shell (STUDIO-001, ADR 0013).
//!
//! A deliberately thin shell: it owns the window, the native file dialogs and the private Python
//! sidecar. The web view can call exactly the commands registered below; none runs a shell, opens a
//! socket or reads a file. Paths reach Python only through grants created by a dialog or a drop.

mod grants;
mod sidecar;

use std::path::PathBuf;
use std::sync::Arc;

use grants::{display_name, is_csv_like, GrantKind, Grants};
use serde::Serialize;
use serde_json::{json, Value};
use sidecar::{Launch, Sidecar, Status};
use tauri::{AppHandle, DragDropEvent, Emitter, Manager, State, WindowEvent};
use tauri_plugin_dialog::DialogExt;

const STATUS_EVENT: &str = "axiom://service-status";
const DROP_EVENT: &str = "axiom://file-dropped";
const DRAG_EVENT: &str = "axiom://drag";
const PERF_ENV: &str = "AXIOM_STUDIO_PERF_OUT";
const SELFTEST_ENV: &str = "AXIOM_STUDIO_SELFTEST_OUT";
const SELFTEST_MODE_ENV: &str = "AXIOM_STUDIO_SELFTEST_MODE";

struct AppState {
    sidecar: Sidecar,
    grants: Grants,
    launch: Launch,
    started_epoch_ms: u128,
}

#[derive(Serialize)]
struct Granted {
    file_id: String,
    name: String,
}

fn error_value(code: &str, message: &str) -> Value {
    json!({"v": 1, "id": null, "ok": false,
           "error": {"code": code, "message": message, "type": "ShellError", "details": {}}})
}

/// The packaged Core runtime: `Contents/Resources/runtime/bin/python3.12` inside this application bundle.
/// The path is built from the bundle's own resource folder and one fixed relative name; it never depends
/// on the working directory, the source tree, a shell PATH, uv, npm, cargo or a system Python.
fn bundled_python(app: &AppHandle) -> Option<PathBuf> {
    let python = app.path().resource_dir().ok()?.join("runtime").join("bin").join("python3.12");
    python.is_file().then_some(python)
}

/// Development launch, compiled into debug builds only: an explicit environment variable or the
/// repository's locked virtual environment. A release build cannot take this path at all.
#[cfg(debug_assertions)]
fn dev_python() -> Option<PathBuf> {
    let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("..");
    let python = std::env::var_os("AXIOM_STUDIO_PYTHON")
        .map(PathBuf::from)
        .unwrap_or_else(|| repo.join(".venv").join("bin").join("python"));
    python.is_file().then_some(python)
}

#[cfg(not(debug_assertions))]
fn dev_python() -> Option<PathBuf> {
    None
}

fn resolve_launch(app: &AppHandle) -> Launch {
    let python = bundled_python(app).or_else(dev_python).unwrap_or_default();
    let data_dir = app.path().app_data_dir().ok();
    let log_dir = app.path().app_log_dir().ok();
    Launch { python, data_dir, log_dir, cwd: std::env::temp_dir() }
}

/// Forward one allow-listed operation to the sidecar. File operations take a grant id, never a path.
#[tauri::command]
async fn service_call(
    state: State<'_, Arc<AppState>>,
    op: String,
    params: Value,
    file_id: Option<String>,
) -> Result<Value, String> {
    let state = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let mut params = params;
        let object = match params.as_object_mut() {
            Some(object) => object,
            None => return error_value("invalid_params", "params must be an object"),
        };
        if object.contains_key("path") {
            return error_value("invalid_params", "paths cannot be supplied by the interface");
        }
        let grant_kind = match op.as_str() {
            "probe_csv" | "load_dataset" | "load_matching_dataset" => Some(GrantKind::Open),
            "export_artifact" => Some(GrantKind::Save),
            "ax01_install" => Some(GrantKind::Dir),
            _ => None,
        };
        match (grant_kind, file_id) {
            (Some(kind), Some(id)) => match state.grants.resolve(&id, kind) {
                Some(path) => {
                    object.insert("path".into(), Value::String(path.to_string_lossy().into_owned()));
                }
                None => return error_value("unknown_file", "this file was not granted by the person"),
            },
            (Some(_), None) => return error_value("unknown_file", "a granted file is required"),
            (None, Some(_)) => return error_value("invalid_params", "this operation takes no file"),
            (None, None) => {}
        }
        state.sidecar.call(&op, params)
    })
    .await
    .map_err(|_| "internal bridge error".to_string())
}

/// Native "open" dialog. Returns an opaque grant, or null if the person cancelled.
#[tauri::command]
async fn pick_csv(app: AppHandle, state: State<'_, Arc<AppState>>) -> Result<Option<Granted>, String> {
    let state = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let picked = app
            .dialog()
            .file()
            .set_title("Open CSV dataset")
            .add_filter("CSV text", &["csv", "txt"])
            .blocking_pick_file();
        let path = picked.and_then(|p| p.into_path().ok())?;
        let name = display_name(&path);
        let file_id = state.grants.insert(GrantKind::Open, path);
        Some(Granted { file_id, name })
    })
    .await
    .map_err(|_| "internal bridge error".to_string())
}

/// Native "choose folder" dialog for an AX-01 model pack. Returns an opaque grant, or null if cancelled.
#[tauri::command]
async fn pick_pack_folder(app: AppHandle, state: State<'_, Arc<AppState>>) -> Result<Option<Granted>, String> {
    let state = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let picked = app
            .dialog()
            .file()
            .set_title("Choose an AX-01 model pack folder")
            .blocking_pick_folder();
        let path = picked.and_then(|p| p.into_path().ok())?;
        if !path.is_dir() {
            return None;
        }
        let name = display_name(&path);
        let file_id = state.grants.insert(GrantKind::Dir, path);
        Some(Granted { file_id, name })
    })
    .await
    .map_err(|_| "internal bridge error".to_string())
}

/// Native "save" dialog for an export. Returns an opaque grant, or null if cancelled.
#[tauri::command]
async fn pick_save(
    app: AppHandle,
    state: State<'_, Arc<AppState>>,
    suggested_name: String,
) -> Result<Option<Granted>, String> {
    let state = state.inner().clone();
    let name: String = suggested_name
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
        .take(96)
        .collect();
    tauri::async_runtime::spawn_blocking(move || {
        let picked = app
            .dialog()
            .file()
            .set_title("Export")
            .set_file_name(if name.is_empty() { "axiom-export.json" } else { &name })
            .add_filter("JSON", &["json"])
            .blocking_save_file();
        let mut path = picked.and_then(|p| p.into_path().ok())?;
        if path.extension().is_none() {
            path.set_extension("json");
        }
        let name = display_name(&path);
        let file_id = state.grants.insert(GrantKind::Save, path);
        Some(Granted { file_id, name })
    })
    .await
    .map_err(|_| "internal bridge error".to_string())
}

/// Grant the synthetic example dataset bundled with the application (`Contents/Resources/examples`).
/// In a debug build the repository copy is used when no bundle exists. Returns null when not present.
#[tauri::command]
fn grant_sample(app: AppHandle, state: State<'_, Arc<AppState>>) -> Option<Granted> {
    let bundled = app.path().resource_dir().ok().map(|d| d.join("examples").join("synthetic_regions.csv"));
    #[cfg(debug_assertions)]
    let fallback = Some(
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("..").join("examples").join("synthetic_regions.csv"),
    );
    #[cfg(not(debug_assertions))]
    let fallback: Option<PathBuf> = None;
    let sample = [bundled, fallback].into_iter().flatten().find(|p| p.is_file())?.canonicalize().ok()?;
    let name = display_name(&sample);
    let file_id = state.grants.insert(GrantKind::Open, sample);
    Some(Granted { file_id, name })
}

/// Measurement runs only: the person started the app with `AXIOM_STUDIO_PERF_OUT=<file>`. A normal launch
/// reports `enabled: false` and `perf_report` refuses, so nothing is recorded or written.
#[tauri::command]
fn perf_config(state: State<'_, Arc<AppState>>) -> Value {
    json!({"enabled": std::env::var_os(PERF_ENV).is_some(), "process_start_epoch_ms": state.started_epoch_ms})
}

#[tauri::command]
fn perf_report(report: Value) -> Result<(), String> {
    let path = std::env::var_os(PERF_ENV).ok_or_else(|| "measurement run not requested".to_string())?;
    let text = serde_json::to_string_pretty(&report).map_err(|_| "report is not serializable".to_string())?;
    if text.len() > 512 * 1024 {
        return Err("report too large".into());
    }
    std::fs::write(path, text).map_err(|_| "report could not be written".to_string())
}

/// The build record written by `build_app.py` into `Contents/Resources/BUILD.json` (commit, build time, intro
/// asset hash, signing note). Read-only, fixed file name, size-bounded; absent in development launches.
#[tauri::command]
fn build_info(app: AppHandle) -> Value {
    let path = match app.path().resource_dir() {
        Ok(dir) => dir.join("BUILD.json"),
        Err(_) => return json!({"available": false}),
    };
    match std::fs::read(&path) {
        Ok(bytes) if bytes.len() <= 16 * 1024 => match serde_json::from_slice::<Value>(&bytes) {
            Ok(mut value) => {
                if let Some(object) = value.as_object_mut() {
                    object.insert("available".into(), Value::Bool(true));
                }
                value
            }
            Err(_) => json!({"available": false}),
        },
        _ => json!({"available": false}),
    }
}

/// Native self-test (STUDIO-003), diagnostic only: active when the person started the app with
/// `AXIOM_STUDIO_SELFTEST_OUT=<file>`. A normal launch reports `enabled: false` and the report command refuses.
#[tauri::command]
fn selftest_config() -> Value {
    let mode = std::env::var(SELFTEST_MODE_ENV).unwrap_or_else(|_| "navigation".into());
    let mode = if ["navigation", "settings", "full", "persist-off", "persist-check"].contains(&mode.as_str()) { mode } else { "navigation".into() };
    json!({"enabled": std::env::var_os(SELFTEST_ENV).is_some(), "mode": mode})
}

#[tauri::command]
fn selftest_report(report: Value) -> Result<(), String> {
    let path = std::env::var_os(SELFTEST_ENV).ok_or_else(|| "self-test not requested".to_string())?;
    let text = serde_json::to_string_pretty(&report).map_err(|_| "report is not serializable".to_string())?;
    if text.len() > 256 * 1024 {
        return Err("report too large".into());
    }
    std::fs::write(path, text).map_err(|_| "report could not be written".to_string())
}

#[tauri::command]
fn service_status(state: State<'_, Arc<AppState>>) -> Status {
    state.sidecar.status()
}

/// An explicit restart requested by the person (for example after the engine stopped).
#[tauri::command]
async fn service_restart(state: State<'_, Arc<AppState>>) -> Result<Status, String> {
    let state = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        state.sidecar.start(&state.launch);
        state.sidecar.status()
    })
    .await
    .map_err(|_| "internal bridge error".to_string())
}

pub fn run() {
    let started_epoch_ms = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0);
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(move |app| {
            let handle = app.handle().clone();
            let on_status: Arc<dyn Fn(Status) + Send + Sync> = Arc::new(move |status| {
                let _ = handle.emit(STATUS_EVENT, status);
            });
            let launch = resolve_launch(app.handle());
            let state = Arc::new(AppState { sidecar: Sidecar::new(on_status), grants: Grants::default(), launch, started_epoch_ms });
            state.sidecar.start(&state.launch);
            app.manage(state);
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::DragDrop(drag) = event {
                match drag {
                    DragDropEvent::Enter { .. } => {
                        let _ = window.emit(DRAG_EVENT, json!({"over": true}));
                    }
                    DragDropEvent::Leave => {
                        let _ = window.emit(DRAG_EVENT, json!({"over": false}));
                    }
                    DragDropEvent::Drop { paths, .. } => {
                        let _ = window.emit(DRAG_EVENT, json!({"over": false}));
                        let state = window.state::<Arc<AppState>>();
                        let payload = match paths.first() {
                            Some(path) if is_csv_like(path) && path.is_file() => {
                                let file_id = state.grants.insert(GrantKind::Open, path.clone());
                                json!({"file_id": file_id, "name": display_name(path), "count": paths.len()})
                            }
                            Some(path) => json!({"rejected": true, "name": display_name(path)}),
                            None => json!({"rejected": true, "name": ""}),
                        };
                        let _ = window.emit(DROP_EVENT, payload);
                    }
                    _ => {}
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            service_call,
            pick_csv,
            pick_save,
            pick_pack_folder,
            grant_sample,
            service_status,
            service_restart,
            perf_config,
            perf_report,
            selftest_config,
            selftest_report,
            build_info
        ])
        .build(tauri::generate_context!())
        .expect("failed to build the AXIOM Studio shell")
        .run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                if let Some(state) = app.try_state::<Arc<AppState>>() {
                    state.sidecar.stop();
                }
            }
        });
}
