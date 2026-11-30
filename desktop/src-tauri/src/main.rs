// The desktop app: a window around the Python server (webapp/server.py), which ships
// inside the app as a resource folder built by build_sidecar.py.
//
// On start we open a "Starting…" window, run the server on a free port with its data in
// the app data folder, read the address it prints, and point the window at it. The
// server stops when its stdin closes, so it goes away with the app even after a crash.
//
// Once the page is up we ask GitHub Releases for a newer version (latest.json, see
// make_latest_json.py). If there is one, the user can install it from a dialog; updates
// are checked against the public key in tauri.conf.json before anything is installed.

// No console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_updater::UpdaterExt;

struct Server(Mutex<Option<Child>>);

fn server_exe(app: &AppHandle) -> tauri::Result<PathBuf> {
    let name = if cfg!(windows) { "docx2moodle-server.exe" } else { "docx2moodle-server" };
    Ok(app.path().resource_dir()?.join("server").join(name))
}

fn start_server(app: &AppHandle) -> Result<(Child, Url), String> {
    let exe = server_exe(app).map_err(|e| e.to_string())?;
    let data = app.path().app_data_dir().map_err(|e| e.to_string())?;
    std::fs::create_dir_all(&data).map_err(|e| format!("cannot create {}: {e}", data.display()))?;

    let mut cmd = Command::new(&exe);
    cmd.args(["--desktop", "--port", "0", "--data"])
        .arg(&data)
        .arg("--app-version")
        .arg(app.package_info().version.to_string())
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = cmd.spawn().map_err(|e| format!("cannot run {}: {e}", exe.display()))?;

    // The server's first line is "Serving on http://127.0.0.1:PORT  (Ctrl+C to stop)".
    let stdout = child.stdout.take().expect("stdout is piped");
    let mut lines = BufReader::new(stdout).lines();
    let first = lines.next().and_then(Result::ok).unwrap_or_default();
    let url = first
        .split_whitespace()
        .find(|w| w.starts_with("http://"))
        .and_then(|w| Url::parse(w).ok());
    // Keep reading, so the server never stalls on a full pipe.
    std::thread::spawn(move || lines.for_each(drop));
    match url {
        Some(url) => Ok((child, url)),
        None => {
            let _ = child.kill();
            Err("the converter stopped before it was ready".into())
        }
    }
}

fn stop_server(app: &AppHandle) {
    if let Some(mut child) = app.state::<Server>().0.lock().unwrap().take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

// Runs on a background thread, so it can wait on the network and on the dialogs.
fn offer_update(app: &AppHandle, window: &WebviewWindow) {
    use tauri::async_runtime::block_on;

    // No network, GitHub down, no release yet: try again on the next start.
    let update = match app.updater().map(|u| block_on(u.check())) {
        Ok(Ok(Some(update))) => update,
        Ok(Ok(None)) => return,
        Ok(Err(e)) | Err(e) => {
            eprintln!("update check failed: {e}");
            return;
        }
    };
    let accepted = app
        .dialog()
        .message(format!(
            "docx2moodle {} is available. You have {}.\n\n\
             Your conversions are kept. The app restarts when the update is installed.",
            update.version, update.current_version
        ))
        .title("Update available")
        .parent(window)
        .buttons(MessageDialogButtons::OkCancelCustom("Update now".into(), "Later".into()))
        .blocking_show();
    if !accepted {
        return;
    }

    let note = format!("Downloading docx2moodle {}… The app restarts when it is ready.", update.version);
    let _ = window.eval(&format!("desktopToast({}, 'info', 600000)", js_string(&note)));
    let installed = block_on(update.download(|_, _| {}, || {})).and_then(|bytes| {
        // The installer replaces the server's files, so stop it first. On Windows,
        // install() hands over to the installer and never returns.
        stop_server(app);
        update.install(bytes)
    });
    match installed {
        Ok(()) => app.restart(),
        Err(e) => {
            app.dialog()
                .message(format!(
                    "The update could not be installed: {e}\n\n\
                     Restart docx2moodle to try again, or download the new version from \
                     https://github.com/junanda/docx2moodle/releases"
                ))
                .title("Update failed")
                .kind(MessageDialogKind::Error)
                .parent(window)
                .blocking_show();
            // The server was stopped for the installer; a restart brings it back.
            app.restart();
        }
    }
}

fn show_error(window: &WebviewWindow, message: &str) {
    // Give the loading page a moment to exist before calling into it.
    std::thread::sleep(Duration::from_millis(400));
    let text = format!("Could not start: {message}");
    let _ = window.eval(&format!("window.showError({})", js_string(&text)));
}

// A JavaScript string literal for any text.
fn js_string(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            c if (c as u32) < 0x20 || c == '\u{2028}' || c == '\u{2029}' => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_dialog::init())
        .manage(Server(Mutex::new(None)))
        .setup(|app| {
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("docx2moodle")
                .inner_size(1280.0, 860.0)
                .min_inner_size(900.0, 600.0)
                // Let the page receive dropped .docx files itself, as in a browser.
                .disable_drag_drop_handler()
                .build()?;
            let handle = app.handle().clone();
            std::thread::spawn(move || match start_server(&handle) {
                Ok((child, url)) => {
                    handle.state::<Server>().0.lock().unwrap().replace(child);
                    match window.navigate(url) {
                        Ok(()) => offer_update(&handle, &window),
                        Err(e) => show_error(&window, &e.to_string()),
                    }
                }
                Err(message) => show_error(&window, &message),
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while starting docx2moodle");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_server(handle);
        }
    });
}
