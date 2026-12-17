//! The bridge to the Python service (protocol mpservice/1).
//!
//! The service runs as a child process: one JSON object per line on stdin and
//! stdout, logs on stderr. Requests are re-numbered here and answered by id.
//! If the service dies, the next call starts it again (and reports a restart).
//! On shutdown only the service process is ended: its stdin is closed (it ends
//! at EOF), then it is killed if it has not gone. Run workers the service
//! starts are detached by the service itself and are not touched.

use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Deserialize)]
#[serde(default)]
pub struct Config {
    pub python: String,
    pub service: PathBuf,
    pub args: Vec<String>,
    /// the drafts folder; default Documents/Multiphysics/studies. $MULTIPHYSICS_DRAFTS wins.
    pub drafts: Option<PathBuf>,
    /// the assistant's helper (assistant/helper_main.py): the model loop, in its own process
    pub helper: PathBuf,
    /// the Python that runs the helper when it is not the service's (the hosted path's
    /// client library lives in its own environment); default: `python`
    pub helper_python: Option<String>,
}

impl Default for Config {
    fn default() -> Self {
        // dev default: the service folder next to app/ in this repository
        let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("..");
        Config {
            python: "python".into(),
            service: repo.join("service").join("mpservice_main.py"),
            args: vec!["-I".into(), "-B".into()],
            drafts: None,
            helper: repo.join("assistant").join("helper_main.py"),
            helper_python: None,
        }
    }
}

impl Config {
    /// $MULTIPHYSICS_CONFIG, else multiphysics.config.json next to the exe,
    /// else app/multiphysics.config.json (dev), else the defaults.
    pub fn load() -> (Config, Option<PathBuf>) {
        let mut candidates: Vec<PathBuf> = Vec::new();
        if let Ok(p) = std::env::var("MULTIPHYSICS_CONFIG") {
            candidates.push(PathBuf::from(p));
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(dir) = exe.parent() {
                candidates.push(dir.join("multiphysics.config.json"));
            }
        }
        candidates.push(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("multiphysics.config.json"));
        let mut found = (Config::default(), None);
        for c in candidates {
            if let Ok(text) = std::fs::read_to_string(&c) {
                if let Ok(cfg) = serde_json::from_str::<Config>(&text) {
                    found = (cfg, Some(c));
                    break;
                }
            }
        }
        if let Ok(d) = std::env::var("MULTIPHYSICS_DRAFTS") {
            if !d.is_empty() {
                found.0.drafts = Some(PathBuf::from(d));
            }
        }
        found
    }
}

type Pending = Arc<Mutex<HashMap<u64, Sender<Value>>>>;

struct Running {
    child: Child,
    stdin: ChildStdin,
    alive: Arc<AtomicBool>,
}

pub struct Bridge {
    cfg: Config,
    running: Mutex<Option<Running>>,
    pending: Pending,
    seq: AtomicU64,
    started_once: AtomicBool,
    on_log: Arc<dyn Fn(String) + Send + Sync>,
    on_restart: Arc<dyn Fn() + Send + Sync>,
}

impl Bridge {
    pub fn new(cfg: Config, on_log: impl Fn(String) + Send + Sync + 'static, on_restart: impl Fn() + Send + Sync + 'static) -> Self {
        Bridge {
            cfg,
            running: Mutex::new(None),
            pending: Arc::new(Mutex::new(HashMap::new())),
            seq: AtomicU64::new(0),
            started_once: AtomicBool::new(false),
            on_log: Arc::new(on_log),
            on_restart: Arc::new(on_restart),
        }
    }

