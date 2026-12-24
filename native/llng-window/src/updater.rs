//! Update window (LLNG-418): `llng-window.exe --update ... -- <command>`.
//!
//! The backend copies this program out of the install folder (which the update
//! renames), as "LLNG Updater.exe", and starts it with the PowerShell updater command.
//! The updater runs without a console window. A toast in the launcher's colours at the
//! bottom right of the screen shows the steps of the update like a console log (LLNG-499),
//! scrolled to the end; it never takes the focus. The updater names its steps as
//! `LLNG-STEP:<key>` lines, the texts come from the backend (`--step key=text`).
//! When the updater ends, the launcher is started again (the new version, or the
//! restored one after a rollback).
//!
//! `--elevated-run --log <file> -- <command>` is the second job of this program: the
//! updater starts it with the "runas" verb, so the administrator prompt of Windows names
//! "LLNG Updater" and not PowerShell. It runs the command without a window and writes
//! its output into the log file, which the unelevated updater passes on.

use std::cell::RefCell;
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::process::{Command, Stdio};
use std::sync::Mutex;

use windows::Win32::Foundation::*;
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::SystemInformation::GetLocalTime;
use windows::Win32::System::Threading::CREATE_NO_WINDOW;
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, GetDpiForSystem, SetProcessDpiAwarenessContext};
use windows::Win32::UI::WindowsAndMessaging::*;
use windows::core::{HSTRING, PCWSTR, w};

const CLASS_NAME: PCWSTR = w!("LANLauncherNG.Updater");
const WM_LINE: u32 = WM_APP + 10;
const WM_FINISHED: u32 = WM_APP + 11;
const TIMER_ANIMATE: usize = 1;
const TIMER_CLOSE: usize = 2;
/// After a successful update the window closes by itself.
const AUTO_CLOSE_MS: u32 = 4000;
const MAX_LINES: usize = 200;
/// Toast size and margin at 96 dpi.
const WIDTH: i32 = 480;
const HEIGHT: i32 = 280;
const MARGIN: i32 = 16;

#[derive(Default, Clone)]
pub struct Options {
    pub title: String,
    pub working: String,
    pub done: String,
    pub failed: String,
    pub close: String,
    pub icon: String,
    /// Program to start when the updater ended.
    pub launch: String,
    pub cwd: String,
    /// Texts of the update steps: key and text.
    pub steps: Vec<(String, String)>,
    pub command: Vec<String>,
}

#[derive(PartialEq, Clone, Copy)]
enum Phase {
    Working,
    Done,
    Failed,
}

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Step,
    /// Something the user has to do (the administrator prompt).
    Notice,
    Error,
}

struct State {
    options: Options,
    phase: Phase,
    tick: u32,
    lines: Vec<(String, Kind)>,
    launched: bool,
    dpi: i32,
}

thread_local! {
    static STATE: RefCell<Option<State>> = const { RefCell::new(None) };
}

/// Lines and exit code handed from the reader thread to the window.
static PENDING: Mutex<Vec<String>> = Mutex::new(Vec::new());
static EXIT_CODE: Mutex<i32> = Mutex::new(-1);

pub fn parse(args: &[String]) -> Result<Options, String> {
    let mut options = Options::default();
    let mut iter = args.iter();
    while let Some(arg) = iter.next() {
        if arg == "--" {
            options.command = iter.cloned().collect();
            break;
        }
        let mut value = || iter.next().cloned().ok_or_else(|| format!("missing value for {arg}"));
        match arg.as_str() {
            "--title" => options.title = value()?,
            "--text-working" => options.working = value()?,
            "--text-done" => options.done = value()?,
            "--text-failed" => options.failed = value()?,
            "--text-close" => options.close = value()?,
            "--icon" => options.icon = value()?,
            "--launch" => options.launch = value()?,
            "--cwd" => options.cwd = value()?,
            "--step" => {
                let text = value()?;
                if let Some((key, text)) = text.split_once('=') {
                    options.steps.push((key.to_string(), text.to_string()));
                }
            }
            other => return Err(format!("unknown argument {other}")),
        }
    }
    if options.command.is_empty() {
        return Err("no command".into());
    }
    Ok(options)
}

fn rgb(r: u8, g: u8, b: u8) -> COLORREF {
    COLORREF(r as u32 | (g as u32) << 8 | (b as u32) << 16)
}

