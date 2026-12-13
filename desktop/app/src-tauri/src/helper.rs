//! The assistant's helper process (wire mphelper/1, assistant/PROTOCOL.md) and
//! the one secret the shell keeps for it.
//!
//! The helper runs the model loop. The shell starts it, hands its stdout lines
//! to the page as events and writes the page's lines to its stdin; the page
//! executes every tool call through the service, so the helper never touches
//! the study itself.
//!
//! The API key lives in the Windows Credential Manager. It goes one way only:
//! the person types it once, the shell stores it, and the shell puts it into
//! the helper's own environment when the hosted path is started. No command
//! returns it and it is never written to a log, an event or a file.
//!
//! The local path may only speak to this computer: its address is checked here
//! before the helper is started, and again by the helper.

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// What the hosted path's key is stored under.
pub const KEY_TARGET: &str = "Multiphysics/assistant/claude-api";

/// The longest line the page may send the helper (a turn's start carries the four cards and the tools).
pub const MAX_LINE: usize = 4 * 1024 * 1024;

// ---------------------------------------------------------------- the secret

#[cfg(windows)]
mod cred {
    use std::ffi::c_void;

    #[repr(C)]
    struct FileTime {
        low: u32,
        high: u32,
    }

    #[repr(C)]
    struct CredentialW {
        flags: u32,
        kind: u32,
        target_name: *mut u16,
        comment: *mut u16,
        last_written: FileTime,
        blob_size: u32,
        blob: *mut u8,
        persist: u32,
        attribute_count: u32,
        attributes: *mut c_void,
        target_alias: *mut u16,
        user_name: *mut u16,
    }

    const CRED_TYPE_GENERIC: u32 = 1;
    const CRED_PERSIST_LOCAL_MACHINE: u32 = 2;
    const MAX_BLOB: usize = 2560;

    #[link(name = "advapi32")]
    extern "system" {
        fn CredWriteW(credential: *const CredentialW, flags: u32) -> i32;
        fn CredReadW(target: *const u16, kind: u32, flags: u32, credential: *mut *mut CredentialW) -> i32;
        fn CredDeleteW(target: *const u16, kind: u32, flags: u32) -> i32;
        fn CredFree(buffer: *mut c_void);
    }

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain(std::iter::once(0)).collect()
    }

    pub fn write(target: &str, secret: &str) -> Result<(), String> {
        let mut blob = secret.as_bytes().to_vec();
        if blob.is_empty() || blob.len() > MAX_BLOB {
            return Err("key.size".into());
        }
        let mut name = wide(target);
        let mut user = wide("Multiphysics");
        let credential = CredentialW {
            flags: 0,
            kind: CRED_TYPE_GENERIC,
            target_name: name.as_mut_ptr(),
            comment: std::ptr::null_mut(),
            last_written: FileTime { low: 0, high: 0 },
            blob_size: blob.len() as u32,
            blob: blob.as_mut_ptr(),
            persist: CRED_PERSIST_LOCAL_MACHINE,
            attribute_count: 0,
            attributes: std::ptr::null_mut(),
            target_alias: std::ptr::null_mut(),
            user_name: user.as_mut_ptr(),
        };
        let ok = unsafe { CredWriteW(&credential, 0) };
        wipe(&mut blob);
        if ok != 0 {
            Ok(())
        } else {
            Err("key.store".into())
        }
    }

    pub fn read(target: &str) -> Option<String> {
        let name = wide(target);
        let mut out: *mut CredentialW = std::ptr::null_mut();
        let ok = unsafe { CredReadW(name.as_ptr(), CRED_TYPE_GENERIC, 0, &mut out) };
        if ok == 0 || out.is_null() {
            return None;
        }
        let secret = unsafe {
            let c = &*out;
            let bytes = if c.blob.is_null() { &[][..] } else { std::slice::from_raw_parts(c.blob, c.blob_size as usize) };
            let s = String::from_utf8(bytes.to_vec()).ok();
            CredFree(out as *mut c_void);
            s
        };
        secret.filter(|s| !s.is_empty())
    }

    /// Whether a non-empty secret is stored, without copying it out.
    pub fn exists(target: &str) -> bool {
        let name = wide(target);
        let mut out: *mut CredentialW = std::ptr::null_mut();
        let ok = unsafe { CredReadW(name.as_ptr(), CRED_TYPE_GENERIC, 0, &mut out) };
        if ok == 0 || out.is_null() {
            return false;
        }
        unsafe {
            let present = (*out).blob_size > 0 && !(*out).blob.is_null();
            CredFree(out as *mut c_void);
            present
        }
    }

    /// Zero a buffer in a way the compiler may not drop as a dead store.
    fn wipe(buffer: &mut [u8]) {
        for b in buffer.iter_mut() {
            unsafe { std::ptr::write_volatile(b, 0) };
        }
        std::sync::atomic::compiler_fence(std::sync::atomic::Ordering::SeqCst);
    }

    pub fn delete(target: &str) -> bool {
        let name = wide(target);
        unsafe { CredDeleteW(name.as_ptr(), CRED_TYPE_GENERIC, 0) != 0 }
    }
}

