#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod geometry;
mod startup;
use serde_json::{json, Value};
use std::{
    io::{BufRead, BufReader, Write},
    os::windows::process::CommandExt,
    process::{ChildStdin, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex,
    },
    time::Duration,
};
use tauri::{
    menu::MenuBuilder,
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Emitter, Manager,
};
type Engine = Mutex<Option<ChildStdin>>;
const TRAY_ID: &str = "vesper";

#[derive(Clone, Default, PartialEq)]
struct TrayStatus {
    language: String,
    can_listen: bool,
    listening: bool,
    capturing: bool,
    watching: bool,
    live: bool,
}

impl TrayStatus {
    fn receive(&mut self, event: &Value) {
        match event["event"].as_str() {
            Some("config") => {
                self.language = event["cfg"]["language"]
                    .as_str()
                    .unwrap_or("zh-CN")
                    .to_owned();
                self.can_listen = matches!(event["cfg"]["mode"].as_str(), Some("free" | "wake"));
                self.listening = event["listening"].as_bool().unwrap_or(false);
                self.live = event["realtime"]["active"].as_bool().unwrap_or(false);
                self.watching = event["watch"]
                    .as_str()
                    .is_some_and(|title| !title.is_empty());
            }
            Some("mic") => self.listening = event["on"].as_bool().unwrap_or(false),
            Some("capture") => self.capturing = event["on"].as_bool().unwrap_or(false),
            Some("realtime") => self.live = event["active"].as_bool().unwrap_or(false),
            Some("watch") => {
                self.watching = event["title"]
                    .as_str()
                    .is_some_and(|title| !title.is_empty())
            }
            _ => {}
        }
    }

    fn listen_label(&self) -> &'static str {
        match (self.language.as_str(), self.listening) {
            ("en", true) => "Pause listening",
            ("en", false) => "Start listening",
            ("zh-TW", true) => "暫停聆聽",
            ("zh-TW", false) => "開始聆聽",
            (_, true) => "暂停聆听",
            (_, false) => "开始聆听",
        }
    }

    fn tooltip(&self) -> String {
        let (recording, listening, idle, sharing) = match self.language.as_str() {
            "en" => ("Mic active", "Listening", "Standby", "Screen sharing"),
            "zh-TW" => ("麥克風收音中", "正在聆聽", "待命", "正在分享畫面"),
            _ => ("麦克风收音中", "正在聆听", "待命", "正在共享屏幕"),
        };
        let state = if self.capturing {
            recording
        } else if self.listening {
            listening
        } else {
            idle
        };
        if self.watching || self.live {
            format!("Vesper · {state} · {sharing}")
        } else {
            format!("Vesper · {state}")
        }
    }

    fn publish(&self, app: &tauri::AppHandle, menu: &tauri::menu::Menu<tauri::Wry>) {
        let status = self.clone();
        let handle = app.clone();
        let menu = menu.clone();
        let _ = app.run_on_main_thread(move || {
            if let Some(entry) = menu
                .get("listen")
                .as_ref()
                .and_then(|item| item.as_menuitem())
            {
                let _ = entry.set_text(status.listen_label());
                let _ = entry.set_enabled(status.can_listen);
            }
            if let Some(tray) = handle.tray_by_id(TRAY_ID) {
                let _ = tray.set_tooltip(Some(status.tooltip()));
            }
            *handle.state::<Mutex<TrayStatus>>().lock().unwrap() = status;
        });
    }
}

// Startup waits for the profile before revealing the bar.
#[derive(Default)]
pub struct BarPreference(AtomicBool);

impl BarPreference {
    pub fn enabled(&self) -> bool {
        self.0.load(Ordering::Acquire)
    }

    fn update(&self, enabled: bool) {
        self.0.store(enabled, Ordering::Release);
    }
}

fn tray_labels(language: &str, enabled: bool) -> [&'static str; 4] {
    match language {
        "en" => [
            "Open Vesper",
            if enabled {
                "Hide floating bar"
            } else {
                "Show floating bar"
            },
            "Stop now",
            "Quit",
        ],
        "zh-TW" => [
            "開啟 Vesper",
            if enabled {
                "隱藏懸浮窗"
            } else {
                "顯示懸浮窗"
            },
            "立即停止",
            "結束",
        ],
        _ => [
            "打开 Vesper",
            if enabled {
                "隐藏悬浮窗"
            } else {
                "显示悬浮窗"
            },
            "立即停止",
            "退出",
        ],
    }
}