pub fn run(options: Options) -> i32 {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let Ok(instance) = GetModuleHandleW(None) else { return 4 };
        let icon = if options.icon.is_empty() {
            HICON::default()
        } else {
            let path = HSTRING::from(options.icon.as_str());
            LoadImageW(None, &path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
                .map(|handle| HICON(handle.0))
                .unwrap_or_default()
        };
        let class = WNDCLASSW {
            lpfnWndProc: Some(window_proc),
            hInstance: instance.into(),
            lpszClassName: CLASS_NAME,
            hIcon: icon,
            hCursor: LoadCursorW(None, IDC_ARROW).unwrap_or_default(),
            ..Default::default()
        };
        RegisterClassW(&class);
        let dpi = (GetDpiForSystem() as i32).max(96);
        let mut work = RECT::default();
        if SystemParametersInfoW(SPI_GETWORKAREA, 0, Some(&mut work as *mut RECT as *mut _), SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS(0)).is_err() {
            work = RECT { left: 0, top: 0, right: GetSystemMetrics(SM_CXSCREEN), bottom: GetSystemMetrics(SM_CYSCREEN) };
        }
        let (width, height, margin) = (scaled(WIDTH, dpi), scaled(HEIGHT, dpi), scaled(MARGIN, dpi));
        let title = HSTRING::from(options.title.as_str());
        STATE.with(|state| {
            *state.borrow_mut() = Some(State {
                options: options.clone(),
                phase: Phase::Working,
                tick: 0,
                lines: Vec::new(),
                launched: false,
                dpi,
            })
        });
        let Ok(hwnd) = CreateWindowExW(
            // A toast: always on top, no taskbar button, never takes the focus.
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            CLASS_NAME,
            &title,
            WS_POPUP,
            work.right - width - margin,
            work.bottom - height - margin,
            width,
            height,
            None,
            None,
            Some(instance.into()),
            None,
        ) else {
            return 4;
        };
        let _ = ShowWindow(hwnd, SW_SHOWNOACTIVATE);
        let _ = UpdateWindow(hwnd);
        SetTimer(Some(hwnd), TIMER_ANIMATE, 40, None);
        spawn_updater(hwnd, &options);

        let mut message = MSG::default();
        while GetMessageW(&mut message, None, 0, 0).as_bool() {
            let _ = TranslateMessage(&message);
            DispatchMessageW(&message);
        }
    }
    let code = *EXIT_CODE.lock().unwrap();
    if code == 0 { 0 } else { 1 }
}

/// `--elevated-run --log <file> -- <command>`: runs the command hidden and writes what it
/// prints into the file; the exit code is the command's.
pub fn run_elevated(args: &[String]) -> i32 {
    let mut log = None;
    let mut iter = args.iter();
    let mut command = Vec::new();
    while let Some(arg) = iter.next() {
        match arg.as_str() {
            "--log" => log = iter.next().cloned(),
            "--" => {
                command = iter.cloned().collect();
                break;
            }
            _ => return 2,
        }
    }
    let (Some(log), false) = (log, command.is_empty()) else { return 2 };
    let Ok(file) = std::fs::OpenOptions::new().create(true).append(true).open(&log) else { return 3 };
    let Ok(second) = file.try_clone() else { return 3 };
    // Only the updater script, run by Windows' own PowerShell: a bare name would also be
    // looked up beside this program, and nothing else may run under the "LLNG Updater" approval.
    if !is_updater_command(&command) {
        return 2;
    }
    let windows = std::env::var_os("SystemRoot").unwrap_or_else(|| "C:\\Windows".into());
    let powershell = std::path::Path::new(&windows).join("System32\\WindowsPowerShell\\v1.0\\powershell.exe");
    let status = Command::new(powershell)
        .args(&command[1..])
        .stdin(Stdio::null())
        .stdout(Stdio::from(file))
        .stderr(Stdio::from(second))
        .env("LLNG_UPDATE_WINDOW", "1")
        .creation_flags(CREATE_NO_WINDOW.0)
        .status();
    match status {
        Ok(status) => status.code().unwrap_or(1),
        Err(_) => 4,
    }
}

fn is_updater_command(command: &[String]) -> bool {
    let script = command.iter().position(|part| part.eq_ignore_ascii_case("-File")).and_then(|at| command.get(at + 1));
    command.first().is_some_and(|name| name.eq_ignore_ascii_case("powershell"))
        && !command.iter().any(|part| part.eq_ignore_ascii_case("-Command") || part.eq_ignore_ascii_case("-EncodedCommand"))
        && script.is_some_and(|path| path.to_ascii_lowercase().ends_with("llng-updater.ps1"))
}