#[cfg(not(windows))]
mod cred {
    pub fn exists(_target: &str) -> bool {
        false
    }
    pub fn write(_target: &str, _secret: &str) -> Result<(), String> {
        Err("key.platform".into())
    }
    pub fn read(_target: &str) -> Option<String> {
        None
    }
    pub fn delete(_target: &str) -> bool {
        false
    }
}

/// Store the key. Surrounding white space is dropped; anything with white
/// space or a control character inside is refused (a paste of something else).
pub fn key_set(target: &str, key: &str) -> Result<(), String> {
    let key = key.trim();
    if key.is_empty() {
        return Err("key.empty".into());
    }
    if key.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("key.shape".into());
    }
    cred::write(target, key)
}

pub fn key_present(target: &str) -> bool {
    cred::exists(target)
}

pub fn key_clear(target: &str) -> bool {
    cred::delete(target)
}

/// `multiphysics --cred-selftest`: a made-up value under a test name is stored,
/// read back and removed. The real key's entry is not touched.
pub fn selftest() -> bool {
    let target = "Multiphysics/selftest/not-a-key";
    let value = "selftest-value-not-a-key";
    let _ = cred::delete(target);
    let absent = !key_present(target);
    let stored = key_set(target, &format!("  {value}\n")).is_ok();
    let back = cred::read(target).as_deref() == Some(value);
    let refused = key_set(target, "two words").is_err() && key_set(target, "   ").is_err();
    let removed = key_clear(target) && !key_present(target);
    println!("cred selftest: absent={absent} stored={stored} back={back} refused={refused} removed={removed}");
    absent && stored && back && refused && removed
}

// ------------------------------------------------------------- what to start

/// The model path the person picked. Nothing is started for any other word.
#[derive(Debug, Clone, PartialEq)]
pub enum Path {
    /// the hosted path: needs the stored key
    Claude,
    /// the local path: a model server on this computer
    Local,
    /// a scripted stand-in (no model): tests and walks only
    Stub(String),
}

pub fn path_of(word: &str, stubs_allowed: bool) -> Result<Path, String> {
    match word {
        "claude" => Ok(Path::Claude),
        "local" => Ok(Path::Local),
        "perfect" | "careless" | "replay" if stubs_allowed => Ok(Path::Stub(word.to_string())),
        _ => Err("assistant.path.unknown".into()),
    }
}

/// A model's name as a setting: letters, digits and `. _ : - /`, at most 80.
pub fn model_ok(model: &str) -> bool {
    !model.is_empty()
        && model.len() <= 80
        && model.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | ':' | '-' | '/'))
}

