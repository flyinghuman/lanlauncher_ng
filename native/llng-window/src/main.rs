//! LANLauncherNG window (ADR-0006): shows the launcher UI in WebView2 on Windows.
//!
//! It is the Windows entry point: it starts the Python backend without a console
//! window (CREATE_NO_WINDOW; the backend's console children share that hidden
//! console) and shows the UI. Closing the window hides it to the notification area;
//! "Quit" in the tray menu or the page's own window.close() (after an update) stops the
//! backend and ends the program. When the backend ends on its own, the window closes.
//! Without the WebView2 runtime the backend is started the same way but opens the
//! browser app mode itself (no LLNG_WINDOW_PID), and this program exits.
//!
//! `--update` starts the update window instead (updater.rs, LLNG-418).
//!
//! Exit codes: 0 quit, 2 bad arguments, 3 WebView2 runtime missing (backend started
//! with the browser), 4 WebView2 failed to start, 5 another window was already open
//! (it was shown instead), 6 the backend could not be started.
//!
//! The program holds no user-facing text: the page sends the localized tray texts
//! (`chrome.webview.postMessage`), English placeholders stand in until then.

#![cfg_attr(windows, windows_subsystem = "windows")]

#[cfg(not(windows))]
fn main() {
    eprintln!("llng-window runs on Windows only");
    std::process::exit(2);
}

#[cfg(windows)]
mod updater;

#[cfg(windows)]
fn main() {
    // `--update ... -- <command>`: the update window (LLNG-418), not the launcher.
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) == Some("--elevated-run") {
        std::process::exit(updater::run_elevated(&args[1..]));
    }
    if args.first().map(String::as_str) == Some("--update") {
        match updater::parse(&args[1..]) {
            Ok(options) => std::process::exit(updater::run(options)),
            Err(_) => std::process::exit(2),
        }
    }
    std::process::exit(win::run());
}

#[cfg(windows)]
mod win {
    use std::cell::RefCell;
    use std::io::{Read, Write};
    use std::os::windows::process::CommandExt;
    use std::path::{Path, PathBuf};
    use std::process::{Child, Command, Stdio};
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::mpsc;
    use std::time::{Duration, Instant};

    use webview2_com::Microsoft::Web::WebView2::Win32::*;
    use webview2_com::{
        CoTaskMemPWSTR, CreateCoreWebView2ControllerCompletedHandler, CreateCoreWebView2EnvironmentCompletedHandler,
        NavigationCompletedEventHandler, NavigationStartingEventHandler, NewWindowRequestedEventHandler, PermissionRequestedEventHandler,
        ProcessFailedEventHandler, WebMessageReceivedEventHandler, WindowCloseRequestedEventHandler,
    };
    use windows::Win32::Foundation::*;
    use windows::Win32::Graphics::Gdi::UpdateWindow;
    use windows::Win32::System::Com::{COINIT_APARTMENTTHREADED, CoInitializeEx};
    use windows::Win32::System::LibraryLoader::GetModuleHandleW;
    use windows::Win32::System::Threading::{CREATE_NO_WINDOW, CreateMutexW, ReleaseMutex, WaitForSingleObject};
    use windows::Win32::UI::HiDpi::{
        DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext,
    };
    use windows::Win32::UI::Shell::*;
    use windows::Win32::UI::WindowsAndMessaging::*;
    use windows::core::{BOOL, HSTRING, Interface, PCWSTR, PWSTR, w};

    const CLASS_NAME: PCWSTR = w!("LANLauncherNG.Window");
    const MUTEX_NAME: PCWSTR = w!("Local\\LANLauncherNG.Window");
    const WM_TRAY: u32 = WM_APP + 1;
    /// Sent by the backend (or the parent watcher) to end the window cleanly.
    const WM_LLNG_QUIT: u32 = WM_APP + 3;
    const ID_OPEN: usize = 1001;
    const ID_QUIT: usize = 1002;
    /// Posted by the port watcher once the backend accepts connections.
    const WM_LLNG_READY: u32 = WM_APP + 4;
    /// Posted by a second start: the running instance shows itself (it owns the WebView2
    /// controller, which another process cannot make visible again).
    const WM_LLNG_SHOW: u32 = WM_APP + 5;
    const PORT_POLL: Duration = Duration::from_millis(250);
    /// Shown while the backend starts (or is gone), instead of WebView2's white
    /// "connection refused" page: the launcher's background and accent colours, no text.
    const LOADING_HTML: &str = concat!(
        "<!doctype html><html><head><meta charset='utf-8'><style>",
        "html,body{margin:0;height:100%;background:#04060c;overflow:hidden}",
        "body{display:flex;align-items:center;justify-content:center}",
        ".ring{width:56px;height:56px;border-radius:50%;border:3px solid rgba(34,230,255,.15);",
        "border-top-color:#22e6ff;border-right-color:#7c5cff;animation:spin 0.9s linear infinite;",
        "box-shadow:0 0 24px rgba(34,230,255,.25)}",
        "@keyframes spin{to{transform:rotate(360deg)}}",
        "</style></head><body><div class='ring'></div></body></html>"
    );
    /// The launcher's dark page background (hud.css --bg), shown instead of white
    /// until the page has painted.
    const BACKGROUND: COREWEBVIEW2_COLOR = COREWEBVIEW2_COLOR { A: 255, R: 0x04, G: 0x06, B: 0x0c };
    const TRAY_UID: u32 = 1;
    /// Set by "Quit" in the tray menu: the backend then installs a waiting update (LLNG-602). Any other end
    /// of this program (the page closed it, an installer asked it to) only stops the backend.
    static QUIT_BY_USER: AtomicBool = AtomicBool::new(false);
    /// Prefix of the page's message with the tray texts: "llng-window:texts\n<open>\n<quit>\n<hidden>".
    const TEXTS_MESSAGE: &str = "llng-window:texts";
    /// How long "Quit" waits for the backend to finish its shutdown before leaving it alone.
    const BACKEND_STOP_WAIT: Duration = Duration::from_secs(60);
    /// A second start waits this long for a quitting first instance to let go.
    const INSTANCE_WAIT_MS: u32 = 70_000;