fn spawn_updater(hwnd: HWND, options: &Options) {
    let handle = hwnd.0 as isize;
    let command = options.command.clone();
    std::thread::spawn(move || {
        let hwnd = HWND(handle as *mut _);
        let mut process = Command::new(&command[0]);
        process
            .args(&command[1..])
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            // The script then skips its "window closes in 10 seconds" waits.
            .env("LLNG_UPDATE_WINDOW", "1")
            // The updater asks this program for the administrator approval.
            .env("LLNG_UPDATER_EXE", std::env::current_exe().unwrap_or_default())
            .creation_flags(CREATE_NO_WINDOW.0);
        // The updater keeps the working folder it was started in: not the install folder,
        // which the update renames.
        let code = match process.spawn() {
            Ok(mut child) => {
                // stderr is merged by reading it on a second thread.
                if let Some(stderr) = child.stderr.take() {
                    std::thread::spawn(move || {
                        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                            push_line(handle, line);
                        }
                    });
                }
                if let Some(stdout) = child.stdout.take() {
                    for line in BufReader::new(stdout).split(b'\n').map_while(Result::ok) {
                        push_line(handle, String::from_utf8_lossy(&line).trim_end().to_string());
                    }
                }
                child.wait().ok().and_then(|status| status.code()).unwrap_or(-1)
            }
            Err(error) => {
                push_line(handle, format!("start failed: {error}"));
                -2
            }
        };
        *EXIT_CODE.lock().unwrap() = code;
        unsafe {
            let _ = PostMessageW(Some(hwnd), WM_FINISHED, WPARAM(0), LPARAM(0));
        }
    });
}

fn push_line(handle: isize, line: String) {
    let hwnd = HWND(handle as *mut _);
    if line.trim().is_empty() {
        return;
    }
    PENDING.lock().unwrap().push(line);
    unsafe {
        let _ = PostMessageW(Some(hwnd), WM_LINE, WPARAM(0), LPARAM(0));
    }
}

/// Starts the launcher again; once only.
fn launch_launcher() {
    let launch = STATE.with(|state| {
        let mut state = state.borrow_mut();
        let state = state.as_mut()?;
        if state.launched || state.options.launch.is_empty() {
            return None;
        }
        state.launched = true;
        Some((state.options.launch.clone(), state.options.cwd.clone()))
    });
    if let Some((program, cwd)) = launch {
        let mut command = Command::new(program);
        if !cwd.is_empty() {
            command.current_dir(cwd);
        }
        let _ = command.spawn();
    }
}

/// The log line for a line the updater printed: its steps in the user's language with the
/// time, and failures as they are; the rest is for the updater's own log.
fn log_entry(options: &Options, line: &str) -> Option<(String, Kind)> {
    let time = unsafe { GetLocalTime() };
    let stamp = format!("{:02}:{:02}:{:02}  ", time.wHour, time.wMinute, time.wSecond);
    if let Some(key) = line.strip_prefix("LLNG-STEP:") {
        let key = key.trim();
        let text = options.steps.iter().find(|(name, _)| name == key).map(|(_, text)| text.clone())?;
        let kind = match key {
            "elevate" => Kind::Notice,
            "rollback" | "blocked" => Kind::Error,
            _ => Kind::Step,
        };
        return Some((format!("{stamp}{text}"), kind));
    }
    let lower = line.to_lowercase();
    if lower.contains("failed") || lower.contains("error") || lower.contains("denied") {
        return Some((format!("{stamp}{}", line.trim_start_matches("[updater] ")), Kind::Error));
    }
    None
}

fn scaled(value: i32, dpi: i32) -> i32 {
    value * dpi / 96
}

