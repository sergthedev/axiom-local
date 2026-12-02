//! The private Python sidecar: spawn, line framing, request/response matching, lifecycle.
//!
//! One child process speaking the `axiom.studio/1` JSON-lines protocol on stdio. No socket, no
//! port, no shell: the executable and arguments are fixed, the environment is cleared down to a
//! short list, and every request is validated against an allow-list and a size bound before it is
//! written. Responses are bounded as well; an oversize or non-JSON line is a protocol violation and
//! stops the child. When the child exits, every pending request fails with `service_exited`.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};
use std::thread;

use serde::Serialize;
use serde_json::{json, Value};

pub const MAX_REQUEST_BYTES: usize = 900 * 1024; // below the service's 1 MiB limit
pub const MAX_RESPONSE_BYTES: usize = 64 * 1024 * 1024;
const STDERR_KEEP: usize = 20;

/// Operations the shell will forward. Mirrors `Service.operations` in the Python service, which
/// enforces the same list again.
pub const ALLOWED_OPS: &[&str] = &[
    "hello", "engine_status", "get_settings", "set_settings", "probe_csv", "load_dataset",
    "list_datasets", "activate_dataset", "close_dataset", "preview_rows", "histogram",
    "preview_eligibility", "load_matching_dataset", "cluster_members",
    "propose_plan", "propose_rules", "edit_plan", "cancel_preview", "confirm_run", "cancel_run",
    "get_analysis", "plot_data", "create_passport", "replay_passport", "export_artifact", "list_recent",
    "open_saved", "open_passport", "ax01_status", "ax01_install", "ax01_remove", "ax01_load",
    "ax01_unload", "ax01_propose", "ax01_cancel", "insight_get", "insight_generate", "insight_cancel",
];

#[derive(Clone, Copy, PartialEq, Eq, Serialize, Debug)]
#[serde(rename_all = "snake_case")]
pub enum State {
    Starting,
    Running,
    Exited,
    Failed,
}

#[derive(Clone, Serialize, Debug)]
pub struct Status {
    pub state: State,
    pub detail: String,
    pub restarts: u32,
    pub last_messages: Vec<String>,
}

type Pending = Arc<Mutex<HashMap<String, Sender<Value>>>>;

struct Live {
    child: Child,
    stdin: ChildStdin,
}

pub struct Sidecar {
    live: Mutex<Option<Live>>,
    pending: Pending,
    status: Arc<Mutex<Status>>,
    counter: Mutex<u64>,
    generation: Arc<Mutex<u64>>,
    on_status: Arc<dyn Fn(Status) + Send + Sync>,
}

pub struct Launch {
    pub python: PathBuf,
    pub data_dir: Option<PathBuf>,
    /// Bounded, content-free diagnostics of the service (`~/Library/Logs/<identifier>`); None disables it.
    pub log_dir: Option<PathBuf>,
    pub cwd: PathBuf,
}

fn error_value(code: &str, message: &str) -> Value {
    json!({"v": 1, "id": null, "ok": false,
           "error": {"code": code, "message": message, "type": "ShellError", "details": {}}})
}

impl Sidecar {
    pub fn new(on_status: Arc<dyn Fn(Status) + Send + Sync>) -> Self {
        Sidecar {
            live: Mutex::new(None),
            pending: Arc::new(Mutex::new(HashMap::new())),
            status: Arc::new(Mutex::new(Status {
                state: State::Starting,
                detail: "not started".into(),
                restarts: 0,
                last_messages: vec![],
            })),
            counter: Mutex::new(0),
            generation: Arc::new(Mutex::new(0)),
            on_status,
        }
    }

    pub fn status(&self) -> Status {
        self.status.lock().unwrap().clone()
    }

    fn set_status(&self, state: State, detail: &str) {
        set_status(&self.status, &self.on_status, state, detail);
    }

