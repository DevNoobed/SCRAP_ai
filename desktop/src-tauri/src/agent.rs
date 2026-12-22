use serde_json::{json, Value};
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use tauri::{AppHandle, Emitter};

fn tool_definitions() -> Value {
    json!([
        {"type":"function","function":{"name":"list_files","description":"List files and folders in the selected project. Use a relative path, or '.' for the project root.","parameters":{"type":"object","properties":{"path":{"type":"string","description":"Relative folder path, default '.'"}},"required":[]}}},
        {"type":"function","function":{"name":"read_file","description":"Read a text file from the selected project.","parameters":{"type":"object","properties":{"path":{"type":"string","description":"Relative file path"}},"required":["path"]}}},
        {"type":"function","function":{"name":"write_file","description":"Create or replace a text file inside the selected project. The parent folder must already exist.","parameters":{"type":"object","properties":{"path":{"type":"string","description":"Relative file path"},"content":{"type":"string","description":"Complete file contents"}},"required":["path","content"]}}},
        {"type":"function","function":{"name":"run_command","description":"Run a supported project check/build command in the selected project. Only supported commands are accepted; no shell is used.","parameters":{"type":"object","properties":{"command":{"type":"string","description":"One supported command, e.g. npm run build, cargo test, python -m unittest"}},"required":["command"]}}}
    ])
}

fn emit_activity(app: &AppHandle, activities: &mut Vec<Value>, kind: &str, message: &str, tool: Option<&str>, status: &str) {
    let event = json!({"kind":kind,"message":message,"tool":tool,"status":status});
    activities.push(event.clone());
    let _ = app.emit("scrap-agent-activity", event);
}

fn project_root(project: &str) -> Result<PathBuf, String> {
    if project.trim().is_empty() {
        return Err("Choose a project folder before asking SCRAP to edit code.".into());
    }
    let root = fs::canonicalize(project).map_err(|error| format!("Cannot open project folder: {error}"))?;
    if !root.is_dir() {
        return Err("The selected project path is not a folder.".into());
    }
    Ok(root)
}

fn relative_path(root: &Path, relative: &str) -> Result<PathBuf, String> {
    let supplied = Path::new(relative);
    if supplied.is_absolute() || supplied.components().any(|part| matches!(part, Component::ParentDir | Component::RootDir | Component::Prefix(_))) {
        return Err("Only relative paths inside the selected project are allowed.".into());
    }
    let joined = root.join(supplied);
    if joined.exists() {
        let canonical = fs::canonicalize(&joined).map_err(|error| error.to_string())?;
        if !canonical.starts_with(root) {
            return Err("That path resolves outside the selected project.".into());
        }
        Ok(canonical)
    } else {
        let parent = joined.parent().ok_or("Invalid file path")?;
        let canonical_parent = fs::canonicalize(parent).map_err(|_| "The parent folder must already exist.")?;
        if !canonical_parent.starts_with(root) {
            return Err("That path resolves outside the selected project.".into());
        }
        let name = joined.file_name().ok_or("Invalid file name")?;
        Ok(canonical_parent.join(name))
    }
}

