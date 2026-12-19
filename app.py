import json
import os
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from tkinter import filedialog, messagebox, ttk

from dependency_manager import (
    DependencyInstallationError,
    install_project_dependencies,
    resolve_python_command,
)

APP_VERSION = "2.1.0"

# The default local API endpoints used by each supported runtime.
# Override these with environment variables if your server uses another port.
LLM_PROVIDERS = {
    "llama.cpp": {
        "base_url": os.environ.get(
            "ARB_LLAMA_CPP_URL", "http://127.0.0.1:9931/v1"
        ),
    },
    "LM Studio": {
        "base_url": os.environ.get(
            "ARB_LM_STUDIO_URL", "http://127.0.0.1:1234/v1"
        ),
    },
    "KoboldCpp": {
        "base_url": os.environ.get(
            "ARB_KOBOLDCPP_URL", "http://127.0.0.1:5001/v1"
        ),
    },
}

# ARB displays these friendly names but sends the exact model identifier
# returned by the selected local server.
TARGET_MODELS = {
    "Qwen3-Coder-30B-A3B-Instruct": ("qwen3coder30ba3binstruct",),
    "Qwen3.8-27B": ("qwen3827b",),
    "Qwen3-Coder-Next 80B-A3B": ("qwen3codernext",),
}

model_api_ids = {}

workspace_dir = os.path.abspath(
    os.path.join(os.path.expanduser("~"), "ARB_Workspace")
)
os.makedirs(workspace_dir, exist_ok=True)

undo_history = []


root = tk.Tk()
root.title("ARB Universal IDE v" + APP_VERSION)
root.geometry("1280x800")
root.configure(bg="#1e1e1e")

top_bar = tk.Frame(root, bg="#252526", height=46)
top_bar.pack(fill=tk.X)
top_bar.pack_propagate(False)

main_frame = tk.Frame(root, bg="#1e1e1e")
main_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)

sidebar = tk.Frame(main_frame, bg="#252526", width=210)
sidebar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
sidebar.pack_propagate(False)

editor = tk.Frame(main_frame, bg="#252526")
editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

terminal_frame = tk.Frame(main_frame, bg="#252526", width=360)
terminal_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
terminal_frame.pack_propagate(False)


tk.Label(
    top_bar,
    text="LLM:",
    fg="#aaaaaa",
    bg="#252526",
).pack(side=tk.LEFT, padx=(10, 4))

llm_var = tk.StringVar(value="llama.cpp")
llm_dropdown = ttk.Combobox(
    top_bar,
    textvariable=llm_var,
    state="readonly",
    width=14,
    values=tuple(LLM_PROVIDERS),
)
llm_dropdown.pack(side=tk.LEFT)

tk.Label(
    top_bar,
    text="Model:",
    fg="#aaaaaa",
    bg="#252526",
).pack(side=tk.LEFT, padx=(10, 4))

model_var = tk.StringVar(value="No supported model loaded")
model_dropdown = ttk.Combobox(
    top_bar,
    textvariable=model_var,
    state="disabled",
    width=29,
    values=(),
)
model_dropdown.pack(side=tk.LEFT)

refresh_models_button = tk.Button(
    top_bar,
    text="Refresh",
    bg="#333333",
    fg="#ffffff",
    relief=tk.FLAT,
)
refresh_models_button.pack(side=tk.LEFT, padx=4)

tk.Label(
    top_bar,
    text="Language:",
    fg="#aaaaaa",
    bg="#252526",
).pack(side=tk.LEFT, padx=(10, 4))

language_var = tk.StringVar(value="Python")
language_dropdown = ttk.Combobox(
    top_bar,
    textvariable=language_var,
    state="readonly",
    width=13,
    values=("Python", "C", "C++", "C#", "Java",
            "JavaScript", "TypeScript", "HTML & CSS"),
)
language_dropdown.pack(side=tk.LEFT)

auto_fix_var = tk.BooleanVar(value=True)
tk.Checkbutton(
    top_bar,
    text="Auto-Fix Errors",
    variable=auto_fix_var,
    fg="#cccccc",
    bg="#252526",
    selectcolor="#1e1e1e",
    activebackground="#252526",
).pack(side=tk.LEFT, padx=(10, 5))


sidebar_header = tk.Frame(sidebar, bg="#252526")
sidebar_header.pack(fill=tk.X, padx=8, pady=8)

