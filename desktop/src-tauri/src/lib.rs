mod agent;

#[tauri::command]
async fn select_project_folder() -> Option<String> {
    rfd::AsyncFileDialog::new()
        .set_title("Choose a project folder")
        .pick_folder()
        .await
        .map(|folder| folder.path().to_string_lossy().to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            select_project_folder,
            agent::send_message,
            agent::get_server_models
        ])
        .run(tauri::generate_context!())
        .expect("error while running SCRAP");
}