unsafe fn paint(hwnd: HWND) {
    unsafe {
        let mut ps = PAINTSTRUCT::default();
        let hdc = BeginPaint(hwnd, &mut ps);
        let mut client = RECT::default();
        let _ = GetClientRect(hwnd, &mut client);
        // Double buffer: no flicker with the animation timer.
        let buffer = CreateCompatibleDC(Some(hdc));
        let bitmap = CreateCompatibleBitmap(hdc, client.right, client.bottom);
        let previous = SelectObject(buffer, bitmap.into());
        let background = CreateSolidBrush(rgb(0x04, 0x06, 0x0c));
        FillRect(buffer, &client, background);
        let _ = DeleteObject(background.into());
        SetBkMode(buffer, TRANSPARENT);

        STATE.with(|state| {
            let state = state.borrow();
            let Some(state) = state.as_ref() else { return };
            let k = |value: i32| scaled(value, state.dpi);
            let font = |size: i32, weight: i32| {
                CreateFontW(
                    -k(size), 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                    CLEARTYPE_QUALITY, 0, w!("Segoe UI"),
                )
            };
            let (accent, status) = match state.phase {
                Phase::Working => (rgb(0x22, 0xe6, 0xff), &state.options.working),
                Phase::Done => (rgb(0x3d, 0xff, 0x9a), &state.options.done),
                Phase::Failed => (rgb(0xff, 0x5c, 0x7a), &state.options.failed),
            };
            let draw = |text: &str, rect: &mut RECT, font: HFONT, color: COLORREF, flags: DRAW_TEXT_FORMAT| {
                let old = SelectObject(buffer, font.into());
                SetTextColor(buffer, color);
                let mut wide: Vec<u16> = text.encode_utf16().collect();
                DrawTextW(buffer, &mut wide, rect, flags);
                SelectObject(buffer, old);
                let _ = DeleteObject(font.into());
            };
            // Accent strip on the left and a thin frame in the launcher's colours.
            let outline = CreateSolidBrush(rgb(0x1c, 0x2c, 0x44));
            FrameRect(buffer, &client, outline);
            let _ = DeleteObject(outline.into());
            let strip = CreateSolidBrush(accent);
            FillRect(buffer, &RECT { left: 0, top: 0, right: k(4), bottom: client.bottom }, strip);
            let _ = DeleteObject(strip.into());

            let mut title = RECT { left: k(20), top: k(12), right: client.right - k(14), bottom: k(36) };
            draw(&state.options.title, &mut title, font(15, 600), rgb(0xe8, 0xf4, 0xff), DT_LEFT | DT_SINGLELINE | DT_END_ELLIPSIS);
            let mut status_rect = RECT { left: k(20), top: k(38), right: client.right - k(14), bottom: k(72) };
            draw(status, &mut status_rect, font(12, 400), accent, DT_LEFT | DT_WORDBREAK | DT_NOPREFIX);

            // The log: newest line at the end; when it is full the oldest lines drop off.
            let area = RECT { left: k(20), top: k(78), right: client.right - k(14), bottom: client.bottom - k(26) };
            let panel = CreateSolidBrush(rgb(0x08, 0x0d, 0x18));
            FillRect(buffer, &area, panel);
            let _ = DeleteObject(panel.into());
            let inner_width = area.right - area.left - k(12);
            let mono = CreateFontW(
                -k(11), 0, 0, 0, 400, 0, 0, 0, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY, 0, w!("Consolas"),
            );
            let old = SelectObject(buffer, mono.into());
            let mut shown: Vec<(usize, i32)> = Vec::new();
            let mut total = 0;
            for (index, (text, _)) in state.lines.iter().enumerate().rev() {
                let mut wide: Vec<u16> = text.encode_utf16().collect();
                let mut probe = RECT { left: 0, top: 0, right: inner_width, bottom: 0 };
                DrawTextW(buffer, &mut wide, &mut probe, DT_CALCRECT | DT_WORDBREAK | DT_NOPREFIX);
                let height = probe.bottom + k(3);
                if total + height > area.bottom - area.top - k(8) {
                    break;
                }
                total += height;
                shown.push((index, height));
            }
            let mut y = if state.lines.len() == shown.len() { area.top + k(4) } else { area.bottom - k(4) - total };
            for (index, height) in shown.into_iter().rev() {
                let (text, kind) = &state.lines[index];
                let color = match kind {
                    Kind::Step => rgb(0xc8, 0xe6, 0xff),
                    Kind::Notice => rgb(0xff, 0xc8, 0x3d),
                    Kind::Error => rgb(0xff, 0x5c, 0x7a),
                };
                SetTextColor(buffer, color);
                let mut wide: Vec<u16> = text.encode_utf16().collect();
                let mut line = RECT { left: area.left + k(6), top: y, right: area.right - k(6), bottom: y + height };
                DrawTextW(buffer, &mut wide, &mut line, DT_LEFT | DT_WORDBREAK | DT_NOPREFIX);
                y += height;
            }
            SelectObject(buffer, old);
            let _ = DeleteObject(mono.into());
            let outline = CreateSolidBrush(rgb(0x1c, 0x2c, 0x44));
            FrameRect(buffer, &area, outline);
            let _ = DeleteObject(outline.into());

            // Progress bar: a travelling segment while working, full when finished.
            let bar = RECT { left: k(20), top: client.bottom - k(16), right: client.right - k(14), bottom: client.bottom - k(12) };
            let track = CreateSolidBrush(rgb(0x12, 0x1a, 0x2b));
            FillRect(buffer, &bar, track);
            let _ = DeleteObject(track.into());
            let fill = CreateSolidBrush(accent);
            let span = bar.right - bar.left;
            let part = if state.phase == Phase::Working {
                let segment = span / 4;
                let travel = span + segment;
                let start = ((state.tick as i32 * k(5)) % travel) - segment;
                RECT { left: bar.left + start.max(0), top: bar.top, right: bar.left + (start + segment).min(span), bottom: bar.bottom }
            } else {
                bar
            };
            if part.right > part.left {
                FillRect(buffer, &part, fill);
            }
            let _ = DeleteObject(fill.into());

            // After a failure the toast stays until clicked.
            if state.phase == Phase::Failed {
                let mut label = RECT { left: client.right - k(110), top: k(12), right: client.right - k(14), bottom: k(36) };
                draw(&state.options.close, &mut label, font(11, 600), accent, DT_RIGHT | DT_SINGLELINE);
            }
        });

        let _ = BitBlt(hdc, 0, 0, client.right, client.bottom, Some(buffer), 0, 0, SRCCOPY);
        SelectObject(buffer, previous);
        let _ = DeleteObject(bitmap.into());
        let _ = DeleteDC(buffer);
        let _ = EndPaint(hwnd, &ps);
    }
}