tk.Label(
    sidebar_header,
    text="WORKSPACE FILES",
    fg="#bbbbbb",
    bg="#252526",
    font=("Segoe UI", 9, "bold"),
).pack(side=tk.LEFT)

file_listbox = tk.Listbox(
    sidebar,
    bg="#252526",
    fg="#e0e0e0",
    selectbackground="#094771",
    selectforeground="#ffffff",
    borderwidth=0,
    highlightthickness=0,
    font=("Consolas", 10),
)
file_listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

open_folder_button = tk.Button(
    sidebar,
    text="Open Folder",
    bg="#0e639c",
    fg="#ffffff",
    relief=tk.FLAT,
    pady=5,
)
open_folder_button.pack(fill=tk.X, padx=8, pady=(0, 5))

undo_button = tk.Button(
    sidebar,
    text="Undo AI Edit",
    bg="#333333",
    fg="#ffffff",
    relief=tk.FLAT,
    pady=5,
    state=tk.DISABLED,
)
undo_button.pack(fill=tk.X, padx=8, pady=(0, 8))


tk.Label(
    editor,
    text="Describe what you want to build:",
    fg="#bbbbbb",
    bg="#252526",
).pack(anchor="w", padx=10, pady=(8, 4))

prompt_text = tk.Text(
    editor,
    height=7,
    bg="#1e1e1e",
    fg="#e0e0e0",
    insertbackground="#ffffff",
    font=("Segoe UI", 11),
    borderwidth=0,
    padx=10,
    pady=10,
)
prompt_text.pack(fill=tk.X, padx=10)

generate_button = tk.Button(
    editor,
    text="Generate && Run",
    bg="#0e639c",
    fg="#ffffff",
    relief=tk.FLAT,
    pady=8,
    font=("Segoe UI", 10, "bold"),
)
generate_button.pack(fill=tk.X, padx=10, pady=10)

save_status_var = tk.StringVar(
    value="Your generated files are saved automatically in the workspace."
)
save_status_label = tk.Label(
    editor,
    textvariable=save_status_var,
    fg="#9cdcfe",
    bg="#252526",
    anchor="w",
    justify=tk.LEFT,
    wraplength=760,
    font=("Segoe UI", 9),
)
save_status_label.pack(fill=tk.X, padx=12, pady=(0, 8))


def update_save_status(message, success=False):
    save_status_var.set(message)
    save_status_label.configure(
        fg="#4ec9b0" if success else "#dcdcaa"
    )

tk.Label(
    editor,
    text="Generated code:",
    fg="#bbbbbb",
    bg="#252526",
).pack(anchor="w", padx=10, pady=(4, 4))

code_text = tk.Text(
    editor,
    bg="#181818",
    fg="#d4d4d4",
    insertbackground="#ffffff",
    font=("Consolas", 11),
    borderwidth=0,
    padx=10,
    pady=10,
    wrap=tk.NONE,
)
code_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))


terminal_header = tk.Frame(terminal_frame, bg="#252526")
terminal_header.pack(fill=tk.X, padx=8, pady=8)

tk.Label(
    terminal_header,
    text="OUTPUT",
    fg="#bbbbbb",
    bg="#252526",
    font=("Segoe UI", 9, "bold"),
).pack(side=tk.LEFT)

clear_terminal_button = tk.Button(
    terminal_header,
    text="Clear",
    bg="#333333",
    fg="#ffffff",
    relief=tk.FLAT,
)
clear_terminal_button.pack(side=tk.RIGHT)

terminal_text = tk.Text(
    terminal_frame,
    bg="#181818",
    fg="#d4d4d4",
    font=("Consolas", 10),
    borderwidth=0,
    padx=8,
    pady=8,
    wrap=tk.WORD,
)
terminal_text.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))


def write_terminal(text):
    def append():
        terminal_text.configure(state=tk.NORMAL)
        terminal_text.insert(tk.END, text)
        terminal_text.see(tk.END)

    root.after(0, append)


def reset_ui():
    root.after(
        0,
        lambda: generate_button.config(
            state=tk.NORMAL,
            text="Generate && Run",
        ),
    )