/// The local path's address must be this computer and nothing else:
/// `http://127.0.0.1[:port]`, `http://localhost[:port]` or `http://[::1][:port]`.
pub fn local_endpoint_ok(endpoint: &str) -> bool {
    let Some(rest) = endpoint.strip_prefix("http://") else { return false };
    let rest = rest.strip_suffix('/').unwrap_or(rest);
    let after = ["127.0.0.1", "localhost", "[::1]"].iter().find_map(|h| rest.strip_prefix(h));
    match after {
        Some("") => true,
        Some(port) => match port.strip_prefix(':') {
            Some(digits) => !digits.is_empty() && digits.len() <= 5 && digits.chars().all(|c| c.is_ascii_digit()) && digits.parse::<u32>().map(|p| p > 0 && p < 65536).unwrap_or(false),
            None => false,
        },
        None => false,
    }
}

pub struct Start {
    pub python: String,
    pub python_args: Vec<String>,
    pub script: PathBuf,
    pub path: Path,
    pub model: Option<String>,
    pub endpoint: Option<String>,
    pub log: Option<PathBuf>,
    pub stub_set: Option<PathBuf>,
}

// ---------------------------------------------------------------- the process

struct Running {
    child: Child,
    stdin: ChildStdin,
}

pub struct Helper {
    running: Mutex<Option<Running>>,
    on_line: Arc<dyn Fn(String) + Send + Sync>,
    on_end: Arc<dyn Fn() + Send + Sync>,
}

impl Helper {
    pub fn new(on_line: impl Fn(String) + Send + Sync + 'static, on_end: impl Fn() + Send + Sync + 'static) -> Self {
        Helper { running: Mutex::new(None), on_line: Arc::new(on_line), on_end: Arc::new(on_end) }
    }

    /// Start the helper for one path (a running one is ended first).
    pub fn start(&self, s: Start) -> Result<(), String> {
        self.stop();
        if let Some(m) = &s.model {
            if !model_ok(m) {
                return Err("assistant.model.shape".into());
            }
        }
        let mut cmd = Command::new(&s.python);
        cmd.args(&s.python_args).arg(&s.script);
        // the key reaches a child only on the hosted path; whatever the shell's own
        // environment holds is not passed on
        cmd.env_remove("ANTHROPIC_API_KEY").env_remove("ANTHROPIC_AUTH_TOKEN");
        match &s.path {
            Path::Claude => {
                let key = cred::read(KEY_TARGET).ok_or("assistant.key.missing")?;
                cmd.args(["--provider", "claude"]).env("ANTHROPIC_API_KEY", key);
            }
            Path::Local => {
                let endpoint = s.endpoint.as_deref().ok_or("assistant.local.no_endpoint")?;
                if !local_endpoint_ok(endpoint) {
                    return Err("assistant.local.not_this_computer".into());
                }
                cmd.args(["--provider", "local", "--endpoint", endpoint]);
            }
            Path::Stub(name) => {
                cmd.args(["--provider", name]);
                if let Some(set) = &s.stub_set {
                    cmd.arg("--set").arg(set);
                }
            }
        }
        if let Some(m) = &s.model {
            cmd.args(["--model", m]);
        }
        if let Some(log) = &s.log {
            if let Some(dir) = log.parent() {
                let _ = std::fs::create_dir_all(dir);
            }
            cmd.arg("--log").arg(log);
        }
        cmd.env("PYTHONIOENCODING", "utf-8").stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = cmd.spawn().map_err(|_| "assistant.helper.start".to_string())?;
        let stdin = child.stdin.take().ok_or("assistant.helper.start")?;
        let stdout = child.stdout.take().ok_or("assistant.helper.start")?;
        let stderr = child.stderr.take().ok_or("assistant.helper.start")?;
        {
            let on_line = self.on_line.clone();
            let on_end = self.on_end.clone();
            std::thread::spawn(move || {
                for line in BufReader::new(stdout).lines() {
                    let Ok(line) = line else { break };
                    if !line.trim().is_empty() {
                        on_line(line);
                    }
                }
                on_end();
            });
        }
        // stderr is read so the helper never blocks on it, and dropped: a traceback
        // may hold the person's words, and those go nowhere but the page
        std::thread::spawn(move || for _ in BufReader::new(stderr).lines() {});
        *self.running.lock().unwrap() = Some(Running { child, stdin });
        Ok(())
    }

