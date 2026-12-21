<head>
  <meta name="description" content="Turn plain-English instructions into runnable, multi-file projects with a local LLM.">
  <link rel="icon" href="/arb-universal-ide/icon/arb_icon.ico" type="image/x-icon" />
  <link rel="icon" href="/arb-universal-ide/icon/arb_icon.png" type="image/png" sizes="192x192" />
  <link rel="shortcut icon" href="/arb-universal-ide/icon/arb_icon.ico" type="image/x-icon" /> 
  <meta name="google-site-verification" content="QWLNZMXZHmmurB7yyCFVI_cI5j7dQTzCpKcmRLzKqLo" />
</head>

# ARB Universal IDE v2.1.0

**Turn plain-English instructions into runnable, multi-file projects with a local LLM.**

ARB Universal IDE is a desktop coding workspace that generates, saves, runs and repairs projects across eight languages. It connects to a local model server instead of bundling or downloading a model inside the IDE.

- **Website:** https://arb-universal-ide.vercel.app
- **GitHub:** https://github.com/aaravroybhattacharya-sketch/arb-universal-ide
- **Releases:** https://github.com/aaravroybhattacharya-sketch/arb-universal-ide/releases
- **PyPI:** https://pypi.org/project/arb-universal-ide/
- **SourceForge** https://sourceforge.net/projects/arb-universal-ide
---

## What's new in v2.1.0

- **Three local LLM runtimes:** llama.cpp, LM Studio and KoboldCpp, accessed through their OpenAI-compatible chat-completions APIs.
- **Qwen model discovery:** ARB detects the supported Qwen models exposed by the selected runtime and uses the exact model ID returned by that server.
- **Supported models:** Qwen3-Coder-30B-A3B-Instruct, Qwen3.8-27B and Qwen3-Coder-Next (80B total / 3B active).
- **Automatic Python dependencies:** `requirements.txt` is used when the generated project provides one. Otherwise, ARB scans generated Python files with Python's AST parser and maps common import names to their PyPI distribution names.
- **Clear save confirmation:** the interface and output panel confirm how many files were saved and show the workspace path.
- **Multi-file workspaces:** open an existing project folder, use its source files as context, and generate or update multiple files.
- **Self-healing Auto-Fix:** ARB can submit execution errors to the selected model and save a corrected version.
- **Eight supported languages:** Python, C, C++, C#, Java, JavaScript, TypeScript, and HTML & CSS.

## Requirements

- Windows, macOS or Linux with Python 3.9 or later when running from source/PyPI.
- One of the supported local LLM runtimes installed and running.
- One of the three supported Qwen models loaded in that runtime.
- Python 3.9+ installed separately if you want to generate and run Python projects from the Windows standalone installer.
- Internet access is needed when the runtime must download a model or when pip needs to retrieve a missing Python package. Local inference itself is sent to the selected local server.

ARB does **not** bundle the Qwen model files. Model downloads and model memory requirements are managed by the selected runtime and depend on quantization, context length and hardware.

## Supported LLM providers

| LLM provider | Default API base URL | Model endpoint |
|---|---|---|
| llama.cpp | `http://127.0.0.1:9931/v1` | `/models` |
| LM Studio | `http://127.0.0.1:1234/v1` | `/models` |
| KoboldCpp | `http://127.0.0.1:5001/v1` | `/models` |

Start the local server and load a supported model before starting ARB. In ARB, select the provider and click **Refresh**. The Model selector shows only supported Qwen models currently exposed by that server. The displayed name is friendly; ARB sends the actual model ID returned by the server.

### Configure a different server address

Set the relevant environment variable before launching ARB. The value must include `/v1`:

```powershell
$env:ARB_LLAMA_CPP_URL = "http://127.0.0.1:9931/v1"
$env:ARB_LM_STUDIO_URL = "http://127.0.0.1:1234/v1"
$env:ARB_KOBOLDCPP_URL = "http://127.0.0.1:5001/v1"
```

If your server requires an API token or KoboldCpp password, set:

```powershell
$env:ARB_LLM_API_KEY = "your-local-server-token"
```

ARB sends this token as a Bearer token. Do not commit API tokens or passwords to the repository.