def safe_workspace_path(relative_path):
    if not isinstance(relative_path, str):
        return None

    clean_path = relative_path.strip()
    if (
        clean_path.startswith(("/", "\\"))
        or os.path.isabs(clean_path)
        or os.path.splitdrive(clean_path)[0]
    ):
        return None

    clean_path = clean_path.replace("/", os.sep).replace("\\", os.sep)

    full_path = os.path.abspath(
        os.path.join(workspace_dir, os.path.normpath(clean_path))
    )
    workspace = os.path.abspath(workspace_dir)

    try:
        if os.path.commonpath((workspace, full_path)) != workspace:
            return None
    except ValueError:
        return None

    return full_path


def refresh_file_tree():
    file_listbox.delete(0, tk.END)
    os.makedirs(workspace_dir, exist_ok=True)

    for base_directory, directories, filenames in os.walk(workspace_dir):
        directories[:] = [
            directory
            for directory in directories
            if not directory.startswith(".")
            and directory not in {
                "__pycache__",
                "node_modules",
                "bin",
                "obj",
            }
        ]

        for filename in sorted(filenames):
            full_path = os.path.join(base_directory, filename)
            relative_path = os.path.relpath(full_path, workspace_dir)
            file_listbox.insert(tk.END, relative_path)


def open_workspace_folder():
    global workspace_dir

    selected_directory = filedialog.askdirectory(
        initialdir=workspace_dir,
        title="Select Project Workspace",
    )

    if selected_directory:
        workspace_dir = os.path.abspath(selected_directory)
        refresh_file_tree()
        write_terminal(
            "Switched workspace to: "
            + workspace_dir
            + "\n"
        )


def open_selected_file(event=None):
    selection = file_listbox.curselection()
    if not selection:
        return

    relative_path = file_listbox.get(selection[0])
    full_path = safe_workspace_path(relative_path)

    if not full_path:
        return

    try:
        with open(full_path, "r", encoding="utf-8",
                  errors="replace") as file_handle:
            content = file_handle.read()

        code_text.delete("1.0", tk.END)
        code_text.insert("1.0", content)
    except OSError as error:
        write_terminal("Could not open file: " + str(error) + "\n")


def save_workspace_snapshot(relative_paths):
    snapshot = {}

    for relative_path in relative_paths:
        full_path = safe_workspace_path(relative_path)

        if full_path and os.path.isfile(full_path):
            with open(full_path, "r", encoding="utf-8",
                      errors="replace") as file_handle:
                snapshot[relative_path] = file_handle.read()
        else:
            snapshot[relative_path] = None

    undo_history.append(snapshot)
    root.after(0, lambda: undo_button.config(state=tk.NORMAL))


def undo_last_edit():
    if not undo_history:
        messagebox.showinfo(
            "Nothing to Undo",
            "No previous AI file changes to revert.",
        )
        return

    snapshot = undo_history.pop()

    for relative_path, old_content in snapshot.items():
        full_path = safe_workspace_path(relative_path)

        if not full_path:
            continue

        if old_content is None:
            if os.path.isfile(full_path):
                os.remove(full_path)
        else:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as file_handle:
                file_handle.write(old_content)

    refresh_file_tree()
    write_terminal("Reverted the last AI file edit.\n")

    if not undo_history:
        undo_button.config(state=tk.DISABLED)


def parse_multi_file_output(raw_text, default_filename):
    pattern = re.compile(
        r"===FILE:\s*(.+?)\s*===\r?\n"
        r"(.*?)"
        r"(?=\r?\n===FILE:|\Z)",
        re.DOTALL,
    )

    matches = pattern.findall(raw_text)
    generated_files = {}

    for filename, content in matches:
        filename = filename.strip().replace("\\", "/")
        content = re.sub(
            r"^```[a-zA-Z0-9_+-]*\s*\n|```$",
            "",
            content.strip(),
            flags=re.MULTILINE,
        ).strip()

        if filename:
            generated_files[filename] = content

    if not generated_files:
        content = re.sub(
            r"^```[a-zA-Z0-9_+-]*\s*\n|```$",
            "",
            raw_text.strip(),
            flags=re.MULTILINE,
        ).strip()
        generated_files[default_filename] = content

    return generated_files


