// No console window of its own, in debug builds too: a console that comes with
// the window takes the app down with it when it is closed. --smoke and --shot
// write to the caller's console (attach_console).
#![windows_subsystem = "windows"]

mod bridge;
mod helper;
mod shot;

use bridge::{Bridge, Config};
use helper::Helper;
use serde_json::Value;
use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;
use tauri::{Emitter, Manager, RunEvent};

/// One JSON-RPC call to the service; the response object is returned as is.
#[tauri::command]
async fn rpc(method: String, params: Value, bridge: tauri::State<'_, Arc<Bridge>>) -> Result<Value, String> {
    let b = bridge.inner().clone();
    tauri::async_runtime::spawn_blocking(move || b.call(&method, params, Duration::from_secs(120)))
        .await
        .map_err(|e| e.to_string())?
}

/// The drafts folder: the config's "drafts", $MULTIPHYSICS_DRAFTS, else the person's Documents folder
/// (wherever Windows keeps it: it may be OneDrive and need not be called "Documents") /Multiphysics/studies.
#[tauri::command]
fn drafts_dir(app: tauri::AppHandle, cfg: tauri::State<'_, Config>, plan: tauri::State<'_, Option<shot::ShotPlan>>) -> Result<String, String> {
    // a shot or a walk is a test: its study never goes into the person's own folder
    if let Some(p) = plan.inner() {
        let base = std::path::PathBuf::from(&p.path);
        let dir = if p.mode == "walk" { base.join("drafts") } else { std::env::temp_dir().join("multiphysics-shot-drafts") };
        return Ok(dir.display().to_string());
    }
    if let Some(d) = &cfg.drafts {
        return Ok(d.display().to_string());
    }
    let docs = app.path().document_dir().map_err(|e| e.to_string())?;
    Ok(docs.join("Multiphysics").join("studies").display().to_string())
}

/// What the page should do for --shot / --shot-walk (null: nothing).
#[tauri::command]
fn shot_plan(plan: tauri::State<'_, Option<shot::ShotPlan>>) -> Option<shot::ShotPlan> {
    plan.inner().clone()
}

/// Capture this window (client area, WebView2 content included) to a PNG.
#[tauri::command]
fn shot_capture(path: String, window: tauri::WebviewWindow, plan: tauri::State<'_, Option<shot::ShotPlan>>) -> Result<String, String> {
    // only a shot or a walk the shell was started for may write a picture, and only into its own folder
    let Some(p) = plan.inner() else { return Err("shot.not_a_test".into()) };
    if !PathBuf::from(&path).starts_with(PathBuf::from(&p.path)) {
        return Err("shot.outside_folder".into());
    }
    let hwnd = window.hwnd().map_err(|e| e.to_string())?;
    let (w, h) = shot::capture_window(hwnd.0 as isize, &PathBuf::from(&path))?;
    let line = format!("shot {path} ({w} x {h})");
    println!("{line}");
    Ok(line)
}

/// The page is done with its shots: exit (code 0, or 1 when it says it failed).
#[tauri::command]
fn shot_done(ok: bool, note: Option<String>, app: tauri::AppHandle, plan: tauri::State<'_, Option<shot::ShotPlan>>) {
    if plan.inner().is_none() {
        return; // the person's own window is never closed by the page
    }
    if let Some(n) = note {
        println!("{n}");
    }
    println!("{}", if ok { "SHOT OK" } else { "SHOT FAILED" });
    app.exit(if ok { 0 } else { 1 });
}

/// Whether a key for the hosted path is stored. The key itself is never returned by any command.
#[tauri::command]
fn assistant_key_status(plan: tauri::State<'_, Option<shot::ShotPlan>>) -> bool {
    // a shot or a walk is a test: it never looks at, writes or removes the person's key
    plan.inner().is_none() && helper::key_present(helper::KEY_TARGET)
}

/// Store the key the person typed (Windows Credential Manager). Nothing else keeps it.
#[tauri::command]
fn assistant_key_set(key: String, plan: tauri::State<'_, Option<shot::ShotPlan>>) -> Result<(), String> {
    if plan.inner().is_some() {
        return Err("assistant.test.no_key".into());
    }
    helper::key_set(helper::KEY_TARGET, &key)
}

/// Remove the stored key.
#[tauri::command]
fn assistant_key_clear(plan: tauri::State<'_, Option<shot::ShotPlan>>) -> bool {
    plan.inner().is_none() && helper::key_clear(helper::KEY_TARGET)
}

/// Start the helper for the path the person picked: "claude" (needs the stored key) or "local"
/// (a model server on this computer; `endpoint` is checked to be this computer). Its lines come
/// back as `assistant-line` events; `assistant-ended` when it is gone.
#[tauri::command]
fn assistant_start(
    path: String,
    model: Option<String>,
    endpoint: Option<String>,
    app: tauri::AppHandle,
    cfg: tauri::State<'_, Config>,
    plan: tauri::State<'_, Option<shot::ShotPlan>>,
    helper: tauri::State<'_, Arc<Helper>>,
) -> Result<(), String> {
    let testing = plan.inner().is_some();
    let stubs = testing || std::env::var("MULTIPHYSICS_ASSISTANT_STUBS").map(|v| v == "1").unwrap_or(false);
    let path = helper::path_of(&path, stubs)?;
    // a test never calls a model: only a scripted stand-in is started under a shot or a walk
    if testing && !matches!(path, helper::Path::Stub(_)) {
        return Err("assistant.test.no_model".into());
    }
    let log = match plan.inner() {
        Some(p) => Some(PathBuf::from(&p.path).join("assistant_helper.log")),
        None => app.path().app_local_data_dir().ok().map(|d| d.join("assistant").join("helper.log")),
    };
    helper.start(helper::Start {
        python: cfg.helper_python.clone().unwrap_or_else(|| cfg.python.clone()),
        python_args: cfg.args.clone(),
        script: cfg.helper.clone(),
        path,
        model,
        endpoint,
        log,
        stub_set: std::env::var("MULTIPHYSICS_ASSISTANT_SET").ok().filter(|s| !s.is_empty()).map(PathBuf::from),
    })
}

