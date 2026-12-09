//! Update window (LLNG-418): `llng-window.exe --update ... -- <command>`.
//!
//! The backend copies this program out of the install folder (which the update
//! renames) and starts it with the PowerShell updater command. The updater runs
//! without a console window; its output lines are shown in a window in the
//! launcher's colours. When it ends, the launcher is started again (the new version,
//! or the restored one after a rollback). All texts come from the backend.

use std::cell::RefCell;
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::process::{Command, Stdio};
use std::sync::Mutex;

use windows::Win32::Foundation::*;
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Threading::CREATE_NO_WINDOW;
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};
use windows::Win32::UI::WindowsAndMessaging::*;
use windows::core::{BOOL, HSTRING, PCWSTR, w};

const CLASS_NAME: PCWSTR = w!("LANLauncherNG.Updater");
const WM_LINE: u32 = WM_APP + 10;
const WM_FINISHED: u32 = WM_APP + 11;
const TIMER_ANIMATE: usize = 1;
const TIMER_CLOSE: usize = 2;
/// After a successful update the window closes by itself.
const AUTO_CLOSE_MS: u32 = 4000;
const MAX_LINES: usize = 200;
const SHOWN_LINES: usize = 6;
const WIDTH: i32 = 620;
const HEIGHT: i32 = 330;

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
    pub command: Vec<String>,
}

#[derive(PartialEq, Clone, Copy)]
enum Phase {
    Working,
    Done,
    Failed,
}

struct State {
    options: Options,
    phase: Phase,
    tick: u32,
    lines: Vec<String>,
    launched: bool,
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
        let screen_w = GetSystemMetrics(SM_CXSCREEN);
        let screen_h = GetSystemMetrics(SM_CYSCREEN);
        let title = HSTRING::from(options.title.as_str());
        STATE.with(|state| {
            *state.borrow_mut() = Some(State {
                options: options.clone(),
                phase: Phase::Working,
                tick: 0,
                lines: Vec::new(),
                launched: false,
            })
        });
        let Ok(hwnd) = CreateWindowExW(
            WINDOW_EX_STYLE::default(),
            CLASS_NAME,
            &title,
            WS_CAPTION | WS_SYSMENU | WS_VISIBLE,
            (screen_w - WIDTH) / 2,
            (screen_h - HEIGHT) / 2,
            WIDTH,
            HEIGHT,
            None,
            None,
            Some(instance.into()),
            None,
        ) else {
            return 4;
        };
        let dark = BOOL(1);
        let _ = windows::Win32::Graphics::Dwm::DwmSetWindowAttribute(
            hwnd,
            windows::Win32::Graphics::Dwm::DWMWA_USE_IMMERSIVE_DARK_MODE,
            &dark as *const BOOL as *const _,
            std::mem::size_of::<BOOL>() as u32,
        );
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

fn close_rect() -> RECT {
    RECT { left: WIDTH - 36 - 120, top: HEIGHT - 52 - 40, right: WIDTH - 36, bottom: HEIGHT - 52 }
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
            let font = |size: i32, weight: i32| {
                CreateFontW(
                    -size, 0, 0, 0, weight, 0, 0, 0, DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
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
            let mut title = RECT { left: 36, top: 28, right: WIDTH - 36, bottom: 64 };
            draw(&state.options.title, &mut title, font(26, 600), rgb(0xe8, 0xf4, 0xff), DT_LEFT | DT_SINGLELINE);
            let mut status_rect = RECT { left: 36, top: 72, right: WIDTH - 36, bottom: 122 };
            draw(status, &mut status_rect, font(15, 400), accent, DT_LEFT | DT_WORDBREAK);

            // Progress bar: a travelling segment while working, full when finished.
            let bar = RECT { left: 36, top: 128, right: WIDTH - 36 - 16, bottom: 134 };
            let track = CreateSolidBrush(rgb(0x12, 0x1a, 0x2b));
            FillRect(buffer, &bar, track);
            let _ = DeleteObject(track.into());
            let fill = CreateSolidBrush(accent);
            let span = bar.right - bar.left;
            let part = if state.phase == Phase::Working {
                let segment = span / 4;
                let travel = span + segment;
                let start = ((state.tick as i32 * 7) % travel) - segment;
                RECT { left: bar.left + start.max(0), top: bar.top, right: bar.left + (start + segment).min(span), bottom: bar.bottom }
            } else {
                bar
            };
            if part.right > part.left {
                FillRect(buffer, &part, fill);
            }
            let _ = DeleteObject(fill.into());

            // The last lines of the updater, dimmed.
            let skip = state.lines.len().saturating_sub(SHOWN_LINES);
            let text = state.lines[skip..].join("\n");
            let mut log = RECT { left: 36, top: 148, right: WIDTH - 36 - 16, bottom: HEIGHT - 110 };
            draw(&text, &mut log, font(12, 400), rgb(0x7a, 0x8a, 0xa6), DT_LEFT | DT_WORDBREAK | DT_END_ELLIPSIS | DT_NOPREFIX);

            if state.phase != Phase::Working {
                let button = close_rect();
                let outline = CreateSolidBrush(accent);
                FrameRect(buffer, &button, outline);
                let _ = DeleteObject(outline.into());
                let mut label = button;
                draw(&state.options.close, &mut label, font(14, 600), accent, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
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
                        state.lines.extend(pending);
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
                    let x = (lparam.0 & 0xffff) as i16 as i32;
                    let y = ((lparam.0 >> 16) & 0xffff) as i16 as i32;
                    let button = close_rect();
                    if x >= button.left && x <= button.right && y >= button.top && y <= button.bottom {
                        finish_window(hwnd);
                    }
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