def _llm_request_headers():
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("ARB_LLM_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    return headers


def fetch_external_models(llm_name):
    provider = LLM_PROVIDERS.get(llm_name)
    if not provider:
        return [], "Unsupported LLM provider: " + str(llm_name)

    url = provider["base_url"].rstrip("/") + "/models"
    discovery_headers = _llm_request_headers()
    discovery_headers["Accept"] = "application/json"
    request = urllib.request.Request(
        url,
        headers=discovery_headers,
    )

    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))

        model_items = data.get("data", [])
        model_ids = []
        for item in model_items:
            if isinstance(item, dict) and item.get("id"):
                model_ids.append(str(item["id"]))
        return model_ids, None

    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        return [], "HTTP " + str(error.code) + ": " + (detail or error.reason)
    except (
        OSError,
        urllib.error.URLError,
        json.JSONDecodeError,
        TimeoutError,
    ) as error:
        return [], str(error)


def _normalized_model_id(value):
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def _apply_model_discovery(provider_name, available_ids, connection_error):
    # Ignore late responses if the user has switched to another runtime.
    if llm_var.get() != provider_name:
        return

    model_api_ids.clear()

    for display_name, aliases in TARGET_MODELS.items():
        normalized_aliases = tuple(
            _normalized_model_id(alias) for alias in aliases
        )
        for model_id in available_ids:
            normalized_id = _normalized_model_id(model_id)
            if any(alias in normalized_id for alias in normalized_aliases):
                model_api_ids[display_name] = model_id
                break

    model_names = list(model_api_ids)
    model_dropdown["values"] = model_names

    if model_names:
        model_dropdown.configure(state="readonly")
        if model_var.get() not in model_names:
            model_var.set(model_names[0])
        write_terminal(
            "Connected to " + provider_name + ". Found supported model(s): "
            + ", ".join(model_names) + "\n"
        )
    else:
        model_dropdown.configure(state="disabled")
        model_var.set("No supported model loaded")
        if connection_error:
            write_terminal(
                "Could not read models from " + provider_name + ": "
                + connection_error + "\n"
            )
        else:
            write_terminal(
                "Connected to " + provider_name
                + ", but none of the three supported Qwen models is loaded.\n"
                "Load one of the supported models in the runtime and click Refresh.\n"
            )


def sync_model_dropdown(event=None):
    provider_name = llm_var.get()
    model_dropdown.configure(state="disabled")
    model_var.set("Checking " + provider_name + "...")
    write_terminal("Checking the " + provider_name + " local model server...\n")

    def discover_in_background():
        available_ids, connection_error = fetch_external_models(provider_name)
        root.after(
            0,
            lambda: _apply_model_discovery(
                provider_name,
                available_ids,
                connection_error,
            ),
        )

    threading.Thread(
        target=discover_in_background,
        daemon=True,
    ).start()


def build_workspace_context(maximum_characters=6000):
    allowed_extensions = {
        ".py",
        ".c",
        ".cpp",
        ".h",
        ".cs",
        ".java",
        ".js",
        ".ts",
        ".html",
        ".css",
        ".json",
    }

    chunks = []
    total_characters = 0

    for base_directory, directories, filenames in os.walk(workspace_dir):
        directories[:] = [
            directory
            for directory in directories
            if not directory.startswith(".")
            and directory not in {
                "__pycache__",
                "node_modules",
                "bin",
                "obj",
            }
        ]

        for filename in sorted(filenames):
            extension = os.path.splitext(filename)[1].lower()

            if extension not in allowed_extensions:
                continue

            full_path = os.path.join(base_directory, filename)
            relative_path = os.path.relpath(full_path, workspace_dir)

            try:
                with open(full_path, "r", encoding="utf-8",
                          errors="replace") as file_handle:
                    content = file_handle.read()

                chunk = (
                    "--- EXISTING FILE: "
                    + relative_path
                    + " ---\n"
                    + content
                    + "\n"
                )

                if total_characters + len(chunk) > maximum_characters:
                    break

                chunks.append(chunk)
                total_characters += len(chunk)

            except OSError:
                continue

    return "\n".join(chunks)


