//! All bounds are physical pixels, including negative monitor origins.
use tauri::{AppHandle, Manager};
#[link(name = "user32")]
extern "system" {
    fn SetWindowPos(
        hwnd: *mut std::ffi::c_void,
        after: *mut std::ffi::c_void,
        x: i32,
        y: i32,
        cx: i32,
        cy: i32,
        flags: u32,
    ) -> i32;
}
#[derive(Copy, Clone, Debug)]
struct Screen {
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    scale: f64,
}
impl Screen {
    fn distance(self, x: i32, y: i32) -> i64 {
        let dx = x as i64 - x.clamp(self.x, self.x + self.w - 1) as i64;
        let dy = y as i64 - y.clamp(self.y, self.y + self.h - 1) as i64;
        dx * dx + dy * dy
    }
    fn bounds(self, x: i32, y: i32, w: f64, h: f64, island: bool) -> [i32; 4] {
        let width = ((w * self.scale).round() as i32).clamp(1, self.w);
        let height = ((h * self.scale).round() as i32).clamp(1, self.h);
        let l = if island {
            self.x + (self.w - width) / 2
        } else {
            x - width / 2
        };
        let t = if island {
            self.y + (6. * self.scale).round() as i32
        } else {
            y - height / 2
        };
        [
            l.clamp(self.x, self.x + self.w - width),
            t.clamp(self.y, self.y + self.h - height),
            width,
            height,
        ]
    }
}
/// Make the bar visible without activating it. Normal ShowWindow can steal
/// keyboard focus even when the initial window was configured unfocused.
#[tauri::command]
pub fn reveal_bar(app: AppHandle) -> Result<(), String> {
    if !app.state::<crate::BarPreference>().enabled() {
        return Ok(());
    }
    let w = app.get_webview_window("bar").ok_or("找不到悬浮窗")?;
    let handle = w.hwnd().map_err(|e| e.to_string())?;
    // SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_NOOWNERZORDER.
    let ok = unsafe { SetWindowPos(handle.0, std::ptr::null_mut(), 0, 0, 0, 0, 0x257) };
    if ok == 0 {
        return Err(std::io::Error::last_os_error().to_string());
    }
    Ok(())
}
#[tauri::command]
pub fn layout_bar(
    app: AppHandle,
    anchor: Option<[i32; 2]>,
    drag: Option<[f64; 2]>,
    width: f64,
    height: f64,
    island: bool,
) -> Result<[i32; 2], String> {
    let w = app.get_webview_window("bar").ok_or("找不到悬浮窗")?;
    let displays = app.available_monitors().map_err(|e| e.to_string())?;
    let screens: Vec<_> = displays
        .iter()
        .map(|m| {
            let a = m.work_area();
            Screen {
                x: a.position.x,
                y: a.position.y,
                w: a.size.width as i32,
                h: a.size.height as i32,
                scale: m.scale_factor(),
            }
        })
        .filter(|s| s.w > 0 && s.h > 0)
        .collect();
    let primary = screens
        .iter()
        .min_by_key(|s| s.distance(0, 0))
        .ok_or("未检测到屏幕")?;
    let default = [
        primary.x + primary.w / 2,
        primary.y + primary.h - (74. * primary.scale).round() as i32,
    ];
    let [mut x, mut y] = anchor.unwrap_or(default);
    x = x.clamp(-1000000, 1000000);
    y = y.clamp(-1000000, 1000000);
    let screen = if let Some([dx, dy]) = drag {
        let p = app.cursor_position().map_err(|e| e.to_string())?;
        let s = screens
            .iter()
            .min_by_key(|s| s.distance(p.x as i32, p.y as i32))
            .unwrap_or(primary);
        x = p.x as i32 - (dx * s.scale).round() as i32;
        y = p.y as i32 - (dy * s.scale).round() as i32;
        s
    } else if let Some(s) = screens.iter().find(|s| s.distance(x, y) == 0) {
        s
    } else {
        [x, y] = default;
        primary
    };
    let (cw, ch) = if island { (148., 40.) } else { (160., 42.) };
    let [left, top, sw, sh] = screen.bounds(x, y, cw, ch, island);
    let next = [left + sw / 2, top + sh / 2];
    let [l, t, bw, bh] = screen.bounds(
        next[0],
        next[1],
        width.clamp(100., 600.),
        height.clamp(32., 320.),
        island,
    );
    if let (Ok(pos), Ok(size)) = (w.outer_position(), w.outer_size()) {
        if pos.x == l && pos.y == t && size.width == bw as u32 && size.height == bh as u32 {
            return Ok(next);
        }
    }
    let handle = w.hwnd().map_err(|e| e.to_string())?;
    // SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOOWNERZORDER. Never take focus on replies.
    let ok = unsafe { SetWindowPos(handle.0, std::ptr::null_mut(), l, t, bw, bh, 0x214) };
    if ok == 0 {
        return Err(std::io::Error::last_os_error().to_string());
    }
    Ok(next)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn clamp_every_edge() {
        for scale in [1., 1.25, 1.5, 2.] {
            for (x, y, sw, sh) in [
                (-1920, -50, 1920, 1040),
                (0, 48, 1920, 1032),
                (1920, -1080, 2560, 1400),
                (50, 50, 220, 80),
            ] {
                let s = Screen {
                    x,
                    y,
                    w: sw,
                    h: sh,
                    scale,
                };
                for px in [x - 2000, x, x + sw / 2, x + sw, x + sw + 3000] {
                    for py in [y - 5000, y, y + sh / 2, y + sh + 1, y + sh + 4000] {
                        for island in [true, false] {
                            for (w, h) in [(148., 40.), (440., 110.), (520., 232.)] {
                                let [l, t, bw, bh] = s.bounds(px, py, w, h, island);
                                assert!(l >= x && t >= y && l + bw <= x + sw && t + bh <= y + sh);
                                if island {
                                    assert!((2 * (l - x) + bw - sw).abs() <= 1);
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    #[test]
    fn monitor_distance() {
        let s = Screen {
            x: -1920,
            y: 0,
            w: 1920,
            h: 1040,
            scale: 1.,
        };
        assert_eq!(s.distance(-1, 100), 0);
        assert!(s.distance(100, 100) > 0);
    }
}

// A bar parked on another Windows virtual desktop cannot receive an answer.
#[link(name = "dwmapi")]
extern "system" {
    fn DwmGetWindowAttribute(
        hwnd: *mut std::ffi::c_void,
        key: u32,
        value: *mut u32,
        size: u32,
    ) -> i32;
}
pub fn bar_reachable(app: &AppHandle) -> bool {
    if !app.state::<crate::BarPreference>().enabled() {
        return false;
    }
    let Some(w) = app.get_webview_window("bar") else {
        return false;
    };
    if !w.is_visible().unwrap_or(false) || w.is_minimized().unwrap_or(true) {
        return false;
    }
    let Ok(handle) = w.hwnd() else {
        return false;
    };
    let mut cloaked = 0u32;
    let hr = unsafe { DwmGetWindowAttribute(handle.0, 14, &mut cloaked, 4) };
    hr == 0 && cloaked == 0
}