    pub fn start(&self, launch: &Launch) {
        self.stop();
        if launch.python.as_os_str().is_empty() || !launch.python.is_file() {
            self.set_status(State::Failed, "python_not_found");
            return;
        }
        let mut cmd = Command::new(&launch.python);
        // -I: no user site, no PYTHON* variables, no script directory; -B: never write bytecode into the bundle
        cmd.args(["-I", "-B", "-m", "axiom_studio"])
            .current_dir(&launch.cwd)
            .env_clear()
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        // A fixed PATH: the service never depends on the launching shell (Finder starts apps with a minimal one).
        cmd.env("PATH", "/usr/bin:/bin:/usr/sbin:/sbin");
        for key in ["HOME", "TMPDIR", "LANG", "LC_ALL", "USER"] {
            if let Ok(value) = std::env::var(key) {
                cmd.env(key, value);
            }
        }
        if let Some(dir) = &launch.data_dir {
            cmd.env("AXIOM_STUDIO_DATA_DIR", dir);
        }
        let mut child = match cmd.spawn() {
            Ok(child) => child,
            Err(err) => {
                self.set_status(State::Failed, &format!("spawn_failed: {:?}", err.kind()));
                return;
            }
        };
        let stdin = child.stdin.take().unwrap();
        let stdout = child.stdout.take().unwrap();
        let stderr = child.stderr.take().unwrap();
        let generation = {
            let mut g = self.generation.lock().unwrap();
            *g += 1;
            *g
        };
        {
            let mut status = self.status.lock().unwrap();
            if generation > 1 {
                status.restarts += 1;
            }
            status.last_messages.clear();
        }
        *self.live.lock().unwrap() = Some(Live { child, stdin });
        self.set_status(State::Running, "process started");

        let pending = self.pending.clone();
        let status = self.status.clone();
        let on_status = self.on_status.clone();
        let gen_ref = self.generation.clone();
        thread::spawn(move || {
            read_responses(stdout, &pending, MAX_RESPONSE_BYTES);
            // Only report the exit of the current child, not of one that was replaced.
            if *gen_ref.lock().unwrap() == generation {
                fail_all(&pending, "service_exited", "the analysis engine stopped");
                set_status(&status, &on_status, State::Exited, "process exited");
            }
        });
        let status = self.status.clone();
        let log_path = launch.log_dir.as_ref().map(|d| d.join("service.log"));
        thread::spawn(move || {
            for line in BufReader::new(stderr.take(1 << 20)).lines().map_while(Result::ok) {
                let short: String = line.chars().take(200).collect();
                append_log(log_path.as_deref(), &short);
                let mut s = status.lock().unwrap();
                s.last_messages.push(short);
                let excess = s.last_messages.len().saturating_sub(STDERR_KEEP);
                s.last_messages.drain(..excess);
            }
        });
    }

    pub fn stop(&self) {
        let live = self.live.lock().unwrap().take();
        if let Some(mut live) = live {
            let _ = live.stdin.write_all(b"{\"v\":1,\"id\":\"bye\",\"op\":\"shutdown\",\"params\":{}}\n");
            let _ = live.stdin.flush();
            drop(live.stdin);
            for _ in 0..20 {
                if matches!(live.child.try_wait(), Ok(Some(_))) {
                    break;
                }
                thread::sleep(std::time::Duration::from_millis(50));
            }
            let _ = live.child.kill();
            let _ = live.child.wait();
        }
        fail_all(&self.pending, "service_exited", "the analysis engine was stopped");
    }

    /// Forward one validated request and wait for its response (or for the child to exit).
    pub fn call(&self, op: &str, params: Value) -> Value {
        if !ALLOWED_OPS.contains(&op) {
            return error_value("operation_not_allowed", "this operation is not available");
        }
        if !params.is_object() {
            return error_value("invalid_params", "params must be an object");
        }
        let id = {
            let mut c = self.counter.lock().unwrap();
            *c += 1;
            format!("q{}", *c)
        };
        let request = json!({"v": 1, "id": id, "op": op, "params": params});
        let mut line = match serde_json::to_vec(&request) {
            Ok(line) => line,
            Err(_) => return error_value("invalid_params", "params are not serializable"),
        };
        if line.len() > MAX_REQUEST_BYTES {
            return error_value("request_too_large", "request exceeds the size limit");
        }
        line.push(b'\n');
        let (tx, rx) = channel();
        self.pending.lock().unwrap().insert(id.clone(), tx);
        let written = {
            let mut live = self.live.lock().unwrap();
            match live.as_mut() {
                Some(live) => live.stdin.write_all(&line).and_then(|_| live.stdin.flush()).is_ok(),
                None => false,
            }
        };
        if !written {
            self.pending.lock().unwrap().remove(&id);
            return error_value("service_unavailable", "the analysis engine is not running");
        }
        rx.recv().unwrap_or_else(|_| error_value("service_exited", "the analysis engine stopped"))
    }
}

const LOG_MAX_BYTES: u64 = 256 * 1024;

/// Append one diagnostic line to the service log, rotating once at 256 KiB. Diagnostics are the
/// service's own stderr lines (codes and types, never data); a failure to log is ignored.
fn append_log(path: Option<&std::path::Path>, line: &str) {
    let Some(path) = path else { return };
    if let Some(dir) = path.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    if std::fs::metadata(path).map(|m| m.len() > LOG_MAX_BYTES).unwrap_or(false) {
        let _ = std::fs::rename(path, path.with_extension("log.1"));
    }
    if let Ok(mut file) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(file, "{line}");
    }
}