def generate(messages, provider_name, selected_model_id):
    provider = LLM_PROVIDERS.get(provider_name)
    if not provider:
        raise ValueError("Unsupported LLM provider: " + str(provider_name))
    if not selected_model_id:
        raise RuntimeError(
            "No supported model is selected. Start the LLM server, load a Qwen model, "
            "and click Refresh."
        )

    payload = {
        "model": selected_model_id,
        "messages": messages,
        "temperature": 0.2,
        "stream": False,
    }

    request = urllib.request.Request(
        provider["base_url"].rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=_llm_request_headers(),
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            "LLM request failed with HTTP " + str(error.code) + ": "
            + (detail or error.reason)
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(
            "Could not connect to " + provider_name + ": " + str(error.reason)
        ) from error

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError(
            "The LLM server returned an unexpected chat-completion response."
        ) from error

    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("The LLM server returned an empty response.")
    return content.strip()


def check_toolchain(language):
    checks = {
        "Python": sys.executable,
        "C": "gcc",
        "C++": "g++",
        "C#": "dotnet",
        "Java": "javac",
        "JavaScript": "node",
        "TypeScript": "npx",
        "HTML & CSS": None,
    }

    executable = checks.get(language)

    if executable and shutil.which(executable) is None:
        return (
            False,
            language
            + " toolchain not found: "
            + executable,
        )

    return True, ""


def execute_program(language, entry_file, source_code, generated_files=None):
    timeout_seconds = 25

    try:
        if language == "Python":
            project_files = generated_files or {entry_file: source_code}
            try:
                python_command = resolve_python_command()
                install_project_dependencies(
                    workspace_dir,
                    project_files,
                    output_callback=write_terminal,
                    python_command=python_command,
                )
            except DependencyInstallationError as error:
                return "", "Python setup failed:\n" + str(error), 1

            result = subprocess.run(
                python_command + [entry_file],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "C":
            binary = os.path.join(
                workspace_dir,
                "output_c" + (".exe" if os.name == "nt" else ""),
            )
            compile_result = subprocess.run(
                ["gcc", entry_file, "-o", binary],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )

            if compile_result.returncode != 0:
                return (
                    "",
                    "GCC Error:\n" + compile_result.stderr,
                    compile_result.returncode,
                )

            result = subprocess.run(
                [binary],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "C++":
            binary = os.path.join(
                workspace_dir,
                "output_cpp" + (".exe" if os.name == "nt" else ""),
            )
            compile_result = subprocess.run(
                ["g++", entry_file, "-o", binary],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )

            if compile_result.returncode != 0:
                return (
                    "",
                    "G++ Error:\n" + compile_result.stderr,
                    compile_result.returncode,
                )

            result = subprocess.run(
                [binary],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "C#":
            project_directory = os.path.join(
                workspace_dir,
                "arb_cs_proj",
            )
            os.makedirs(project_directory, exist_ok=True)

            shutil.copyfile(
                os.path.join(workspace_dir, entry_file),
                os.path.join(project_directory, "Program.cs"),
            )

            result = subprocess.run(
                ["dotnet", "run", "--project", project_directory],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "Java":
            compile_result = subprocess.run(
                ["javac", entry_file],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )

            if compile_result.returncode != 0:
                return (
                    "",
                    "Javac Error:\n" + compile_result.stderr,
                    compile_result.returncode,
                )

            class_name = os.path.splitext(
                os.path.basename(entry_file)
            )[0]

            result = subprocess.run(
                ["java", class_name],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "JavaScript":
            result = subprocess.run(
                ["node", entry_file],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "TypeScript":
            npx_command = (
                "npx.cmd"
                if os.name == "nt"
                else "npx"
            )
            result = subprocess.run(
                [npx_command, "-y", "tsx", entry_file],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return (
                result.stdout,
                result.stderr,
                result.returncode,
            )

        if language == "HTML & CSS":
            absolute_html_path = os.path.abspath(
                os.path.join(workspace_dir, entry_file)
            )
            webbrowser.open(
                "file://" + absolute_html_path
            )
            return (
                "Opened "
                + absolute_html_path
                + " in browser.",
                "",
                0,
            )

    except subprocess.TimeoutExpired:
        return (
            "",
            "Timed out after "
            + str(timeout_seconds)
            + " seconds.",
            1,
        )
    except OSError as error:
        return "", str(error), 1

    return "", "Unsupported language: " + language, 1


def generation_worker(user_prompt, target_language, provider_name, selected_model_id, auto_fix_enabled):
    files_saved = False
    try:
        toolchain_available, toolchain_error = (
            check_toolchain(target_language)
        )

        if not toolchain_available:
            write_terminal("\n" + toolchain_error + "\n")
            root.after(
                0,
                lambda message=toolchain_error: update_save_status(message),
            )
            reset_ui()
            return

        extensions = {
            "Python": ".py",
            "C": ".c",
            "C++": ".cpp",
            "C#": ".cs",
            "Java": ".java",
            "JavaScript": ".js",
            "TypeScript": ".ts",
            "HTML & CSS": ".html",
        }

        default_extension = extensions[target_language]
        workspace_context = build_workspace_context()

        system_prompt = (
            "You are an expert software programmer. "
            "Return only runnable source code. "
            "Use this exact format for each file:\n"
            "===FILE: relative/path===\n"
            "file contents\n"
            "For Python projects, if any third-party package is used, include a "
            "requirements.txt file containing the correct PyPI distribution names. "
            "Do not include Python standard-library modules in requirements.txt. "
            "Do not create requirements.txt when no third-party packages are needed.\n"
            "Do not use Markdown code fences."
        )

        user_prompt_full = (
            "Target language: "
            + target_language
            + "\n"
            "Instruction:\n"
            + user_prompt
            + "\n\n"
            "Existing workspace:\n"
            + workspace_context
        )

        raw_output = generate([
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": user_prompt_full,
            },
        ], provider_name, selected_model_id)

        generated_files = parse_multi_file_output(
            raw_output,
            "main" + default_extension,
        )

        safe_generated_files = {}

        for relative_path, content in generated_files.items():
            full_path = safe_workspace_path(relative_path)

            if full_path:
                safe_generated_files[relative_path] = content
            else:
                write_terminal(
                    "Skipped unsafe path: "
                    + relative_path
                    + "\n"
                )

        if not safe_generated_files:
            raise ValueError(
                "The model did not provide a valid output file."
            )

        save_workspace_snapshot(
            list(safe_generated_files)
        )

        written_files = []

        for relative_path, content in safe_generated_files.items():
            full_path = safe_workspace_path(relative_path)

            if not full_path:
                continue

            os.makedirs(
                os.path.dirname(full_path),
                exist_ok=True,
            )

            with open(full_path, "w", encoding="utf-8") as file_handle:
                file_handle.write(content)

            written_files.append(relative_path)

        if not written_files:
            raise RuntimeError("No project files were written to the workspace.")

        files_saved = True
        saved_message = (
            "✓ Project saved successfully: "
            + str(len(written_files))
            + " file(s) in "
            + workspace_dir
        )
        root.after(
            0,
            lambda message=saved_message: update_save_status(message, success=True),
        )
        write_terminal("\n" + saved_message + "\n")
        write_terminal("Saved files: " + ", ".join(written_files) + "\n")

        initial_code = next(
            (
                content
                for filename, content in safe_generated_files.items()
                if filename.lower().endswith(default_extension)
            ),
            next(iter(safe_generated_files.values())),
        )

        def update_editor_and_files():
            code_text.delete("1.0", tk.END)
            code_text.insert("1.0", initial_code)
            refresh_file_tree()

        root.after(0, update_editor_and_files)

        entry_file = next(
            (
                filename
                for filename in written_files
                if filename.lower().endswith(default_extension)
            ),
            written_files[0],
        )

        if target_language == "Java":
            public_class_match = re.search(
                r"public\s+class\s+(\w+)",
                safe_generated_files.get(entry_file, ""),
            )

            if public_class_match:
                class_name = public_class_match.group(1)
                old_path = safe_workspace_path(entry_file)
                new_relative_path = class_name + ".java"
                new_path = safe_workspace_path(new_relative_path)

                if old_path and new_path:
                    os.makedirs(
                        os.path.dirname(new_path),
                        exist_ok=True,
                    )
                    os.replace(old_path, new_path)
                    entry_file = new_relative_path

        write_terminal("\nRunning " + entry_file + "...\n")

        stdout, stderr, return_code = execute_program(
            target_language,
            entry_file,
            safe_generated_files.get(entry_file, ""),
            generated_files=safe_generated_files,
        )

        if stdout:
            write_terminal(stdout)

        if stderr:
            write_terminal(stderr)

        write_terminal(
            "\nExit code: "
            + str(return_code)
            + "\n"
        )

        if return_code != 0 and auto_fix_enabled:
            for retry_number in range(2):
                fix_prompt = (
                    "Fix the following "
                    + target_language
                    + " error. "
                    "Preserve runnable code and return every "
                    "file using ===FILE: path=== blocks.\n\n"
                    "Error:\n"
                    + stderr
                    + "\n\nCode:\n"
                    + safe_generated_files.get(
                        entry_file,
                        next(
                            (content for filename, content in safe_generated_files.items()
                             if filename.lower().endswith(default_extension)),
                            "",
                        ),
                    )
                )

                fixed_output = generate([
                    {
                        "role": "system",
                        "content": system_prompt,
                    },
                    {
                        "role": "user",
                        "content": fix_prompt,
                    },
                ], provider_name, selected_model_id)

                fixed_files = parse_multi_file_output(
                    fixed_output,
                    entry_file,
                )

                for relative_path, content in fixed_files.items():
                    full_path = safe_workspace_path(relative_path)

                    if not full_path:
                        write_terminal("Skipped unsafe Auto-Fix path: " + relative_path + "\n")
                        continue

                    os.makedirs(
                        os.path.dirname(full_path),
                        exist_ok=True,
                    )

                    with open(full_path, "w", encoding="utf-8") as file_handle:
                        file_handle.write(content)
                    safe_generated_files[relative_path] = content

                if entry_file not in fixed_files:
                    matching_files = [
                        name for name in fixed_files
                        if name.lower().endswith(default_extension)
                    ]
                    if matching_files:
                        entry_file = matching_files[0]

                fixed_source = fixed_files.get(
                    entry_file,
                    next(iter(fixed_files.values()), ""),
                )
                root.after(0, refresh_file_tree)

                stdout, stderr, return_code = execute_program(
                    target_language,
                    entry_file,
                    fixed_source,
                    generated_files=safe_generated_files,
                )

                if stdout:
                    write_terminal(stdout)

                if stderr:
                    write_terminal(stderr)

                write_terminal(
                    "\nRetry "
                    + str(retry_number + 1)
                    + " exit code: "
                    + str(return_code)
                    + "\n"
                )

                if return_code == 0:
                    break

    except (
        OSError,
        subprocess.SubprocessError,
        DependencyInstallationError,
        RuntimeError,
        ValueError,
        TimeoutError,
    ) as error:
        error_message = str(error)
        write_terminal(
            "\nOperational Error:\n"
            + error_message
            + "\n"
        )
        if not files_saved:
            root.after(
                0,
                lambda: update_save_status(
                    "Project files were not saved. See the output panel for details."
                ),
            )
        else:
            root.after(
                0,
                lambda: update_save_status(
                    "✓ Project files are saved. See the output panel for the run error.",
                    success=True,
                ),
            )
    finally:
        reset_ui()


def start_generation(event=None):
    prompt = prompt_text.get("1.0", tk.END).strip()

    if not prompt:
        messagebox.showwarning(
            "Missing instruction",
            "Describe what you want to build.",
        )
        return

    provider_name = llm_var.get()
    model_label = model_var.get()
    selected_model_id = model_api_ids.get(model_label)

    if not selected_model_id:
        messagebox.showwarning(
            "No supported model selected",
            "Start one of the supported local LLM applications, load a Qwen model, "
            "and click Refresh before generating.",
        )
        return

    target_language = language_var.get()
    auto_fix_enabled = auto_fix_var.get()

    generate_button.config(
        state=tk.DISABLED,
        text="Working...",
    )

    update_save_status("Generating project files...")
    write_terminal(
        "Generating "
        + target_language
        + " code with "
        + provider_name
        + " / "
        + model_label
        + "...\n"
    )

    threading.Thread(
        target=generation_worker,
        args=(
            prompt,
            target_language,
            provider_name,
            selected_model_id,
            auto_fix_enabled,
        ),
        daemon=True,
    ).start()


llm_dropdown.bind(
    "<<ComboboxSelected>>",
    sync_model_dropdown,
)
refresh_models_button.config(
    command=sync_model_dropdown,
)
open_folder_button.config(command=open_workspace_folder)
undo_button.config(command=undo_last_edit)
file_listbox.bind(
    "<<ListboxSelect>>",
    open_selected_file,
)
generate_button.config(command=start_generation)
clear_terminal_button.config(
    command=lambda: terminal_text.delete("1.0", tk.END)
)

refresh_file_tree()
root.after(250, sync_model_dropdown)
root.mainloop()