/// One line (a JSON object of the wire) from the page to the helper.
#[tauri::command]
fn assistant_send(line: String, helper: tauri::State<'_, Arc<Helper>>) -> Result<(), String> {
    helper.send(&line)
}

#[tauri::command]
fn assistant_running(helper: tauri::State<'_, Arc<Helper>>) -> bool {
    helper.running()
}

#[tauri::command]
fn assistant_stop(helper: tauri::State<'_, Arc<Helper>>) {
    helper.stop();
}

#[cfg(windows)]
fn attach_console() {
    // a release build has no console of its own: write to the caller's
    extern "system" {
        fn AttachConsole(pid: u32) -> i32;
    }
    unsafe {
        AttachConsole(0xFFFF_FFFF);
    }
}
#[cfg(not(windows))]
fn attach_console() {}

/// `multiphysics --smoke`: no window. Start the service through the bridge,
/// call service.hello and flow.get, print them, exit 0 when both answer.
fn smoke() -> i32 {
    attach_console();
    let (cfg, file) = Config::load();
    println!("config: {}", file.map(|p| p.display().to_string()).unwrap_or_else(|| "defaults".into()));
    println!("service: {} {} {}", cfg.python, cfg.args.join(" "), cfg.service.display());
    let b = Bridge::new(cfg, |line| eprintln!("  {line}"), || eprintln!("  (service restarted)"));
    let t = Duration::from_secs(60);
    let hello = b.call("service.hello", Value::Null, t);
    let flow = b.call("flow.get", Value::Null, t);
    b.shutdown();
    let mut ok = true;
    match &hello {
        Ok(v) if v.get("result").and_then(|r| r.get("protocol")).and_then(Value::as_str) == Some("mpservice/1") => {
            println!("service.hello: {}", v["result"]);
        }
        other => {
            ok = false;
            println!("service.hello FAILED: {other:?}");
        }
    }
    match &flow {
        Ok(v) if v.get("result").and_then(|r| r.get("cards")).and_then(Value::as_array).is_some() => {
            let r = &v["result"];
            let ids: Vec<&str> = r["cards"].as_array().unwrap().iter().filter_map(|c| c["id"].as_str()).collect();
            println!("flow.get: current={} cards={} [{}]", r["current"], ids.len(), ids.join(", "));
        }
        other => {
            ok = false;
            println!("flow.get FAILED: {other:?}");
        }
    }
    println!("{}", if ok { "SMOKE OK" } else { "SMOKE FAILED" });
    if ok {
        0
    } else {
        1
    }
}

fn main() {
    if std::env::args().any(|a| a == "--smoke") {
        std::process::exit(smoke());
    }
    if std::env::args().any(|a| a == "--cred-selftest") {
        attach_console();
        let ok = helper::selftest();
        println!("{}", if ok { "CRED OK" } else { "CRED FAILED" });
        std::process::exit(if ok { 0 } else { 1 });
    }
    let plan = shot::plan_from_args();
    if plan.is_some() {
        attach_console();
    }

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(move |app| {
            let (cfg, _) = Config::load();
            let h1 = app.handle().clone();
            let h2 = app.handle().clone();
            let bridge = Arc::new(Bridge::new(
                cfg.clone(),
                move |line| {
                    let _ = h1.emit("service-log", line);
                },
                move || {
                    let _ = h2.emit("service-restarted", ());
                },
            ));
            app.manage(bridge);
            app.manage(cfg);
            let h3 = app.handle().clone();
            let h4 = app.handle().clone();
            app.manage(Arc::new(Helper::new(
                move |line| {
                    let _ = h3.emit("assistant-line", line);
                },
                move || {
                    let _ = h4.emit("assistant-ended", ());
                },
            )));
            if let Some(p) = &plan {
                println!("shot plan: {} -> {}", p.mode, p.path);
                // a page that never finishes must not leave the window open; the walk goes
                // through the whole flow and a run (about two minutes), so it gets longer
                let h = app.handle().clone();
                let limit = if p.mode == "walk" { 420 } else { 180 };
                std::thread::spawn(move || {
                    std::thread::sleep(Duration::from_secs(limit));
                    println!("SHOT FAILED: no answer from the page within {limit} s");
                    h.exit(1);
                });
            }
            app.manage(plan.clone());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            rpc,
            drafts_dir,
            shot_plan,
            shot_capture,
            shot_done,
            assistant_key_status,
            assistant_key_set,
            assistant_key_clear,
            assistant_start,
            assistant_send,
            assistant_running,
            assistant_stop
        ])
        .build(tauri::generate_context!())
        .expect("error while building the Multiphysics shell");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(h) = handle.try_state::<Arc<Helper>>() {
                h.stop();
            }
            if let Some(b) = handle.try_state::<Arc<Bridge>>() {
                b.shutdown();
            }
        }
    });
}