unsafe fn finish_window(hwnd: HWND) {
    launch_launcher();
    unsafe {
        let _ = DestroyWindow(hwnd);
    }
}

unsafe extern "system" fn window_proc(hwnd: HWND, message: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    unsafe {
        match message {
            WM_PAINT => {
                paint(hwnd);
                LRESULT(0)
            }
            WM_ERASEBKGND => LRESULT(1),
            WM_TIMER if wparam.0 == TIMER_ANIMATE => {
                let working = STATE.with(|state| {
                    let mut state = state.borrow_mut();
                    state.as_mut().map(|state| {
                        state.tick = state.tick.wrapping_add(1);
                        state.phase == Phase::Working
                    })
                });
                if working == Some(true) {
                    let _ = InvalidateRect(Some(hwnd), None, false);
                }
                LRESULT(0)
            }
            WM_TIMER if wparam.0 == TIMER_CLOSE => {
                let _ = KillTimer(Some(hwnd), TIMER_CLOSE);
                finish_window(hwnd);
                LRESULT(0)
            }
            WM_LINE => {
                let pending: Vec<String> = std::mem::take(&mut *PENDING.lock().unwrap());
                STATE.with(|state| {
                    if let Some(state) = state.borrow_mut().as_mut() {
                        for line in pending {
                            if let Some(entry) = log_entry(&state.options, &line) {
                                state.lines.push(entry);
                            }
                        }
                        let excess = state.lines.len().saturating_sub(MAX_LINES);
                        state.lines.drain(..excess);
                    }
                });
                let _ = InvalidateRect(Some(hwnd), None, false);
                LRESULT(0)
            }
            WM_FINISHED => {
                let code = *EXIT_CODE.lock().unwrap();
                STATE.with(|state| {
                    if let Some(state) = state.borrow_mut().as_mut() {
                        state.phase = if code == 0 { Phase::Done } else { Phase::Failed };
                    }
                });
                let _ = KillTimer(Some(hwnd), TIMER_ANIMATE);
                if code == 0 {
                    SetTimer(Some(hwnd), TIMER_CLOSE, AUTO_CLOSE_MS, None);
                    // The new version starts while the notice is still shown.
                    launch_launcher();
                }
                let _ = InvalidateRect(Some(hwnd), None, false);
                LRESULT(0)
            }
            WM_LBUTTONUP => {
                let done = STATE.with(|state| state.borrow().as_ref().map(|s| s.phase != Phase::Working));
                if done == Some(true) {
                    finish_window(hwnd);
                }
                LRESULT(0)
            }
            WM_CLOSE => {
                // Not while the updater swaps files; afterwards closing is fine.
                let done = STATE.with(|state| state.borrow().as_ref().map(|s| s.phase != Phase::Working));
                if done == Some(true) {
                    finish_window(hwnd);
                }
                LRESULT(0)
            }
            WM_DESTROY => {
                PostQuitMessage(0);
                LRESULT(0)
            }
            _ => DefWindowProcW(hwnd, message, wparam, lparam),
        }
    }
}