    #[derive(Default)]
    struct Options {
        /// Set: show this page only, start no backend (development and tests).
        url: String,
        root: String,
        title: String,
        data_dir: String,
        icon: String,
        text_open: String,
        text_quit: String,
        text_hidden: String,
        port: u16,
        debug: bool,
        check: bool,
        browser: bool,
    }

    struct State {
        controller: Option<ICoreWebView2Controller>,
        options: Options,
        icon: HICON,
        hidden_notice_shown: bool,
        taskbar_created: u32,
    }

    thread_local! {
        static STATE: RefCell<Option<State>> = const { RefCell::new(None) };
    }

    fn parse_args() -> Result<Options, String> {
        let mut options = Options::default();
        let mut args = std::env::args().skip(1);
        while let Some(arg) = args.next() {
            let mut value = || args.next().ok_or_else(|| format!("missing value for {arg}"));
            match arg.as_str() {
                "--url" => options.url = value()?,
                "--title" => options.title = value()?,
                "--data-dir" => options.data_dir = value()?,
                "--icon" => options.icon = value()?,
                "--text-open" => options.text_open = value()?,
                "--text-quit" => options.text_quit = value()?,
                "--text-hidden" => options.text_hidden = value()?,
                "--root" => options.root = value()?,
                "--debug" => options.debug = true,
                "--check" => options.check = true,
                "--browser" => options.browser = true,
                other => return Err(format!("unknown argument {other}")),
            }
        }
        if options.title.is_empty() {
            options.title = "LANLauncherNG".into();
        }
        for (field, fallback) in [
            (&mut options.text_open, "Open"),
            (&mut options.text_quit, "Quit"),
        ] {
            if field.is_empty() {
                *field = fallback.into();
            }
        }
        let root = install_root(&options.root);
        options.port = configured_port(&root);
        if options.data_dir.is_empty() {
            options.data_dir = root.join("data").join("webview2").to_string_lossy().into_owned();
        }
        if options.icon.is_empty() {
            let candidates = [
                root.join("app").join("src").join("frontend").join("assets").join("icons").join("lanlauncherng.ico"),
                root.join("src").join("frontend").join("assets").join("icons").join("lanlauncherng.ico"),
            ];
            if let Some(icon) = candidates.iter().find(|path| path.is_file()) {
                options.icon = icon.to_string_lossy().into_owned();
            }
        }
        options.root = root.to_string_lossy().into_owned();
        Ok(options)
    }

    /// The install root: given, or three levels above the program
    /// (vendor/bin/windows-amd64), or the working directory.
    fn install_root(given: &str) -> PathBuf {
        if !given.is_empty() {
            return PathBuf::from(given);
        }
        if let Ok(exe) = std::env::current_exe() {
            if let Some(root) = exe.ancestors().nth(4) {
                if root.join("config").join("core.json").is_file() {
                    return root.to_path_buf();
                }
            }
        }
        std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
    }

    /// `bind_port` from config/core.json; the launcher's default otherwise.
    fn configured_port(root: &Path) -> u16 {
        let text = std::fs::read_to_string(root.join("config").join("core.json")).unwrap_or_default();
        text.find("\"bind_port\"")
            .and_then(|at| {
                let rest = &text[at + "\"bind_port\"".len()..];
                let rest = rest.trim_start().strip_prefix(':')?.trim_start();
                let digits: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
                digits.parse().ok()
            })
            .unwrap_or(18080)
    }

    fn home_url(options: &Options) -> String {
        if options.url.is_empty() { format!("http://127.0.0.1:{}/", options.port) } else { options.url.clone() }
    }