fn execute_tool(root: &Path, name: &str, args: &Value) -> Result<String, String> {
    match name {
        "list_files" => {
            let relative = args.get("path").and_then(Value::as_str).unwrap_or(".");
            let folder = relative_path(root, relative)?;
            if !folder.is_dir() { return Err("The requested path is not a folder.".into()); }
            let mut entries = Vec::new();
            for entry in fs::read_dir(folder).map_err(|error| error.to_string())? {
                let entry = entry.map_err(|error| error.to_string())?;
                let kind = if entry.file_type().map_err(|error| error.to_string())?.is_dir() { "dir" } else { "file" };
                entries.push(format!("{} {}", kind, entry.file_name().to_string_lossy()));
            }
            entries.sort();
            Ok(if entries.is_empty() { "Folder is empty.".into() } else { entries.join("\n") })
        }
        "read_file" => {
            let relative = args.get("path").and_then(Value::as_str).ok_or("Missing path")?;
            let file = relative_path(root, relative)?;
            let metadata = fs::metadata(&file).map_err(|error| error.to_string())?;
            if !metadata.is_file() { return Err("The requested path is not a file.".into()); }
            if metadata.len() > 150_000 { return Err("File is larger than the 150 KB read limit.".into()); }
            fs::read_to_string(file).map_err(|error| format!("Could not read text file: {error}"))
        }
        "write_file" => {
            let relative = args.get("path").and_then(Value::as_str).ok_or("Missing path")?;
            let content = args.get("content").and_then(Value::as_str).ok_or("Missing content")?;
            if content.len() > 250_000 { return Err("File content is larger than the 250 KB write limit.".into()); }
            let file = relative_path(root, relative)?;
            fs::write(&file, content).map_err(|error| format!("Could not write file: {error}"))?;
            Ok(format!("Wrote {} bytes to {}.", content.len(), relative))
        }
        "run_command" => {
            let command_text = args.get("command").and_then(Value::as_str).ok_or("Missing command")?;
            let parts: Vec<&str> = command_text.split_whitespace().collect();
            if parts.is_empty() { return Err("Command cannot be empty.".into()); }
            let allowed = matches!(parts.as_slice(),
                ["npm", "run", "build"] | ["npm", "test"] |
                ["cargo", "check"] | ["cargo", "test"] |
                ["python", "-m", "unittest"] | ["python", "-m", "pytest"] |
                ["python3", "-m", "unittest"] | ["python3", "-m", "pytest"] |
                ["git", "status"] | ["git", "diff", "--stat"]
            );
            if !allowed {
                return Err("Command blocked. Supported commands: npm run build, npm test, cargo check, cargo test, python -m unittest, python -m pytest, git status, git diff --stat. No shell commands or arbitrary scripts are allowed in this build.".into());
            }
            let mut command = if parts[0] == "npm" {
                let mut npm = Command::new("cmd.exe");
                npm.args(["/C", "npm"]).args(&parts[1..]);
                npm
            } else {
                let mut executable = Command::new(parts[0]);
                executable.args(&parts[1..]);
                executable
            };
            let output = command.current_dir(root).output()
                .map_err(|error| format!("Could not start command: {error}"))?;
            let stdout = String::from_utf8_lossy(&output.stdout);
            let stderr = String::from_utf8_lossy(&output.stderr);
            let result = format!("Exit code: {}\n\n{}{}", output.status.code().unwrap_or(-1), stdout, stderr);
            Ok(result.chars().take(18_000).collect())
        }
        _ => Err(format!("Unknown tool: {name}"))
    }
}