When using the Windows standalone installer, ARB needs a separate Python 3.9+ interpreter to run generated Python projects. ARB will search for one automatically. To select a specific interpreter, set:

```powershell
$env:ARB_PYTHON_EXECUTABLE = "C:\Path\To\Python\python.exe"
```

## Supported Qwen models

| ARB model name | Model repository | Notes |
|---|---|---|
| Qwen3-Coder-30B-A3B-Instruct | [GGUF](https://huggingface.co/ggml-org/Qwen3-Coder-30B-A3B-Instruct-GGUF) | 30B total parameters, approximately 3B active |
| Qwen3.8-27B | [GGUF](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF) | 27B parameters |
| Qwen3-Coder-Next 80B-A3B | [GGUF](https://huggingface.co/Qwen/Qwen3-Coder-Next-GGUF) | 80B total parameters, 3B active |

The runtime must support the model architecture and selected quantization. The presence of a model repository does not mean the model is installed or loaded on your computer.

### llama.cpp quick start

Install a current llama.cpp build, then start one model at a time. For example:

```bash
llama serve -hf ggml-org/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_K_M
```

```bash
llama serve -hf ggml-org/Qwen3.8-27B-GGUF:Q4_K_M
```

```bash
llama serve -hf Qwen/Qwen3-Coder-Next-GGUF:Q4_K_M
```

The default llama.cpp server address used by this application is `http://127.0.0.1:9931/v1`.

### LM Studio

1. Download a compatible GGUF version of one of the supported Qwen models in LM Studio.
2. Load the model.
3. Start the local server from the Developer page.
4. In ARB, choose **LM Studio** and click **Refresh**.

The default LM Studio server address is `http://127.0.0.1:1234/v1`.

### KoboldCpp

1. Download a compatible GGUF version of one of the supported Qwen models.
2. Load the model in KoboldCpp.
3. Start the server and wait until its API is ready.
4. In ARB, choose **KoboldCpp** and click **Refresh**.

The default KoboldCpp OpenAI-compatible API address is `http://127.0.0.1:5001/v1`.

## Installation

### Windows installer

Download the latest `ARB_Universal_IDE.exe` from the [GitHub Releases page](https://github.com/aaravroybhattacharya-sketch/arb-universal-ide/releases). Install ARB and launch it from the Start Menu or desktop shortcut.

The Windows installer contains the IDE application, not the model weights or the external LLM runtimes. Install and start one of the supported runtimes separately.

### Run with Python

```bash
python -m pip install arb-universal-ide
python -m app
```

### Run from the repository

```bash
python -m pip install pyinstaller
python app.py
```

## Automatic Python dependency installation

When a generated Python project contains `requirements.txt`, ARB installs the listed distributions using the same Python interpreter that runs the IDE. If that file is absent, ARB detects imports in the generated Python files and checks for missing packages.

Common import-to-package mappings include:

| Python import | PyPI distribution |
|---|---|
| `PIL` | `Pillow` |
| `cv2` | `opencv-python` |
| `sklearn` | `scikit-learn` |
| `yaml` | `PyYAML` |
| `bs4` | `beautifulsoup4` |
| `dotenv` | `python-dotenv` |

If pip reports an error, ARB displays the installation output and does not start the generated Python program. A network connection or locally cached wheels may be required to install packages.

## How it works

1. Start one of the three supported local LLM runtimes and load a supported Qwen model.
2. Open ARB, select the LLM provider, and click **Refresh** to discover loaded models.
3. Open a workspace folder or use the default `~/ARB_Workspace` folder.
4. Describe the software you want to build and select the target language.
5. Click **Generate & Run**. ARB writes the generated files, confirms the save location, installs Python dependencies when needed, and runs the entry file where the relevant toolchain is available.
6. When **Auto-Fix Errors** is enabled, ARB can submit a failed run to the selected model for a repair attempt.

## Build the Windows installer

On Windows, with Python and Inno Setup installed:

```powershell
python -m pip install --upgrade pyinstaller
pyinstaller --noconfirm --clean --onedir --windowed --name app --icon icon/arb_icon.ico app.py
iscc setup.iss
```

The installer is generated in `installer_output/`.

## License

Open-source under the Apache 2.0 License. See [LICENSE.md](LICENSE.md).