    fn spawn(&self) -> Result<Running, String> {
        let mut cmd = Command::new(&self.cfg.python);
        cmd.args(&self.cfg.args)
            .arg(&self.cfg.service)
            // the service and the run workers it starts never need a model's key: whatever the
            // shell's own environment holds is not passed on (only the assistant's helper gets one)
            .env_remove("ANTHROPIC_API_KEY")
            .env_remove("ANTHROPIC_AUTH_TOKEN")
            .env("PYTHONIOENCODING", "utf-8")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = cmd
            .spawn()
            .map_err(|e| format!("The service could not be started ({} {}): {e}", self.cfg.python, self.cfg.service.display()))?;
        let stdin = child.stdin.take().ok_or("no stdin")?;
        let stdout = child.stdout.take().ok_or("no stdout")?;
        let stderr = child.stderr.take().ok_or("no stderr")?;
        let alive = Arc::new(AtomicBool::new(true));

        // stdout: one response per line, matched to its request by id
        {
            let pending = self.pending.clone();
            let alive = alive.clone();
            let log = self.on_log.clone();
            std::thread::spawn(move || {
                for line in BufReader::new(stdout).lines() {
                    let Ok(line) = line else { break };
                    match serde_json::from_str::<Value>(&line) {
                        Ok(msg) => {
                            if let Some(id) = msg.get("id").and_then(Value::as_u64) {
                                if let Some(tx) = pending.lock().unwrap().remove(&id) {
                                    let _ = tx.send(msg);
                                }
                            }
                        }
                        Err(_) => log(format!("[stdout, not JSON] {line}")),
                    }
                }
                alive.store(false, Ordering::SeqCst);
                // every request still waiting gets an error: the service is gone
                for (id, tx) in pending.lock().unwrap().drain() {
                    let _ = tx.send(json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32603, "message": "The service stopped."}}));
                }
            });
        }
        // stderr: log lines, forwarded as events. Read as bytes, not as UTF-8 lines: native code
        // (OpenCASCADE) prints here, in the console's code page. A reader that stopped at its first
        // odd byte closed the pipe's end; the service's next write on stderr then failed (measured
        // 3 Dec on a stand-in service: it died, and the call came back as an error).
        {
            let log = self.on_log.clone();
            std::thread::spawn(move || drain_log(BufReader::new(stderr), |line| log(line)));
        }
        Ok(Running { child, stdin, alive })
    }

    /// One JSON-RPC call. Returns the whole response object ({result} or {error}).
    pub fn call(&self, method: &str, params: Value, timeout: Duration) -> Result<Value, String> {
        let id = self.seq.fetch_add(1, Ordering::SeqCst) + 1;
        let (tx, rx) = channel();
        {
            let mut guard = self.running.lock().unwrap();
            let dead = match guard.as_mut() {
                None => true,
                Some(r) => !r.alive.load(Ordering::SeqCst) || matches!(r.child.try_wait(), Ok(Some(_))),
            };
            if dead {
                if let Some(mut old) = guard.take() {
                    let _ = old.child.kill();
                    let _ = old.child.wait();
                }
                *guard = Some(self.spawn()?);
                if self.started_once.swap(true, Ordering::SeqCst) {
                    (self.on_restart)();
                }
            }
            let running = guard.as_mut().unwrap();
            let mut req = json!({"jsonrpc": "2.0", "id": id, "method": method});
            if params.as_object().map(|o| !o.is_empty()).unwrap_or(!params.is_null()) {
                req["params"] = params;
            }
            self.pending.lock().unwrap().insert(id, tx);
            let line = format!("{}\n", req);
            if let Err(e) = running.stdin.write_all(line.as_bytes()).and_then(|_| running.stdin.flush()) {
                self.pending.lock().unwrap().remove(&id);
                running.alive.store(false, Ordering::SeqCst);
                return Err(format!("Could not write to the service: {e}"));
            }
        }
        match rx.recv_timeout(timeout) {
            Ok(v) => Ok(v),
            Err(_) => {
                self.pending.lock().unwrap().remove(&id);
                Err(format!("No answer to {method} within {} s.", timeout.as_secs()))
            }
        }
    }

    /// End the service: close its stdin, give it a moment, then kill it.
    /// Only this process: detached run workers are not touched.
    pub fn shutdown(&self) {
        let Some(mut r) = self.running.lock().unwrap().take() else { return };
        drop(r.stdin);
        let until = Instant::now() + Duration::from_millis(1500);
        while Instant::now() < until {
            if let Ok(Some(_)) = r.child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = r.child.kill();
        let _ = r.child.wait();
    }
}

/// Every line of `reader` to `log`, bytes that are not UTF-8 shown as U+FFFD, until the stream ends.
fn drain_log(mut reader: impl BufRead, log: impl Fn(String)) {
    let mut raw = Vec::new();
    loop {
        raw.clear();
        match reader.read_until(b'\n', &mut raw) {
            Ok(0) | Err(_) => break,
            Ok(_) => log(String::from_utf8_lossy(&raw).trim_end_matches(['\r', '\n']).to_string()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A service that prints cp1252 bytes on stderr - 256 KB of them, more than a pipe
    /// holds - is still drained, and it still answers after them.
    #[test]
    fn stderr_that_is_not_utf8_is_read_and_the_service_keeps_answering() {
        let dir = std::env::temp_dir().join(format!("mp_bridge_stderr_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let fake = dir.join("fake_service.py");
        std::fs::write(
            &fake,
            "import sys, json\n\
             for line in sys.stdin:\n\
             \x20   req = json.loads(line)\n\
             \x20   if req['method'] == 'say.native':\n\
             \x20       sys.stderr.buffer.write(b'caf\\xe9 \\x96 native print\\n' * 10000)\n\
             \x20       sys.stderr.buffer.flush()\n\
             \x20   sys.stdout.write(json.dumps({'jsonrpc': '2.0', 'id': req['id'], 'result': req['method']}) + '\\n')\n\
             \x20   sys.stdout.flush()\n",
        )
        .unwrap();
        let cfg = Config { python: "python".into(), service: fake, args: vec!["-I".into(), "-B".into()], ..Config::default() };
        let seen = Arc::new(Mutex::new(Vec::<String>::new()));
        let keep = seen.clone();
        let bridge = Bridge::new(cfg, move |line| keep.lock().unwrap().push(line), || {});
        let first = bridge.call("say.native", json!({}), Duration::from_secs(30)).unwrap();
        assert_eq!(first["result"], "say.native");
        let after = bridge.call("still.here", json!({}), Duration::from_secs(30)).unwrap();
        assert_eq!(after["result"], "still.here");
        bridge.shutdown();
        let until = Instant::now() + Duration::from_secs(5);
        let wanted = "caf\u{FFFD} \u{FFFD} native print";
        while Instant::now() < until && seen.lock().unwrap().iter().filter(|l| *l == wanted).count() < 10000 {
            std::thread::sleep(Duration::from_millis(50));
        }
        assert_eq!(seen.lock().unwrap().iter().filter(|l| *l == wanted).count(), 10000);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