fn update_bar(
    app: &tauri::AppHandle,
    menu: &tauri::menu::Menu<tauri::Wry>,
    language: &str,
    enabled: bool,
) {
    let handle = app.clone();
    let menu = menu.clone();
    let labels = tray_labels(language, enabled);
    let _ = app.run_on_main_thread(move || {
        handle.state::<BarPreference>().update(enabled);
        for (id, label) in ["open", "bar", "stop", "quit"].into_iter().zip(labels) {
            if let Some(entry) = menu.get(id).as_ref().and_then(|item| item.as_menuitem()) {
                let _ = entry.set_text(label);
                if id == "bar" {
                    let _ = entry.set_enabled(true);
                }
            }
        }
        if enabled {
            let _ = geometry::reveal_bar(handle);
        } else if let Some(window) = handle.get_webview_window("bar") {
            let _ = window.hide();
        }
    });
}
// The first main-window render is already themed when this flag is consumed.
// A quiet startup and later webview reloads must never steal focus.
struct ShowOnStartup(AtomicBool);

fn show(app: &tauri::AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}
#[tauri::command]
fn send(app: tauri::AppHandle, msg: Value) -> Result<(), String> {
    if msg["op"] == "main_ready" {
        if app.state::<ShowOnStartup>().0.swap(false, Ordering::AcqRel) {
            show(&app);
        }
        return Ok(());
    }
    if msg["op"] == "show" {
        show(&app);
        return Ok(());
    }
    if msg["op"] == "quit" {
        app.exit(0);
        return Ok(());
    }
    let engine = app.state::<Engine>();
    let mut guard = engine.lock().unwrap();
    let input = guard.as_mut().ok_or("正在启动语音服务")?;
    writeln!(input, "{}", msg).map_err(|e| e.to_string())
}
fn serve(app: tauri::AppHandle, menu: tauri::menu::Menu<tauri::Wry>) {
    let dir = std::env::current_exe()
        .unwrap()
        .parent()
        .unwrap()
        .to_owned();
    let mut failures = 0;
    while failures < 4 {
        let mut cmd = Command::new(dir.join("runtime/VesperEngine.exe"));
        if cfg!(debug_assertions) && !dir.join("runtime/VesperEngine.exe").exists() {
            let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
                .parent()
                .unwrap();
            cmd = Command::new(root.join(".venv/Scripts/python.exe"));
            cmd.arg(root.join("engine/main.py"));
        }
        let start = std::time::Instant::now();
        if let Ok(mut child) = cmd
            .env("PYTHONUTF8", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .creation_flags(0x08000000)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
        {
            *app.state::<Engine>().lock().unwrap() = child.stdin.take();
            let mut relocating = false;
            let mut tray = TrayStatus::default();
            let mut restore_main_after_capture = false;
            for line in BufReader::new(child.stdout.take().unwrap())
                .lines()
                .map_while(Result::ok)
            {
                if let Ok(v) = serde_json::from_str::<Value>(&line) {
                    if v["event"] == "relocated" {
                        relocating = true;
                    }
                    let prior_tray = tray.clone();
                    tray.receive(&v);
                    if prior_tray != tray {
                        tray.publish(&app, &menu);
                    }
                    if v["event"] == "config" {
                        update_bar(
                            &app,
                            &menu,
                            &tray.language,
                            v["cfg"]["barEnabled"].as_bool().unwrap_or(true),
                        );
                    }
                    if v["event"] == "bar_visibility" {
                        if let Some(enabled) = v["on"].as_bool() {
                            update_bar(&app, &menu, &tray.language, enabled);
                        }
                    }
                    if v["event"] == "hide_for_capture" && !restore_main_after_capture {
                        if let Some(window) = app.get_webview_window("main") {
                            restore_main_after_capture = window.is_visible().unwrap_or(false)
                                && !window.is_minimized().unwrap_or(false)
                                && window.hide().is_ok();
                        }
                    }
                    if v["event"] == "restore_after_capture"
                        && std::mem::take(&mut restore_main_after_capture)
                    {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                        }
                    }
                    if v["event"] == "storage_error" {
                        let _ = child.wait();
                        *app.state::<Engine>().lock().unwrap() = None;
                        std::thread::sleep(Duration::from_secs(2));
                        let _ = app.emit("engine", json!({"event":"error","text":v["text"]}));
                        return;
                    }
                    if (v["event"] == "approval" || v["event"] == "reminder_due")
                        && !geometry::bar_reachable(&app)
                    {
                        show(&app)
                    }
                    if v["event"] == "focusBar" {
                        let handle = app.clone();
                        let _ = app.run_on_main_thread(move || {
                            if handle.state::<BarPreference>().enabled() {
                                if let Some(w) = handle.get_webview_window("bar") {
                                    let _ = w.show();
                                    let _ = w.set_focus();
                                }
                            }
                        });
                    }
                    let _ = app.emit("engine", v);
                }
            }
            *app.state::<Engine>().lock().unwrap() = None;
            TrayStatus {
                language: tray.language,
                ..TrayStatus::default()
            }
            .publish(&app, &menu);
            if restore_main_after_capture {
                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.show();
                }
            }
            let _ = child.kill();
            let _ = child.wait();
            if relocating {
                continue;
            }
        }
        let _ = app.emit(
            "engine",
            json!({"event":"error","text":"语音服务中断，正在重连"}),
        );
        if start.elapsed().as_secs() > 60 {
            failures = 0
        }
        failures += 1;
        std::thread::sleep(Duration::from_secs(2));
    }
    let _ = app.emit(
        "engine",
        json!({"event":"error","text":"服务反复退出，请检查安装文件并重新启动"}),
    );
}
fn main() {
    let initial = startup::load();
    let visible = !std::env::args().any(|x| x == "--quiet");
    tauri::Builder::default()
        .append_invoke_initialization_script(format!(";window.__VESPER_APPEARANCE__ = {initial};"))
        .manage(ShowOnStartup(AtomicBool::new(visible)))
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .manage(Engine::default())
        .manage(BarPreference::default())
        .manage(Mutex::new(TrayStatus::default()))
        .invoke_handler(tauri::generate_handler![
            send,
            geometry::layout_bar,
            geometry::reveal_bar
        ])
        .setup(move |app| {
            startup::apply(app.handle(), &initial);
            let menu = MenuBuilder::new(app)
                .text("open", "打开 Vesper")
                .text("bar", "显示悬浮窗")
                .text("listen", "开始聆听")
                .text("stop", "立即停止")
                .separator()
                .text("quit", "退出")
                .build()?;
            for id in ["bar", "listen"] {
                if let Some(entry) = menu.get(id).as_ref().and_then(|item| item.as_menuitem()) {
                    entry.set_enabled(false)?;
                }
            }
            TrayIconBuilder::with_id(TRAY_ID)
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip(TrayStatus::default().tooltip())
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, e| match e.id.as_ref() {
                    "open" => show(app),
                    "bar" => {
                        let enabled = app.state::<BarPreference>().enabled();
                        let _ = send(app.clone(), json!({"op":"bar_visibility","on":!enabled}));
                    }
                    "listen" => {
                        let on = {
                            let state = app.state::<Mutex<TrayStatus>>();
                            let status = state.lock().unwrap();
                            status.can_listen.then_some(!status.listening)
                        };
                        if let Some(on) = on {
                            let _ = send(app.clone(), json!({"op":"listen","on":on}));
                        }
                    }
                    "stop" => {
                        let _ = send(app.clone(), json!({"op":"stop"}));
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, e| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = e
                    {
                        show(tray.app_handle())
                    }
                })
                .build(app)?;
            let handle = app.handle().clone();
            std::thread::spawn(move || serve(handle, menu));
            Ok(())
        })
        .on_window_event(|w, e| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = e {
                api.prevent_close();
                let _ = w.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("Vesper startup");
}

#[cfg(test)]
mod tray_tests {
    use super::*;

    #[test]
    fn listening_menu_and_tooltip_follow_engine() {
        let mut tray = TrayStatus::default();
        assert!(!tray.can_listen);
        tray.receive(
            &json!({"event":"config","cfg":{"language":"en","mode":"free"},
            "listening":true,"watch":"project"}),
        );
        assert!(tray.can_listen);
        assert_eq!(tray.listen_label(), "Pause listening");
        assert_eq!(tray.tooltip(), "Vesper · Listening · Screen sharing");

        tray.receive(&json!({"event":"capture","on":true}));
        assert_eq!(tray.tooltip(), "Vesper · Mic active · Screen sharing");
        tray.receive(&json!({"event":"mic","on":false}));
        tray.receive(&json!({"event":"capture","on":false}));
        tray.receive(&json!({"event":"watch","title":""}));
        assert_eq!(tray.listen_label(), "Start listening");
        assert_eq!(tray.tooltip(), "Vesper · Standby");

        tray.receive(&json!({"event":"config","cfg":{"mode":"push"}}));
        assert!(!tray.can_listen);
        assert_eq!(tray.tooltip(), "Vesper · 待命");
    }
}