#[tauri::command(rename_all = "camelCase")]
pub async fn send_message(
    app: AppHandle,
    server_url: String,
    token: String,
    model: String,
    project_path: String,
    messages: Vec<Value>,
) -> Result<Value, String> {
    let root = project_root(&project_path)?;
    let base = server_url.trim().trim_end_matches('/');
    if !(base.starts_with("http://") || base.starts_with("https://")) {
        return Err("Server URL must start with http:// or https://".into());
    }
    let client = reqwest::Client::builder().timeout(std::time::Duration::from_secs(600))
        .build().map_err(|error| error.to_string())?;
    let mut activities = Vec::new();
    emit_activity(&app, &mut activities, "status", "Connecting to the SCRAP server…", None, "running");

    let mut request = client.get(format!("{base}/v1/capabilities"));
    if !token.trim().is_empty() { request = request.header("X-SCRAP-Token", token.trim()); }
    let capabilities = request.send().await.map_err(|error| format!("Cannot reach SCRAP server: {error}"))?;
    if capabilities.status().as_u16() == 404 {
        // Older SCRAP servers do not expose capability discovery. Verify the
        // compatible model endpoint instead of rejecting an otherwise usable server.
        let mut fallback = client.get(format!("{base}/v1/models"));
        if !token.trim().is_empty() { fallback = fallback.header("X-SCRAP-Token", token.trim()); }
        let legacy = fallback.send().await.map_err(|error| format!("Cannot reach SCRAP server: {error}"))?;
        if !legacy.status().is_success() {
            return Err(format!("SCRAP server rejected the connection ({}). Check the server URL and token.", legacy.status()));
        }
        let _ = legacy.json::<Value>().await.map_err(|error| format!("Invalid SCRAP models response: {error}"))?;
    } else if !capabilities.status().is_success() {
        return Err(format!("SCRAP server rejected the connection ({}). Check the server URL and token.", capabilities.status()));
    } else {
        let _ = capabilities.json::<Value>().await.map_err(|error| format!("Invalid server capabilities response: {error}"))?;
    }

    let mut conversation = vec![json!({
        "role":"system",
        "content": format!(
            "You are SCRAP, a local-first coding agent. The selected project folder is: {}. You MUST inspect the project with list_files and read relevant files before making assumptions. Use the provided tools to do real work. Never claim a file was changed, a command ran, or a test passed unless its tool result confirms it. Make focused changes, preserve existing style, and explain what changed. Do not invent tool names. Available tools are exactly list_files, read_file, write_file, run_command. Paths must be relative to the project root. Only run supported build/test commands. If a tool fails, explain the failure and adapt. Keep the user informed through tool activity.",
            root.display()
        )
    })];
    conversation.extend(messages.into_iter().filter(|message| message.get("role").and_then(Value::as_str) != Some("system")));

    for step in 0..12 {
        emit_activity(&app, &mut activities, "status", &format!("Agent step {}/12 · asking the model", step + 1), None, "running");
        let mut request = client.post(format!("{base}/v1/ollama/chat"))
            .json(&json!({"model":model,"messages":conversation,"tools":tool_definitions(),"stream":false}));
        if !token.trim().is_empty() { request = request.header("X-SCRAP-Token", token.trim()); }
        let response = request.send().await.map_err(|error| format!("Chat request failed: {error}"))?;
        let status = response.status();
        let body = response.json::<Value>().await.map_err(|error| format!("Invalid model response: {error}"))?;
        if !status.is_success() {
            return Err(body.get("detail").and_then(Value::as_str).unwrap_or("The SCRAP server returned an error.").to_string());
        }
        let assistant_message = body.get("message").cloned().ok_or("Ollama response did not contain a message")?;
        let calls = assistant_message.get("tool_calls").and_then(Value::as_array).cloned().unwrap_or_default();
        conversation.push(assistant_message.clone());

        if calls.is_empty() {
            let content = assistant_message.get("content").and_then(Value::as_str).unwrap_or("").to_string();
            emit_activity(&app, &mut activities, "status", "Turn completed.", None, "success");
            return Ok(json!({"content":content,"activities":activities}));
        }

        for call in calls {
            let function = call.get("function").ok_or("Malformed tool call: missing function")?;
            let name = function.get("name").and_then(Value::as_str).ok_or("Malformed tool call: missing name")?;
            let args = function.get("arguments").cloned().unwrap_or_else(|| json!({}));
            emit_activity(&app, &mut activities, "tool", &format!("Using {name}"), Some(name), "running");
            let result = match execute_tool(&root, name, &args) {
                Ok(output) => {
                    emit_activity(&app, &mut activities, "tool", &format!("{name} completed"), Some(name), "success");
                    output
                }
                Err(error) => {
                    emit_activity(&app, &mut activities, "tool", &format!("{name} failed: {error}"), Some(name), "error");
                    format!("Tool error: {error}")
                }
            };
            conversation.push(json!({"role":"tool","tool_name":name,"content":result}));
        }
    }

    emit_activity(&app, &mut activities, "status", "Stopped after the 12-step safety limit.", None, "warning");
    Ok(json!({
        "content":"I reached the 12-step limit for this turn. Review the activity above and ask me to continue if more work is needed.",
        "activities":activities
    }))
}

#[tauri::command(rename_all = "camelCase")]
pub async fn get_server_models(server_url: String, token: String) -> Result<Value, String> {
    let base = server_url.trim().trim_end_matches('/');
    let client = reqwest::Client::new();
    let mut request = client.get(format!("{base}/v1/models/details"));
    if !token.trim().is_empty() { request = request.header("X-SCRAP-Token", token.trim()); }
    let mut response = request.send().await.map_err(|error| format!("Cannot reach SCRAP server: {error}"))?;

    if response.status().as_u16() == 404 {
        let mut fallback = client.get(format!("{base}/v1/models"));
        if !token.trim().is_empty() { fallback = fallback.header("X-SCRAP-Token", token.trim()); }
        response = fallback.send().await.map_err(|error| format!("Cannot reach SCRAP server: {error}"))?;
    }

    let status = response.status();
    let body = response.json::<Value>().await.map_err(|error| error.to_string())?;
    if !status.is_success() {
        return Err(body.get("detail").and_then(Value::as_str).unwrap_or("Could not load models").to_string());
    }

    let models = body.get("models").and_then(Value::as_array).cloned().unwrap_or_default();
    let normalized = models.into_iter().map(|model| {
        if let Some(name) = model.as_str() {
            json!({"name":name})
        } else {
            model
        }
    }).collect::<Vec<Value>>();

    Ok(json!({"models":normalized,"default":body.get("default").cloned().unwrap_or(Value::Null)}))
}