fn set_status(
    status: &Arc<Mutex<Status>>,
    on_status: &Arc<dyn Fn(Status) + Send + Sync>,
    state: State,
    detail: &str,
) {
    let snapshot = {
        let mut s = status.lock().unwrap();
        s.state = state;
        s.detail = detail.into();
        s.clone()
    };
    on_status(snapshot);
}

fn fail_all(pending: &Pending, code: &str, message: &str) {
    let senders: Vec<Sender<Value>> = pending.lock().unwrap().drain().map(|(_, tx)| tx).collect();
    for tx in senders {
        let _ = tx.send(error_value(code, message));
    }
}

fn read_responses(stdout: impl Read, pending: &Pending, max_bytes: usize) {
    let mut reader = BufReader::new(stdout);
    let mut buf: Vec<u8> = Vec::new();
    loop {
        buf.clear();
        // Bounded line read: an over-long line is a protocol violation, not an allocation.
        let n = match (&mut reader).take(max_bytes as u64 + 1).read_until(b'\n', &mut buf) {
            Ok(n) => n,
            Err(_) => return,
        };
        if n == 0 {
            return;
        }
        if buf.len() > max_bytes || buf.last() != Some(&b'\n') {
            fail_all(pending, "protocol_violation", "oversized or truncated response");
            return;
        }
        let value: Value = match serde_json::from_slice(&buf) {
            Ok(v) => v,
            Err(_) => {
                fail_all(pending, "protocol_violation", "response is not JSON");
                return;
            }
        };
        let id = value.get("id").and_then(Value::as_str).map(str::to_owned);
        if let Some(id) = id {
            if let Some(tx) = pending.lock().unwrap().remove(&id) {
                let _ = tx.send(value);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;
    use std::sync::mpsc::Receiver;

    fn pending_with(ids: &[&str]) -> (Pending, Vec<Receiver<Value>>) {
        let pending: Pending = Arc::new(Mutex::new(HashMap::new()));
        let mut receivers = vec![];
        for id in ids {
            let (tx, rx) = channel();
            pending.lock().unwrap().insert((*id).to_string(), tx);
            receivers.push(rx);
        }
        (pending, receivers)
    }

    fn code_of(value: &Value) -> String {
        value["error"]["code"].as_str().unwrap_or("").to_string()
    }

    #[test]
    fn responses_are_matched_by_id_in_any_order() {
        let (pending, rx) = pending_with(&["a", "b"]);
        let input = b"{\"v\":1,\"id\":\"b\",\"ok\":true,\"result\":2}\n{\"v\":1,\"id\":\"a\",\"ok\":true,\"result\":1}\n";
        read_responses(Cursor::new(&input[..]), &pending, 1024);
        assert_eq!(rx[0].recv().unwrap()["result"], 1);
        assert_eq!(rx[1].recv().unwrap()["result"], 2);
    }

    #[test]
    fn an_oversize_response_is_a_protocol_violation_and_fails_pending_requests() {
        let (pending, rx) = pending_with(&["a"]);
        let mut line = br#"{"v":1,"id":"zzz","ok":true,"result":""#.to_vec();
        line.extend(std::iter::repeat(b'x').take(4096));
        line.extend(br#""}"#);
        line.push(b'\n');
        read_responses(Cursor::new(line), &pending, 1024);
        assert_eq!(code_of(&rx[0].recv().unwrap()), "protocol_violation");
    }

    #[test]
    fn a_non_json_line_stops_the_reader() {
        let (pending, rx) = pending_with(&["a"]);
        read_responses(Cursor::new(&b"not json\n"[..]), &pending, 1024);
        assert_eq!(code_of(&rx[0].recv().unwrap()), "protocol_violation");
    }

    #[test]
    fn an_unterminated_final_line_is_not_accepted() {
        let (pending, rx) = pending_with(&["a"]);
        read_responses(Cursor::new(&b"{\"v\":1,\"id\":\"a\",\"ok\":true}"[..]), &pending, 1024);
        assert_eq!(code_of(&rx[0].recv().unwrap()), "protocol_violation");
    }

    #[test]
    fn a_response_for_an_unknown_id_is_ignored() {
        let (pending, rx) = pending_with(&["a"]);
        read_responses(Cursor::new(&b"{\"v\":1,\"id\":\"other\",\"ok\":true,\"result\":0}\n"[..]), &pending, 1024);
        assert!(rx[0].try_recv().is_err());
        assert_eq!(pending.lock().unwrap().len(), 1);
    }

    fn idle_sidecar() -> Sidecar {
        Sidecar::new(Arc::new(|_| {}))
    }

    #[test]
    fn operations_outside_the_allow_list_are_refused_before_anything_is_written() {
        let sidecar = idle_sidecar();
        for op in ["shutdown", "run_shell", "exec", "read_file", "load_dataset ", ""] {
            let reply = sidecar.call(op, json!({}));
            assert_eq!(code_of(&reply), "operation_not_allowed", "op {op:?}");
        }
    }

    #[test]
    fn params_must_be_an_object_and_requests_are_bounded() {
        let sidecar = idle_sidecar();
        assert_eq!(code_of(&sidecar.call("hello", json!([1]))), "invalid_params");
        let big = "x".repeat(MAX_REQUEST_BYTES + 1);
        assert_eq!(code_of(&sidecar.call("set_settings", json!({"patch": {"theme": big}}))), "request_too_large");
    }

    #[test]
    fn a_stopped_sidecar_reports_unavailable_not_a_fake_answer() {
        let sidecar = idle_sidecar();
        assert_eq!(code_of(&sidecar.call("hello", json!({}))), "service_unavailable");
    }

    #[test]
    fn the_allow_list_has_no_shell_or_free_path_operation() {
        for banned in ["shutdown", "exec", "shell", "eval", "read_file", "write_file", "http"] {
            assert!(!ALLOWED_OPS.contains(&banned), "{banned} must not be forwardable");
        }
    }

    /// The interpreter under test: `AXIOM_STUDIO_TEST_PYTHON` (for example the runtime inside a built
    /// .app, to test the packaged path) or the repository's locked virtual environment.
    fn repo_python() -> Option<PathBuf> {
        let python = std::env::var_os("AXIOM_STUDIO_TEST_PYTHON")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../.venv/bin/python"));
        python.is_file().then_some(python)
    }

    #[test]
    fn a_missing_or_empty_interpreter_is_reported_and_nothing_else_is_tried() {
        let sidecar = idle_sidecar();
        for python in [PathBuf::new(), PathBuf::from("/nonexistent/python3.12")] {
            let launch = Launch { python, data_dir: None, log_dir: None, cwd: std::env::temp_dir() };
            sidecar.start(&launch);
            let status = sidecar.status();
            assert_eq!(status.state, State::Failed);
            assert_eq!(status.detail, "python_not_found");
            assert_eq!(code_of(&sidecar.call("hello", json!({}))), "service_unavailable");
        }
    }

    #[test]
    fn the_service_log_is_bounded_and_rotates_once() {
        let dir = std::env::temp_dir().join(format!("axiom-log-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let log = dir.join("service.log");
        append_log(Some(&log), "first line");
        assert_eq!(std::fs::read_to_string(&log).unwrap(), "first line\n");
        let filler = "x".repeat(1000);
        for _ in 0..300 {
            append_log(Some(&log), &filler);
        }
        assert!(log.metadata().unwrap().len() <= LOG_MAX_BYTES + 2000);
        assert!(log.with_extension("log.1").is_file());
        append_log(None, "ignored");
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// The real bridge: spawn the real Python service and make an actual call through it.
    #[test]
    fn real_sidecar_round_trip_and_lifecycle() {
        let Some(python) = repo_python() else {
            eprintln!("skipped: run `uv sync --locked` to create the repository virtual environment");
            return;
        };
        let sidecar = idle_sidecar();
        let launch = Launch { python, data_dir: None, log_dir: None, cwd: std::env::temp_dir() };
        sidecar.start(&launch);
        let hello = sidecar.call("hello", json!({}));
        assert_eq!(hello["ok"], true, "{hello}");
        assert_eq!(hello["result"]["protocol"], "axiom.studio/1");
        assert_eq!(hello["result"]["modes"]["ax01"]["state"], "not_installed");
        // The service refuses what the shell would never send, too.
        let refused = sidecar.call("preview_rows", json!({"dataset_id": "nope", "offset": 0, "limit": 1}));
        assert_eq!(code_of(&refused), "unknown_dataset");
        sidecar.stop();
        assert_eq!(code_of(&sidecar.call("hello", json!({}))), "service_unavailable");
        sidecar.start(&launch); // an explicit restart works
        assert_eq!(sidecar.call("hello", json!({}))["ok"], true);
        sidecar.stop();
    }
}
