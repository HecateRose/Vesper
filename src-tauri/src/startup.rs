//! Appearance for the first frame, available before the voice engine connects.
use serde_json::{json, Value};
use std::{env, fs, path::Path};
use tauri::{window::Color, Manager, Theme};

fn object(path: &Path) -> Option<Value> {
    let data = fs::read_to_string(path).ok()?;
    let value: Value = serde_json::from_str(data.trim_start_matches('\u{feff}')).ok()?;
    value.is_object().then_some(value)
}

// Follow the same profile and relocation pointer the engine uses. Never write
// or migrate settings here. The engine owns any recovery and user notices.
fn read_profile(base: &Path) -> Option<Value> {
    let pointer = base.join("location.json");
    let root = if pointer.exists() {
        let data = object(&pointer)?;
        let path = Path::new(data["path"].as_str()?);
        if !path.is_absolute() || !path.join("memory.db").is_file() {
            return None;
        }
        path.to_owned()
    } else {
        base.to_owned()
    };
    let path = root.join("settings.json");
    if !path.is_file() {
        return None;
    }
    object(&path).or_else(|| object(&root.join("settings.previous.json")))
}

// Keep the initialization script limited to three known, non-sensitive enums.
// No provider settings or paths are sent to the webview.
fn appearance(cfg: &Value) -> Value {
    fn selected<'a>(value: &Value, choices: &[&'a str]) -> &'a str {
        choices
            .iter()
            .copied()
            .find(|&c| value.as_str() == Some(c))
            .unwrap_or(choices[0])
    }
    json!({
        "theme": selected(&cfg["theme"], &["light", "dark", "system"]),
        "accent": selected(&cfg["accent"], &["blue", "mint", "rose", "amber", "mono", "lilac"]),
        "language": selected(&cfg["language"], &["zh-CN", "zh-TW", "en"])
    })
}

pub fn load() -> Value {
    let root = env::var_os("VESPER_DATA")
        .filter(|v| !v.is_empty())
        .map(std::path::PathBuf::from)
        .or_else(|| env::var_os("LOCALAPPDATA").map(|p| Path::new(&p).join("Vesper")));
    let cfg = root.as_deref().and_then(read_profile).unwrap_or_default();
    appearance(&cfg)
}

// Match the native window and the WebView2 canvas to the CSS before showing it.
// The bar is a separate transparent window and must stay transparent.
pub fn apply(app: &tauri::AppHandle, initial: &Value) {
    if let Some(main) = app.get_webview_window("main") {
        let theme = match initial["theme"].as_str() {
            Some("dark") => Some(Theme::Dark),
            Some("system") => None,
            _ => Some(Theme::Light),
        };
        let dark = matches!(theme.or_else(|| main.theme().ok()), Some(Theme::Dark));
        let _ = main.set_theme(theme);
        let color = if dark {
            Color(17, 19, 21, 255)
        } else {
            Color(250, 251, 250, 255)
        };
        let _ = main.set_background_color(Some(color));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn first_frame_only_contains_known_appearance_fields() {
        let cfg = json!({
            "theme":"system","accent":"lilac","language":"en",
            "providers":[{"key":"fixture"}], "workspace":"fixture"
        });
        assert_eq!(
            appearance(&cfg),
            json!({"theme":"system","accent":"lilac","language":"en"})
        );
        let invalid = json!({"theme":"not-a-theme","accent":";bad()","language":[]});
        assert_eq!(appearance(&invalid), appearance(&Value::Null));
        assert_eq!(
            appearance(&invalid),
            json!({"theme":"light","accent":"blue","language":"zh-CN"})
        );
    }

    #[test]
    fn read_direct_and_relocated_appearance_without_modifying_settings() {
        let root = env::temp_dir().join(format!("vesper-appearance-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let data = root.join("资料");
        fs::create_dir(&data).unwrap();
        let current = data.join("settings.json");
        let backup = data.join("settings.previous.json");
        fs::write(&current, "\u{feff}{\"theme\":\"dark\"}").unwrap();
        assert_eq!(read_profile(&data).unwrap()["theme"], "dark");
        fs::write(root.join("location.json"), json!({"path":data}).to_string()).unwrap();
        assert!(read_profile(&root).is_none());
        fs::write(data.join("memory.db"), "").unwrap();
        assert_eq!(read_profile(&root).unwrap()["theme"], "dark");
        fs::write(&backup, "{\"accent\":\"rose\"}").unwrap();
        fs::write(&current, "damaged").unwrap();
        assert_eq!(read_profile(&root).unwrap()["accent"], "rose");
        assert_eq!(fs::read_to_string(current).unwrap(), "damaged");
        fs::remove_dir_all(root).unwrap();
    }
}
