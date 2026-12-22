use std::fs;
use std::path::Path;

fn ensure_windows_icon() {
    let icons_dir = Path::new("icons");
    let icon_path = icons_dir.join("icon.ico");

    if icon_path.exists() {
        return;
    }

    fs::create_dir_all(icons_dir).expect("failed to create Tauri icons directory");

    // Minimal 1x1, 32-bit orange ICO used as a temporary build icon.
    // Replace this with the final SCRAP artwork before the stable release.
    let mut ico: Vec<u8> = vec![
        0, 0, 1, 0, 1, 0, // ICONDIR
        1, 1, 0, 0, 1, 0, 32, 0, 48, 0, 0, 0, 22, 0, 0, 0, // ICONDIRENTRY
        40, 0, 0, 0, // BITMAPINFOHEADER size
        1, 0, 0, 0, // width
        2, 0, 0, 0, // height (XOR + AND masks)
        1, 0, // planes
        32, 0, // bit count
        0, 0, 0, 0, // compression
        4, 0, 0, 0, // image size
        0, 0, 0, 0, // x pixels per meter
        0, 0, 0, 0, // y pixels per meter
        0, 0, 0, 0, // colors used
        0, 0, 0, 0, // important colors
        80, 110, 255, 255, // BGRA pixel (orange-red)
        0, 0, 0, 0, // AND mask
    ];

    fs::write(&icon_path, &ico).expect("failed to write temporary Tauri icon");
}

fn main() {
    ensure_windows_icon();
    tauri_build::build()
}