    /// Starts `python -m src.core.main` like run.bat did, but without a console window.
    fn start_backend(root: &Path, window_pid: Option<u32>) -> std::io::Result<Child> {
        let python = root.join("vendor").join("bin").join("windows-amd64").join("python").join("python.exe");
        let mut command = Command::new(python);
        command
            .args(["-m", "src.core.main", "--config", "config\\core.json"])
            .current_dir(root)
            .env("LLNG_LOG_LEVEL", "INFO")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW.0);
        match window_pid {
            Some(pid) => command.env("LLNG_WINDOW_PID", pid.to_string()),
            None => command.env_remove("LLNG_WINDOW_PID"),
        };
        command.spawn()
    }

    /// Asks the backend to shut down (the same request the page's stop path uses).
    fn request_backend_shutdown(port: u16) {
        let address = std::net::SocketAddr::from(([127, 0, 0, 1], port));
        if let Ok(mut stream) = std::net::TcpStream::connect_timeout(&address, Duration::from_secs(2)) {
            let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
            let reason = if QUIT_BY_USER.load(Ordering::Relaxed) { "?reason=tray_quit" } else { "" };
            let request = format!(
                "GET /app/shutdown{reason} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
            );
            if stream.write_all(request.as_bytes()).is_ok() {
                let mut answer = [0u8; 256];
                let _ = stream.read(&mut answer);
            }
        }
    }

    fn wait_for_backend(child: &mut Child, limit: Duration) {
        let started = Instant::now();
        while started.elapsed() < limit {
            match child.try_wait() {
                Ok(Some(_)) | Err(_) => return,
                Ok(None) => std::thread::sleep(Duration::from_millis(200)),
            }
        }
    }

    /// With panic=abort a panic leaves only an exit code; this keeps its message and place.
    fn install_panic_log(data_dir: &str) {
        let path = if data_dir.is_empty() {
            std::env::temp_dir().join("llng-window.log")
        } else {
            std::path::Path::new(data_dir).join("llng-window.log")
        };
        std::panic::set_hook(Box::new(move |info| {
            use std::io::Write;
            if let Some(parent) = path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            if let Ok(mut file) = std::fs::OpenOptions::new().create(true).append(true).open(&path) {
                let _ = writeln!(file, "panic: {info}");
            }
        }));
    }

    fn runtime_available() -> bool {
        let mut version = PWSTR::null();
        let found = unsafe { GetAvailableCoreWebView2BrowserVersionString(PCWSTR::null(), &mut version) };
        if found.is_err() || version.is_null() {
            return false;
        }
        // The loader returns a CoTaskMem string; wrapping it frees it.
        !CoTaskMemPWSTR::from(version).to_string().is_empty()
    }

    pub fn run() -> i32 {
        let options = match parse_args() {
            Ok(options) => options,
            Err(_) => return 2,
        };
        install_panic_log(&options.data_dir);
        if options.check {
            return if runtime_available() { 0 } else { 3 };
        }
        let root = PathBuf::from(&options.root);
        let with_backend = options.url.is_empty();
        unsafe {
            // One launcher per user session, owned by the running instance.
            let Ok(mutex) = CreateMutexW(None, true, MUTEX_NAME) else { return 4 };
            if GetLastError() == ERROR_ALREADY_EXISTS {
                if let Ok(existing) = FindWindowW(CLASS_NAME, PCWSTR::null()) {
                    // The foreground right of this fresh start passes to the running window.
                    let _ = AllowSetForegroundWindow(ASFW_ANY);
                    let _ = PostMessageW(Some(existing), WM_LLNG_SHOW, WPARAM(0), LPARAM(0));
                    return 5;
                }
                // No window: the other instance is quitting and waits for its backend.
                // Start afresh once it let go, so two backends never share the port.
                let _ = WaitForSingleObject(mutex, INSTANCE_WAIT_MS);
            }
            if options.browser || !runtime_available() {
                let started = with_backend && start_backend(&root, None).is_ok();
                let _ = ReleaseMutex(mutex);
                return if started || !with_backend { 3 } else { 6 };
            }
            let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            if CoInitializeEx(None, COINIT_APARTMENTTHREADED).is_err() {
                let _ = ReleaseMutex(mutex);
                return 4;
            }
            let mut backend = None;
            if with_backend {
                match start_backend(&root, Some(std::process::id())) {
                    Ok(child) => backend = Some(child),
                    Err(_) => {
                        let _ = ReleaseMutex(mutex);
                        return 6;
                    }
                }
            }
            let port = options.port;
            let code = match create_window(options) {
                Ok(hwnd) => {
                    if let Some(child) = backend.as_ref() {
                        watch_backend(hwnd, child.id());
                    }
                    message_loop()
                }
                Err(_) => 4,
            };
            if let Some(mut child) = backend {
                // The backend also ends when this process is gone (LLNG_WINDOW_PID);
                // asking it directly is faster, and waiting keeps a restart from
                // racing a backend that still holds the port.
                if matches!(child.try_wait(), Ok(None)) {
                    request_backend_shutdown(port);
                    wait_for_backend(&mut child, BACKEND_STOP_WAIT);
                }
            }
            let _ = ReleaseMutex(mutex);
            code
        }
    }

    unsafe fn create_window(options: Options) -> windows::core::Result<HWND> {
        unsafe {
            let instance: HINSTANCE = GetModuleHandleW(None)?.into();
            let icon = load_icon(&options.icon);
            let class = WNDCLASSW {
                lpfnWndProc: Some(window_proc),
                hInstance: instance,
                lpszClassName: CLASS_NAME,
                hIcon: icon,
                hCursor: LoadCursorW(None, IDC_ARROW)?,
                ..Default::default()
            };
            RegisterClassW(&class);
            let title = HSTRING::from(options.title.as_str());
            let hwnd = CreateWindowExW(
                WINDOW_EX_STYLE::default(),
                CLASS_NAME,
                &title,
                WS_OVERLAPPEDWINDOW,
                CW_USEDEFAULT,
                CW_USEDEFAULT,
                1280,
                800,
                None,
                None,
                Some(instance),
                None,
            )?;
            STATE.with(|state| {
                *state.borrow_mut() = Some(State {
                    controller: None,
                    options,
                    icon,
                    hidden_notice_shown: false,
                    taskbar_created: RegisterWindowMessageW(w!("TaskbarCreated")),
                })
            });
            // Dark title bar to match the launcher (Windows 10 20H1+; ignored elsewhere).
            let dark = BOOL(1);
            let _ = windows::Win32::Graphics::Dwm::DwmSetWindowAttribute(
                hwnd,
                windows::Win32::Graphics::Dwm::DWMWA_USE_IMMERSIVE_DARK_MODE,
                &dark as *const BOOL as *const _,
                std::mem::size_of::<BOOL>() as u32,
            );
            add_tray_icon(hwnd);
            let _ = ShowWindow(hwnd, SW_SHOWMAXIMIZED);
            let _ = UpdateWindow(hwnd);
            create_webview(hwnd)?;
            Ok(hwnd)
        }
    }

    fn load_icon(path: &str) -> HICON {
        unsafe {
            if !path.is_empty() {
                let path = HSTRING::from(path);
                if let Ok(handle) = LoadImageW(None, &path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE) {
                    return HICON(handle.0);
                }
            }
            LoadIconW(None, IDI_APPLICATION).unwrap_or_default()
        }
    }

    unsafe fn create_webview(hwnd: HWND) -> windows::core::Result<()> {
        let (data_dir, url, debug) = STATE.with(|state| {
            let state = state.borrow();
            let options = &state.as_ref().unwrap().options;
            (options.data_dir.clone(), home_url(options), options.debug)
        });
        let environment = {
            let (tx, rx) = mpsc::channel();
            let data_dir = HSTRING::from(data_dir.as_str());
            CreateCoreWebView2EnvironmentCompletedHandler::wait_for_async_operation(
                Box::new(move |handler| unsafe {
                    let folder = if data_dir.is_empty() { PCWSTR::null() } else { PCWSTR(data_dir.as_ptr()) };
                    CreateCoreWebView2EnvironmentWithOptions(PCWSTR::null(), folder, None, &handler)
                        .map_err(webview2_com::Error::WindowsError)
                }),
                Box::new(move |error, environment| {
                    error?;
                    let _ = tx.send(environment.ok_or_else(|| windows::core::Error::from(E_POINTER)));
                    Ok(())
                }),
            )
            .map_err(to_windows_error)?;
            rx.recv().map_err(|_| windows::core::Error::from(E_FAIL))??
        };
        let controller = {
            let (tx, rx) = mpsc::channel();
            CreateCoreWebView2ControllerCompletedHandler::wait_for_async_operation(
                Box::new(move |handler| unsafe {
                    environment
                        .CreateCoreWebView2Controller(hwnd, &handler)
                        .map_err(webview2_com::Error::WindowsError)
                }),
                Box::new(move |error, controller| {
                    error?;
                    let _ = tx.send(controller.ok_or_else(|| windows::core::Error::from(E_POINTER)));
                    Ok(())
                }),
            )
            .map_err(to_windows_error)?;
            rx.recv().map_err(|_| windows::core::Error::from(E_FAIL))??
        };
        unsafe {
            let webview = controller.CoreWebView2()?;
            let settings = webview.Settings()?;
            settings.SetAreDevToolsEnabled(debug)?;
            settings.SetAreDefaultContextMenusEnabled(debug)?;
            // The window only shows the launcher's own local pages and leaves other links to the
            // default browser, so no reputation lookup at Microsoft is needed (and its notice
            // duty under the runtime license, section 9a, does not arise). Older runtimes
            // without this setting keep their default.
            if let Ok(settings8) = settings.cast::<ICoreWebView2Settings8>() {
                let _ = settings8.SetIsReputationCheckingRequired(false);
            }
            settings.SetIsStatusBarEnabled(false)?;
            let origin = origin_of(&url);
            add_navigation_guard(&webview, origin.clone())?;
            add_new_window_handler(&webview)?;
            add_permission_handler(&webview)?;
            add_process_failed_handler(&webview)?;
            add_unreachable_handler(&webview, hwnd)?;
            add_message_handler(&webview)?;
            add_close_handler(&webview, hwnd)?;
            STATE.with(|state| state.borrow_mut().as_mut().unwrap().controller = Some(controller.clone()));
            resize(hwnd);
            if let Ok(controller2) = controller.cast::<ICoreWebView2Controller2>() {
                let _ = controller2.SetDefaultBackgroundColor(BACKGROUND);
            }
            controller.SetIsVisible(true)?;
            let port = STATE.with(|state| state.borrow().as_ref().unwrap().options.port);
            if url_port(&url) == Some(port) {
                show_loading(&webview);
                wait_for_port(hwnd, port);
            } else {
                webview.Navigate(&HSTRING::from(url.as_str()))?;
            }
        }
        Ok(())
    }

    fn url_port(url: &str) -> Option<u16> {
        let origin = origin_of(url);
        origin.rsplit(':').next()?.parse().ok()
    }

    fn show_loading(webview: &ICoreWebView2) {
        unsafe {
            let _ = webview.NavigateToString(&HSTRING::from(LOADING_HTML));
        }
    }

    /// Polls the backend's port off the UI thread; posts WM_LLNG_READY once it answers.
    /// At most one watcher at a time: each failed page load would start another.
    static WAITING: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

    /// True when the launcher answers HTTP, not merely accepts TCP: a backend that hangs
    /// still lets the kernel complete handshakes until its backlog is full.
    fn backend_answers(port: u16) -> bool {
        let address = std::net::SocketAddr::from(([127, 0, 0, 1], port));
        let Ok(mut stream) = std::net::TcpStream::connect_timeout(&address, Duration::from_millis(500)) else {
            return false;
        };
        let _ = stream.set_read_timeout(Some(Duration::from_secs(3)));
        let request = format!("GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n");
        if stream.write_all(request.as_bytes()).is_err() {
            return false;
        }
        let mut answer = [0u8; 16];
        matches!(stream.read(&mut answer), Ok(n) if n >= 12 && answer.starts_with(b"HTTP/1.") && &answer[9..12] == b"200")
    }

    /// Polls the backend off the UI thread; posts WM_LLNG_READY once it answers. The
    /// pause grows to 5 s, so a backend that never answers costs next to nothing.
    fn wait_for_port(hwnd: HWND, port: u16) {
        use std::sync::atomic::Ordering;
        if WAITING.swap(true, Ordering::SeqCst) {
            return;
        }
        let target = hwnd.0 as isize;
        std::thread::spawn(move || {
            let mut pause = PORT_POLL;
            loop {
                if backend_answers(port) {
                    WAITING.store(false, Ordering::SeqCst);
                    unsafe {
                        let _ = PostMessageW(Some(HWND(target as *mut _)), WM_LLNG_READY, WPARAM(0), LPARAM(0));
                    }
                    return;
                }
                if !unsafe { IsWindow(Some(HWND(target as *mut _))) }.as_bool() {
                    WAITING.store(false, Ordering::SeqCst);
                    return;
                }
                std::thread::sleep(pause);
                pause = (pause * 2).min(Duration::from_secs(5));
            }
        });
    }

    fn to_windows_error(error: webview2_com::Error) -> windows::core::Error {
        match error {
            webview2_com::Error::WindowsError(error) => error,
            _ => windows::core::Error::from(E_FAIL),
        }
    }

    /// "http://127.0.0.1:18080/" -> "http://127.0.0.1:18080", lowercased.
    fn origin_of(url: &str) -> String {
        let lower = url.to_ascii_lowercase();
        let after_scheme = lower.find("://").map(|i| i + 3).unwrap_or(0);
        let end = lower[after_scheme..].find('/').map(|i| after_scheme + i).unwrap_or(lower.len());
        lower[..end].to_string()
    }

    fn same_origin(uri: &str, origin: &str) -> bool {
        let lower = uri.to_ascii_lowercase();
        lower == origin || lower.starts_with(&format!("{origin}/")) || lower.starts_with(&format!("{origin}?"))
    }

    fn open_externally(uri: &str) {
        let lower = uri.to_ascii_lowercase();
        // Only hand web and mail links to the shell, never file: or custom schemes.
        if !(lower.starts_with("http://") || lower.starts_with("https://") || lower.starts_with("mailto:")) {
            return;
        }
        let uri = HSTRING::from(uri);
        unsafe {
            ShellExecuteW(None, w!("open"), &uri, PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL);
        }
    }

    unsafe fn add_navigation_guard(webview: &ICoreWebView2, origin: String) -> windows::core::Result<()> {
        let handler = NavigationStartingEventHandler::create(Box::new(move |_sender, args| {
            if let Some(args) = args {
                let mut uri = PWSTR::null();
                unsafe { args.Uri(&mut uri)? };
                let uri = CoTaskMemPWSTR::from(uri).to_string();
                if !same_origin(&uri, &origin) && !uri.starts_with("about:") && !uri.starts_with("data:") {
                    unsafe { args.SetCancel(true)? };
                    open_externally(&uri);
                }
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_NavigationStarting(&handler, &mut token) }
    }

    unsafe fn add_new_window_handler(webview: &ICoreWebView2) -> windows::core::Result<()> {
        // target=_blank and window.open: no second WebView window, the default browser instead.
        let handler = NewWindowRequestedEventHandler::create(Box::new(|_sender, args| {
            if let Some(args) = args {
                let mut uri = PWSTR::null();
                unsafe {
                    args.Uri(&mut uri)?;
                    args.SetHandled(true)?;
                }
                open_externally(&CoTaskMemPWSTR::from(uri).to_string());
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_NewWindowRequested(&handler, &mut token) }
    }

    unsafe fn add_permission_handler(webview: &ICoreWebView2) -> windows::core::Result<()> {
        // The page is the launcher's own: allow notifications and clipboard without a prompt.
        let handler = PermissionRequestedEventHandler::create(Box::new(|_sender, args| {
            if let Some(args) = args {
                let mut kind = COREWEBVIEW2_PERMISSION_KIND::default();
                unsafe { args.PermissionKind(&mut kind)? };
                if kind == COREWEBVIEW2_PERMISSION_KIND_NOTIFICATIONS || kind == COREWEBVIEW2_PERMISSION_KIND_CLIPBOARD_READ {
                    unsafe { args.SetState(COREWEBVIEW2_PERMISSION_STATE_ALLOW)? };
                }
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_PermissionRequested(&handler, &mut token) }
    }

    unsafe fn add_process_failed_handler(webview: &ICoreWebView2) -> windows::core::Result<()> {
        // A crashed page process is reloaded; a lost browser process cannot be recovered
        // in place, so the window ends with 4 and the backend falls back to the browser.
        let handler = ProcessFailedEventHandler::create(Box::new(|sender, args| {
            if let Some(args) = args {
                let mut kind = COREWEBVIEW2_PROCESS_FAILED_KIND::default();
                unsafe { args.ProcessFailedKind(&mut kind)? };
                if kind == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED {
                    std::process::exit(4);
                }
                if let Some(webview) = sender {
                    unsafe { webview.Reload()? };
                }
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_ProcessFailed(&handler, &mut token) }
    }

    /// The launcher stopped answering (restart, crash): back to the loading page until
    /// the port answers again, instead of WebView2's error page.
    unsafe fn add_unreachable_handler(webview: &ICoreWebView2, hwnd: HWND) -> windows::core::Result<()> {
        let target = hwnd.0 as isize;
        let handler = NavigationCompletedEventHandler::create(Box::new(move |sender, args| {
            if let (Some(webview), Some(args)) = (sender, args) {
                let mut success = BOOL(0);
                let mut status = COREWEBVIEW2_WEB_ERROR_STATUS::default();
                unsafe {
                    args.IsSuccess(&mut success)?;
                    args.WebErrorStatus(&mut status)?;
                }
                let unreachable = !success.as_bool()
                    && [
                        COREWEBVIEW2_WEB_ERROR_STATUS_CANNOT_CONNECT,
                        COREWEBVIEW2_WEB_ERROR_STATUS_CONNECTION_ABORTED,
                        COREWEBVIEW2_WEB_ERROR_STATUS_CONNECTION_RESET,
                        COREWEBVIEW2_WEB_ERROR_STATUS_DISCONNECTED,
                        COREWEBVIEW2_WEB_ERROR_STATUS_SERVER_UNREACHABLE,
                        COREWEBVIEW2_WEB_ERROR_STATUS_TIMEOUT,
                    ]
                    .contains(&status);
                if unreachable {
                    let port = STATE.with(|state| state.borrow().as_ref().map(|s| s.options.port).unwrap_or(0));
                    show_loading(&webview);
                    wait_for_port(HWND(target as *mut _), port);
                }
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_NavigationCompleted(&handler, &mut token) }
    }

    /// The page's tray texts in its current language (see TEXTS_MESSAGE).
    unsafe fn add_message_handler(webview: &ICoreWebView2) -> windows::core::Result<()> {
        let handler = WebMessageReceivedEventHandler::create(Box::new(|_sender, args| {
            if let Some(args) = args {
                let mut message = PWSTR::null();
                if unsafe { args.TryGetWebMessageAsString(&mut message) }.is_ok() {
                    let message = CoTaskMemPWSTR::from(message).to_string();
                    let mut lines = message.split('\n');
                    if lines.next() == Some(TEXTS_MESSAGE) {
                        let texts: Vec<String> = lines.map(|line| line.chars().take(300).collect()).collect();
                        STATE.with(|state| {
                            if let Some(state) = state.try_borrow_mut().ok().as_deref_mut().and_then(Option::as_mut) {
                                // The backend starts the update window with these texts (LLNG-418).
                                let _ = std::fs::write(
                                    Path::new(&state.options.data_dir).join("shell-texts.txt"),
                                    texts.join("\n"),
                                );
                                let fields = [
                                    &mut state.options.text_open,
                                    &mut state.options.text_quit,
                                    &mut state.options.text_hidden,
                                ];
                                for (field, text) in fields.into_iter().zip(texts) {
                                    if !text.is_empty() {
                                        *field = text;
                                    }
                                }
                            }
                        });
                    }
                }
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_WebMessageReceived(&handler, &mut token) }
    }

    /// window.close() from the page (the update flow) ends the program like the tray menu.
    unsafe fn add_close_handler(webview: &ICoreWebView2, hwnd: HWND) -> windows::core::Result<()> {
        let target = hwnd.0 as isize;
        let handler = WindowCloseRequestedEventHandler::create(Box::new(move |_sender, _args| {
            unsafe {
                let _ = PostMessageW(Some(HWND(target as *mut _)), WM_LLNG_QUIT, WPARAM(0), LPARAM(0));
            }
            Ok(())
        }));
        let mut token = 0;
        unsafe { webview.add_WindowCloseRequested(&handler, &mut token) }
    }

    /// The controller, copied out of STATE. WebView2 and Shell calls can dispatch window
    /// messages re-entrantly, so no STATE borrow may be held across them: a nested
    /// borrow_mut would panic (seen: quitting crashed in WM_DESTROY).
    fn controller() -> Option<ICoreWebView2Controller> {
        STATE.with(|state| state.try_borrow().ok()?.as_ref()?.controller.clone())
    }

    fn navigate_home() {
        let url = STATE.with(|state| state.try_borrow().ok()?.as_ref().map(|s| home_url(&s.options)));
        if let (Some(controller), Some(url)) = (controller(), url) {
            unsafe {
                if let Ok(webview) = controller.CoreWebView2() {
                    let _ = webview.Navigate(&HSTRING::from(url.as_str()));
                }
            }
        }
    }

    /// Closes the window when the backend ends on its own (update, crash, updater),
    /// so no window or tray icon outlives it.
    fn watch_backend(hwnd: HWND, pid: u32) {
        use windows::Win32::System::Threading::{INFINITE, OpenProcess, PROCESS_SYNCHRONIZE};
        let target = hwnd.0 as isize;
        std::thread::spawn(move || unsafe {
            if let Ok(process) = OpenProcess(PROCESS_SYNCHRONIZE, false, pid) {
                WaitForSingleObject(process, INFINITE);
                let _ = CloseHandle(process);
                let _ = PostMessageW(Some(HWND(target as *mut _)), WM_LLNG_QUIT, WPARAM(0), LPARAM(0));
            }
        });
    }

    fn resize(hwnd: HWND) {
        if let Some(controller) = controller() {
            let mut rect = RECT::default();
            unsafe {
                if GetClientRect(hwnd, &mut rect).is_ok() {
                    let _ = controller.SetBounds(rect);
                }
            }
        }
    }

    fn copy_wide(target: &mut [u16], text: &str) {
        let wide: Vec<u16> = text.encode_utf16().take(target.len() - 1).collect();
        target[..wide.len()].copy_from_slice(&wide);
        target[wide.len()] = 0;
    }

    fn tray_data(hwnd: HWND) -> NOTIFYICONDATAW {
        let (icon, title) = STATE.with(|state| {
            let state = state.borrow();
            let state = state.as_ref().unwrap();
            (state.icon, state.options.title.clone())
        });
        let mut data = NOTIFYICONDATAW {
            cbSize: std::mem::size_of::<NOTIFYICONDATAW>() as u32,
            hWnd: hwnd,
            uID: TRAY_UID,
            uFlags: NIF_ICON | NIF_MESSAGE | NIF_TIP,
            uCallbackMessage: WM_TRAY,
            hIcon: icon,
            ..Default::default()
        };
        copy_wide(&mut data.szTip, &title);
        data
    }

    fn add_tray_icon(hwnd: HWND) {
        let data = tray_data(hwnd);
        unsafe {
            let _ = Shell_NotifyIconW(NIM_ADD, &data);
        }
    }

    fn remove_tray_icon(hwnd: HWND) {
        let data = tray_data(hwnd);
        unsafe {
            let _ = Shell_NotifyIconW(NIM_DELETE, &data);
        }
    }

    fn notify_hidden_once(hwnd: HWND) {
        let text = STATE.with(|state| {
            let mut state = state.borrow_mut();
            let state = state.as_mut().unwrap();
            if state.hidden_notice_shown || state.options.text_hidden.is_empty() {
                return None;
            }
            state.hidden_notice_shown = true;
            Some((state.options.title.clone(), state.options.text_hidden.clone()))
        });
        if let Some((title, text)) = text {
            let mut data = tray_data(hwnd);
            data.uFlags = NIF_INFO;
            data.dwInfoFlags = NIIF_INFO;
            copy_wide(&mut data.szInfoTitle, &title);
            copy_wide(&mut data.szInfo, &text);
            unsafe {
                let _ = Shell_NotifyIconW(NIM_MODIFY, &data);
            }
        }
    }

    fn show_window(hwnd: HWND) {
        unsafe {
            if IsIconic(hwnd).as_bool() {
                let _ = ShowWindow(hwnd, SW_RESTORE);
            } else {
                let _ = ShowWindow(hwnd, SW_SHOW);
            }
            let _ = SetForegroundWindow(hwnd);
        }
        set_webview_visible(true);
        resize(hwnd);
    }

    fn hide_window(hwnd: HWND) {
        unsafe {
            let _ = ShowWindow(hwnd, SW_HIDE);
        }
        // A hidden WebView throttles its page; the backend keeps running regardless.
        set_webview_visible(false);
        notify_hidden_once(hwnd);
    }

    fn set_webview_visible(visible: bool) {
        if let Some(controller) = controller() {
            unsafe {
                let _ = controller.SetIsVisible(visible);
            }
        }
    }

    fn show_tray_menu(hwnd: HWND) {
        let (open, quit) = STATE.with(|state| {
            let state = state.borrow();
            let options = &state.as_ref().unwrap().options;
            (HSTRING::from(options.text_open.as_str()), HSTRING::from(options.text_quit.as_str()))
        });
        unsafe {
            let Ok(menu) = CreatePopupMenu() else { return };
            let _ = AppendMenuW(menu, MF_STRING, ID_OPEN, &open);
            let _ = AppendMenuW(menu, MF_SEPARATOR, 0, PCWSTR::null());
            let _ = AppendMenuW(menu, MF_STRING, ID_QUIT, &quit);
            let _ = SetMenuDefaultItem(menu, ID_OPEN as u32, 0);
            let mut point = POINT::default();
            let _ = GetCursorPos(&mut point);
            // Without the foreground switch the menu would not close on an outside click.
            let _ = SetForegroundWindow(hwnd);
            let _ = TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_BOTTOMALIGN, point.x, point.y, None, hwnd, None);
            let _ = PostMessageW(Some(hwnd), WM_NULL, WPARAM(0), LPARAM(0));
            let _ = DestroyMenu(menu);
        }
    }

    extern "system" fn window_proc(hwnd: HWND, message: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
        let taskbar_created =
            STATE.with(|state| state.try_borrow().ok().and_then(|s| s.as_ref().map(|s| s.taskbar_created)).unwrap_or(0));
        match message {
            WM_SIZE => {
                if wparam.0 as u32 != SIZE_MINIMIZED {
                    resize(hwnd);
                }
                LRESULT(0)
            }
            WM_CLOSE => {
                hide_window(hwnd);
                LRESULT(0)
            }
            WM_LLNG_SHOW => {
                show_window(hwnd);
                LRESULT(0)
            }
            WM_TRAY => {
                match (lparam.0 & 0xffff) as u32 {
                    WM_LBUTTONUP | WM_LBUTTONDBLCLK => show_window(hwnd),
                    WM_RBUTTONUP | WM_CONTEXTMENU => show_tray_menu(hwnd),
                    _ => {}
                }
                LRESULT(0)
            }
            WM_COMMAND => {
                match wparam.0 & 0xffff {
                    ID_OPEN => show_window(hwnd),
                    ID_QUIT => unsafe {
                        QUIT_BY_USER.store(true, Ordering::Relaxed);
                        let _ = DestroyWindow(hwnd);
                    },
                    _ => {}
                }
                LRESULT(0)
            }
            WM_LLNG_READY => {
                navigate_home();
                LRESULT(0)
            }
            WM_LLNG_QUIT => {
                unsafe {
                    let _ = DestroyWindow(hwnd);
                }
                LRESULT(0)
            }
            WM_DESTROY => {
                remove_tray_icon(hwnd);
                let taken = STATE.with(|state| state.try_borrow_mut().ok()?.as_mut()?.controller.take());
                if let Some(controller) = taken {
                    unsafe {
                        let _ = controller.Close();
                    }
                }
                unsafe { PostQuitMessage(0) };
                LRESULT(0)
            }
            // Explorer restarted: the notification area forgot every icon.
            _ if taskbar_created != 0 && message == taskbar_created => {
                add_tray_icon(hwnd);
                LRESULT(0)
            }
            _ => unsafe { DefWindowProcW(hwnd, message, wparam, lparam) },
        }
    }

    unsafe fn message_loop() -> i32 {
        let mut message = MSG::default();
        unsafe {
            while GetMessageW(&mut message, None, 0, 0).as_bool() {
                let _ = TranslateMessage(&message);
                DispatchMessageW(&message);
            }
        }
        message.wParam.0 as i32
    }
}