    /// One line from the page to the helper.
    pub fn send(&self, line: &str) -> Result<(), String> {
        if line.len() > MAX_LINE {
            return Err("assistant.line.size".into());
        }
        if line.contains('\n') || line.contains('\r') {
            return Err("assistant.line.shape".into());
        }
        let mut guard = self.running.lock().unwrap();
        let Some(r) = guard.as_mut() else { return Err("assistant.helper.not_running".into()) };
        if matches!(r.child.try_wait(), Ok(Some(_))) {
            *guard = None;
            return Err("assistant.helper.not_running".into());
        }
        r.stdin.write_all(line.as_bytes()).and_then(|_| r.stdin.write_all(b"\n")).and_then(|_| r.stdin.flush()).map_err(|_| "assistant.helper.write".to_string())
    }

    pub fn running(&self) -> bool {
        let mut guard = self.running.lock().unwrap();
        let alive = match guard.as_mut() {
            Some(r) => matches!(r.child.try_wait(), Ok(None)),
            None => false,
        };
        if !alive {
            *guard = None;
        }
        alive
    }

    /// End the helper: say bye, close its stdin, give it a moment, then kill it.
    pub fn stop(&self) {
        let Some(mut r) = self.running.lock().unwrap().take() else { return };
        let _ = r.stdin.write_all(b"{\"type\": \"bye\"}\n").and_then(|_| r.stdin.flush());
        drop(r.stdin);
        let until = Instant::now() + Duration::from_millis(1000);
        while Instant::now() < until {
            if let Ok(Some(_)) = r.child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(40));
        }
        let _ = r.child.kill();
        let _ = r.child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_local_address_is_this_computer_only() {
        for good in ["http://127.0.0.1:11434", "http://localhost:11434", "http://[::1]:11434", "http://127.0.0.1", "http://localhost:11434/"] {
            assert!(local_endpoint_ok(good), "{good}");
        }
        for bad in [
            "https://127.0.0.1:11434",
            "http://127.0.0.1.example.com:11434",
            "http://localhost.example.com",
            "http://127.0.0.1:11434/api",
            "http://127.0.0.1:0",
            "http://127.0.0.1:99999",
            "http://127.0.0.1:11434@example.com",
            "http://192.168.1.4:11434",
            "http://example.com",
            "127.0.0.1:11434",
            "",
        ] {
            assert!(!local_endpoint_ok(bad), "{bad}");
        }
    }

    #[test]
    fn a_path_is_one_of_three_words() {
        assert_eq!(path_of("claude", false), Ok(Path::Claude));
        assert_eq!(path_of("local", false), Ok(Path::Local));
        assert!(path_of("perfect", false).is_err());
        assert_eq!(path_of("perfect", true), Ok(Path::Stub("perfect".into())));
        assert!(path_of("openai", true).is_err());
        assert!(path_of("", true).is_err());
    }

    #[test]
    fn a_model_name_is_plain() {
        assert!(model_ok("claude-opus-5-5"));
        assert!(model_ok("qwen2.5:7b"));
        assert!(!model_ok(""));
        assert!(!model_ok("a b"));
        assert!(!model_ok("x; rm"));
        assert!(!model_ok(&"a".repeat(81)));
    }

    #[test]
    fn a_key_with_a_space_inside_is_refused_before_the_store() {
        assert_eq!(key_set("Multiphysics/selftest/never-written", "two words"), Err("key.shape".into()));
        assert_eq!(key_set("Multiphysics/selftest/never-written", "  \n"), Err("key.empty".into()));
    }
}
