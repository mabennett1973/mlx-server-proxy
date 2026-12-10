# MLX Server Proxy

An OpenAI-compatible HTTP proxy for running local MLX language and vision-language models on Apple Silicon Macs.

`mlx-server-proxy` sits between your AI tools and locally-hosted [MLX](https://github.com/ml-explore/mlx) inference servers (`mlx-lm` and `mlx-vlm`). It exposes your models on the network through a single, stable, OpenAI-compatible API — while keeping the inference server itself bound to loopback only. Point any OpenAI-compatible client (SDKs, chat UIs, agents, `curl`) at the proxy and it just works.

> **A note on names:** the project is `mlx-server-proxy` on GitHub. Because PyPI package names must be unique, it is published as `mab73-mlx-server-proxy` and imported as `mab73_mlx_server_proxy`. The `mab73` prefix appears only in installation commands and import statements.

[![License: LGPL-3.0-or-later](https://img.shields.io/badge/license-LGPL--3.0--or--later-blue.svg)](LICENSE)
![Python: 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)
![Platform: macOS (Apple Silicon)](https://img.shields.io/badge/platform-macOS%20(Apple%20Silicon)-black.svg)

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Setting up models](#setting-up-models)
- [Usage](#usage)
- [Configuration](#configuration)
- [Documentation](#documentation)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Author](#author)
- [Project status](#project-status)

## Features

- **OpenAI-compatible API** — `/v1/chat/completions`, `/v1/completions`, `/v1/models`, and `/health`, served over HTTP on port `9121` by default.
- **Text and vision models** — supports both `mlx-lm` (language) and `mlx-vlm` (vision-language) servers, selected per model in configuration.
- **Stable model naming** — clients see a single configurable model name (default `mlx.server.local.active`) regardless of which underlying model is loaded.
- **Per-model access control** — optional bearer-token authentication per model.
- **Default parameter injection** — merge default request parameters (temperature, top_p, and similar) into every request for a model.
- **Streaming and buffered responses** — server-sent events are relayed incrementally; everything else is buffered and returned.
- **Supervised lifecycle** — start/stop scripts handle process spawning, pid files, readiness polling, and a real inference health check, with automatic rollback on failure.
- **Configuration-driven** — everything is controlled through two TOML files; no code changes required.
- **macOS desktop shortcuts** — optional `Start-LLM.command` / `Stop-LLM.command` shortcuts for double-click operation.

## Architecture

The system has three layers:

1. **Supervisor** (`start.py` / `stop.py`) — a foreground CLI that loads configuration, lets you select a model, spawns both server processes as detached children, writes pid files, and verifies readiness and inference health. It exits once the servers are up (or down).
2. **Proxy server** (Quart + Hypercorn) — the only network-facing component. It listens on `0.0.0.0:9121`, applies policy (model-name rewriting, parameter injection, authentication), and forwards requests to the internal server over HTTP.
3. **MLX inference server** (`mlx_lm.server` or `mlx_vlm.server`) — bound to `127.0.0.1:9130` (loopback only), so all external traffic must pass through the proxy.

For the full architecture — including the component diagram, request pipeline, state management, and health-check design — see [docs/technical_description.md](docs/technical_description.md) (§2, §5, §6, §8).

## Requirements

- **macOS on Apple Silicon** — the MLX framework only runs on Apple Silicon.
- **Python 3.13 or later.**
- **Git** — for the clone-based installation below.
- **Disk space** for your models — large models can require tens of gigabytes.

## Installation

Full step-by-step instructions are in [docs/installation_guide.md](docs/installation_guide.md). The short version:

```bash
cd ~
git clone https://github.com/mabennett1973/mlx-server-proxy.git
cd mlx-server-proxy

# Create and activate a virtual environment (strongly recommended)
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Optionally, install the desktop shortcuts so you can start and stop the servers by double-clicking:

```bash
chmod +x ~/mlx-server-proxy/*.command
cp ~/mlx-server-proxy/*.command ~/Desktop
```

## Setting up models

Models are downloaded from [Hugging Face](https://huggingface.co) into `~/llm-models/` and then registered in `config/model_config.toml`. Full instructions, including a worked example, are in [docs/install_models.md](docs/install_models.md). The short version:

```bash
mkdir -p ~/llm-models
hf download mlx-community/<model-repo> --local-dir ~/llm-models/<model-folder>
```

Then add a TOML block for the model to `config/model_config.toml`, specifying whether it is an `LM` or `VLM` model, the folder name it was downloaded to, and any server parameters you want. The application will not offer a model until it has an entry in that file.

## Usage

### Starting and stopping

With the virtual environment active, from the project directory:

```bash
python start.py    # select a model, start both servers, verify health
python stop.py     # stop both servers gracefully
```

Or use the desktop shortcuts (`Start-LLM.command` / `Stop-LLM.command`) if you installed them.

`start.py` is interactive: it lists the active models from `model_config.toml`, lets you pick one, and reports success or failure. On any failure it rolls back automatically, so you never end up with half-started servers.

### Using the API

Point any OpenAI-compatible client at the proxy:

- **Base URL:** `http://<host>:9121/v1`
- **Model name:** `mlx.server.local.active` (or your configured `active_model_name`)
- **API key:** only required if the selected model defines `access_keys`

Quick check with `curl`:

```bash
# Health check
curl http://localhost:9121/health

# Chat completion
curl http://localhost:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "mlx.server.local.active",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'
```

Because the proxy binds to `0.0.0.0` by default, other machines on your network can reach it at the Mac's IP address. The internal inference server stays on loopback and is never exposed directly.

## Configuration

Two TOML files control the application:

| File | Purpose |
|------|---------|
| `config/app_config.toml` | Application-wide settings: ports, hosts, timeouts, log files, working directory, active model name |
| `config/model_config.toml` | Per-model settings: server type (LM/VLM), model path, access keys, injected request parameters, server CLI arguments |

Both files ship with sensible defaults and are fully commented. Every setting is documented in:

- [docs/advanced_config.md](docs/advanced_config.md) — the configuration reference, including environment-variable overrides (`MLX_PROXY_APP_CONFIG_FILE`, `MLX_PROXY_MODEL_CONFIG_FILE`) and Hypercorn tuning.
- [docs/technical_description.md](docs/technical_description.md) §9 — the same reference from an implementation perspective.

## Documentation

| Document | Contents |
|----------|----------|
| [docs/installation_guide.md](docs/installation_guide.md) | Step-by-step installation from GitHub |
| [docs/install_models.md](docs/install_models.md) | Downloading models from Hugging Face and registering them |
| [docs/advanced_config.md](docs/advanced_config.md) | Full configuration reference (app config, model config, environment variables, Hypercorn) |
| [docs/technical_description.md](docs/technical_description.md) | Complete technical reference (see below) |

`docs/technical_description.md` is the authoritative internal reference. Its sections:

1. Overview
2. Architecture (with diagram)
3. Repository layout
4. Component description (every module)
5. Runtime flow (startup and shutdown sequences)
6. The proxy server (routes, request pipeline, error handling)
7. State management
8. Health checks
9. Configuration
10. Dependencies
11. Running and API reference
12. Diagnostics
13. Known issues and caveats

## Troubleshooting

Log files (`proxy_logfile.log`, `mlx_logfile.log`) and pid files are written to the working directory (default `~/mlx-server-proxy/run/`). The diagnostics section of [docs/technical_description.md](docs/technical_description.md) (§12) explains how to read them and the common failure modes.

Before reporting a problem, please check [§13 Known issues and caveats](docs/technical_description.md) — many surprising behaviours are documented there.

## Contributing

Thank you for your interest in this project!

`mlx-server-proxy` is a personal project maintained in spare time by a single developer. At the moment I simply don't have the capacity to review, test, and merge external contributions, so **pull requests are not being accepted at this time**. I appreciate your understanding, and I hope to be able to change that in the future — this section will be updated if I do.

What I *do* welcome:

- **Bug reports and feature requests** via [GitHub Issues](https://github.com/mabennett1973/mlx-server-proxy/issues). Please include your macOS version, Python version, and the relevant log files from the `run/` directory — they make a big difference.
- **Feedback on the documentation.** If something is unclear, missing, or wrong, please open an issue.

If you would like to build on this project for your own purposes, the LGPL-3.0-or-later license permits it — see the [License](#license) section below.

## License

This project is licensed under the **GNU Lesser General Public License** as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version (`LGPL-3.0-or-later`).

See [LICENSE](LICENSE) for the full notice.

## Author

**Mark Bennett** — mark@bennettuk.com

## Project status

Current version: **1.0.0**. The project is functional and stable, but development happens in spare time, so expect slow but steady progress.