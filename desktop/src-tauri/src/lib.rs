use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};
use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Emitter, Manager, ResourceId, WindowEvent,
};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};
use tauri_plugin_updater::UpdaterExt;

/// 全局快捷键：读取剪贴板图片并上传
const SHORTCUT: &str = "CommandOrControl+Shift+U";
const EVENT_UPLOAD_CLIPBOARD: &str = "desktop://upload-clipboard";
const EVENT_CHECK_UPDATE: &str = "desktop://check-update";

/// 双更新源：国内优先 GitCode，海外优先 GitHub，按实际连通延迟自动选择
const UPDATE_ENDPOINTS: [(&str, &str); 2] = [
    (
        "gitcode",
        "https://gitcode.com/Cosolar/minipic/releases/download/updates/latest.json",
    ),
    (
        "github",
        "https://github.com/cosolar/minipic/releases/latest/download/latest.json",
    ),
];
const UPDATE_PROBE_TIMEOUT: Duration = Duration::from_secs(6);

#[derive(serde::Serialize)]
#[serde(rename_all = "camelCase")]
struct UpdateMetadata {
    rid: ResourceId,
    current_version: String,
    version: String,
    date: Option<String>,
    body: Option<String>,
    raw_json: serde_json::Value,
}

/// 并发探测 GitCode / GitHub 更新源，选择响应最快且有新版本的源
#[tauri::command]
async fn check_update(
    app: AppHandle,
    webview: tauri::Webview,
) -> Result<Option<UpdateMetadata>, String> {
    let mut handles = Vec::new();
    for (source, endpoint) in UPDATE_ENDPOINTS {
        let url: tauri::Url = endpoint
            .parse()
            .map_err(|e| format!("无效的更新地址：{e}"))?;
        let updater = app
            .updater_builder()
            .endpoints(vec![url])
            .map_err(|e| e.to_string())?
            .timeout(UPDATE_PROBE_TIMEOUT)
            .build()
            .map_err(|e| e.to_string())?;
        handles.push(tauri::async_runtime::spawn(async move {
            let started = Instant::now();
            let result = updater.check().await;
            (source, started.elapsed(), result)
        }));
    }

    let mut best: Option<(Duration, tauri_plugin_updater::Update)> = None;
    let mut reachable = false;
    let mut last_error: Option<String> = None;
    for handle in handles {
        match handle.await {
            Ok((_source, elapsed, Ok(result))) => {
                reachable = true;
                if let Some(update) = result {
                    if best
                        .as_ref()
                        .map_or(true, |(best_elapsed, _)| elapsed < *best_elapsed)
                    {
                        best = Some((elapsed, update));
                    }
                }
            }
            Ok((_source, _elapsed, Err(err))) => last_error = Some(err.to_string()),
            Err(err) => last_error = Some(err.to_string()),
        }
    }

    if let Some((_elapsed, update)) = best {
        let current_version = update.current_version.clone();
        let version = update.version.clone();
        let body = update.body.clone();
        let date = update
            .raw_json
            .get("pub_date")
            .and_then(|v| v.as_str())
            .map(ToOwned::to_owned);
        let raw_json = update.raw_json.clone();
        let rid = webview.resources_table().add(update);
        return Ok(Some(UpdateMetadata {
            rid,
            current_version,
            version,
            date,
            body,
            raw_json,
        }));
    }

    if reachable {
        Ok(None)
    } else {
        Err(last_error.unwrap_or_else(|| "检查更新失败".to_string()))
    }
}

struct AppState {
    quitting: AtomicBool,
}

fn show_main(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn emit_event(app: &AppHandle, event: &str) {
    show_main(app);
    let _ = app.emit(event, ());
}

pub fn run() {
    tauri::Builder::default()
        .manage(AppState {
            quitting: AtomicBool::new(false),
        })
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            show_main(app);
        }))
        .plugin(tauri_plugin_clipboard_manager::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, _shortcut, event| {
                    if event.state() == ShortcutState::Pressed {
                        emit_event(app, EVENT_UPLOAD_CLIPBOARD);
                    }
                })
                .build(),
        )
        .setup(|app| {
            let handle = app.handle();
            let show_item = MenuItem::with_id(handle, "show", "显示主窗口", true, None::<&str>)?;
            let upload_item = MenuItem::with_id(
                handle,
                "upload-clipboard",
                "上传剪贴板图片 (Ctrl+Shift+U)",
                true,
                None::<&str>,
            )?;
            let update_item =
                MenuItem::with_id(handle, "check-update", "检查更新", true, None::<&str>)?;
            let quit_item =
                MenuItem::with_id(handle, "quit", "退出 MiniPic", true, None::<&str>)?;
            let menu = Menu::with_items(
                handle,
                &[
                    &show_item,
                    &upload_item,
                    &PredefinedMenuItem::separator(handle)?,
                    &update_item,
                    &PredefinedMenuItem::separator(handle)?,
                    &quit_item,
                ],
            )?;

            let mut tray_builder = TrayIconBuilder::with_id("main-tray")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => show_main(app),
                    "upload-clipboard" => emit_event(app, EVENT_UPLOAD_CLIPBOARD),
                    "check-update" => emit_event(app, EVENT_CHECK_UPDATE),
                    "quit" => {
                        app.state::<AppState>()
                            .quitting
                            .store(true, Ordering::SeqCst);
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        show_main(tray.app_handle());
                    }
                });
            if let Some(icon) = app.default_window_icon() {
                tray_builder = tray_builder.icon(icon.clone());
            }
            tray_builder.build(app)?;

            if let Err(err) = app.global_shortcut().register(SHORTCUT) {
                eprintln!("failed to register global shortcut {SHORTCUT}: {err}");
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![check_update])
        .on_window_event(|window, event| {
            match event {
                // 关闭窗口时隐藏到托盘，保持后台常驻
                WindowEvent::CloseRequested { api, .. } => {
                    let state = window.state::<AppState>();
                    if !state.quitting.load(Ordering::SeqCst) {
                        api.prevent_close();
                        let _ = window.hide();
                    }
                }
                // 最小化时同样隐藏到托盘
                WindowEvent::Resized(_) => {
                    if window.is_minimized().unwrap_or(false) {
                        let _ = window.hide();
                    }
                }
                _ => {}
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running MiniPic desktop application");
}
