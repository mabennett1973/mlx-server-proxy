# MLX-Server-Proxy — Technical Description

## 1. Overview

`mlx-server-proxy` is a process supervisor and API gateway for running local large language model (LLM) and vision-language model (VLM) inference on Apple Silicon macOS using Apple's [MLX](https://github.com/ml-explore/mlx) framework. It manages two cooperating server processes and presents a single, stable, OpenAI-compatible HTTP API to client applications.

> *Naming:* `mlx-server-proxy` on GitHub; published on PyPI as `mab73-mlx-server-proxy` and imported as `mab73_mlx_server_proxy` (the `mab73` prefix namespaces the distribution and import path — see §11.2).

The two managed processes are:

1. **Internal MLX inference server** — either `mlx_lm.server` (for language models) or `mlx_vlm.server` (for vision-language models), depending on the per-model configuration. It is bound to the loopback interface (default `127.0.0.1:9130`) so it is never directly exposed to the network. It is launched as a detached child process with model-specific command-line arguments derived from TOML configuration, and its output is captured to a log file.

2. **Front-facing proxy server** — an asynchronous [Quart](https://quart.palletsprojects.com/) application served by [Hypercorn](https://hypercorn.readthedocs.io/), bound to a network interface (default `0.0.0.0:9121`). It exposes an OpenAI-compatible API and forwards requests to the internal MLX server. The proxy adds the following capabilities on top of plain pass-through:
   - **Stable model naming**: clients address the model by a single configurable alias (`active_model_name`, default `mlx.server.local.active`) regardless of the underlying model path. The proxy rewrites model names in both `/v1/models` responses and request bodies, and rejects requests for any other model.
   - **Default parameter injection**: per-model `request_inject` parameters are deep-merged into every JSON request body.
   - **Optional access control**: per-model bearer-token `access_keys` are enforced with constant-time comparison.
   - **Streaming support**: SSE/streaming responses are forwarded chunk-by-chunk with no read timeout; non-streaming responses are buffered.
   - **Health reporting**: a `/health` endpoint reports whether the internal MLX server is reachable.
   - **OpenAI-style error responses**: all proxy-generated errors use the `{"error": {...}}` envelope.

Application lifecycle (start, stop, restart) is driven by foreground CLI scripts (`start.py` / `stop.py`). These scripts load TOML configuration into a shared in-memory state object (`CommonAppData`), spawn the two server processes, record their process IDs in JSON pid files inside a configurable working directory, and verify operation with two levels of health checks (port readiness and a functional inference test). If any startup stage fails, the supervisor automatically rolls back by shutting down whatever was started.

The application is Python 3.13+ only, macOS (Apple Silicon) only, and depends on `mlx-lm`, `mlx-vlm`, `quart`, `hypercorn`, and `httpx`. All other functionality (TOML parsing, HTTP health probing, process control via `subprocess`/`os.kill`/`lsof`) uses the Python standard library.

---

## 2. Architecture

### 2.1 Diagram

```mermaid
flowchart TB
    A["Client applications / AI agents<br/>(OpenAI-compatible HTTP clients)"]

    subgraph SUP["Supervisor — start.py / stop.py (foreground CLI)"]
        S["start_llm / stop_llm<br/>config load · model selection · process spawn<br/>pid files · readiness + inference health checks"]
    end

    subgraph PROXY["Proxy server process — Quart + Hypercorn (async)"]
        P["listens 0.0.0.0:9121<br/>/health · /v1/models · catch-all (any path)<br/>model-name rewrite · request_inject merge<br/>bearer-token auth · streaming passthrough"]
    end

    subgraph MLX["MLX inference server process — mlx_lm.server or mlx_vlm.server"]
        M["listens 127.0.0.1:9130 (loopback only)<br/>OpenAI-compatible inference API"]
    end

    WD[("working_dir<br/>pid files · log files")]

    A -- "HTTP (OpenAI API)" --> P
    P -- "httpx (forwarded requests)" --> M
    S -- "spawn (subprocess, detached)" --> P
    S -- "spawn (subprocess, detached)" --> M
    S -- "SIGTERM (shutdown)" --> P
    S -- "SIGTERM (shutdown)" --> M
    S <-->|"read/write"| WD
    P -. "stdout/stderr" .-> WD
    M -. "stdout/stderr" .-> WD
```

Plain-text equivalent:

```
                 ┌───────────────────────────────────────┐
                 │   Client applications / AI agents     │
                 │   (OpenAI-compatible SDKs, curl, ...) │
                 └──────────────────┬────────────────────┘
                                    │ HTTP (OpenAI API)
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│ PROXY SERVER PROCESS  (Quart + Hypercorn, async)                │
│ python -m mab73_mlx_server_proxy.functions.proxy_server         │
│ listens on 0.0.0.0:9121                                         │
│                                                                 │
│  /health      → probes internal server, reports healthy/503     │
│  /v1/models   → rewrites model id to active_model_name          │
│  any path     → catch-all forwarder:                            │
│                 model-name rewrite/validation, request_inject   │
│                 merge, bearer-token auth, streaming passthrough │
└───────────────────┬─────────────────────────────────────────────┘
                    │ HTTP (httpx)
                    ▼
┌───────────────────────────────────────────────────────────────┐
│ MLX INFERENCE SERVER PROCESS                                  │
│ python -m mlx_lm server   |   python -m mlx_vlm server        │
│ listens on 127.0.0.1:9130 (loopback only)                     │
└───────────────────────────────────────────────────────────────┘

SUPERVISOR (start.py / stop.py — foreground CLI, exits after start)
  • loads TOML config into CommonAppData
  • spawns both server processes (detached, logs → working_dir)
  • writes/reads JSON pid files in working_dir
  • readiness + inference health checks; rolls back on failure
```

### 2.2 Description

The architecture is a three-layer design:

**Supervisor layer.** `start.py` and `stop.py` are thin entry scripts that invoke `start_llm.main()` and `stop_llm.main()` respectively. The supervisor runs in the foreground, is interactive (it prompts for model selection at startup and may prompt for a force-shutdown confirmation), and exits once the servers are up (or down). It does not remain resident. Its responsibilities are: loading and validating configuration, resolving the selected model to an absolute local path, spawning the two server processes as detached children (`start_new_session=True`, so they survive the supervisor's terminal closing), recording their PIDs in JSON pid files, and verifying that each server becomes ready and can actually perform inference. If any step fails, the supervisor invokes the shutdown routine to roll back cleanly.

**Proxy layer.** The proxy is a standalone async process (`mab73_mlx_server_proxy.functions.proxy_server`) launched by the supervisor with the full application state serialized as a JSON command-line argument (`--common_app_data`). It is the only network-facing component. It terminates client connections, applies policy (model-name rewriting, parameter injection, authentication), and forwards requests to the internal server using `httpx`. Streaming responses are relayed incrementally; everything else is buffered and returned. It runs a single Hypercorn worker with a SIGTERM handler for graceful shutdown.

**Inference layer.** The internal MLX server is one of the two upstream packages' own servers (`mlx_lm.server` or `mlx_vlm.server`), launched with `--model <absolute path>` plus per-model CLI arguments translated from the `model_config` TOML block. It binds to loopback only, so all external traffic must pass through the proxy. It is a plain child process of the supervisor and is stopped with SIGTERM.

State flows one way at startup: TOML files → `CommonAppData` (supervisor memory) → JSON serialization → proxy process memory. At runtime the two server processes communicate only over HTTP; the pid files and log files in `working_dir` are the only persistent artifacts.

---


## 3. Repository layout

```
mlx-server-proxy/
├── start.py                          # Entry script: starts the MLX + proxy servers (git-checkout workflow)
├── stop.py                           # Entry script: stops both servers (git-checkout workflow)
├── Start-LLM.command                 # macOS desktop shortcut (zsh) that runs start.py in the venv
├── Stop-LLM.command                  # macOS desktop shortcut (zsh) that runs stop.py in the venv
├── pyproject.toml                    # Packaging metadata (setuptools, src-layout); deps: mlx-lm, mlx-vlm, httpx, quart, hypercorn
├── requirements.txt                  # Runtime dependencies for the git-checkout install workflow
├── README.md                         # (Not authoritative — see docs/)
├── LICENSE                           # License file
├── LICENSES/                         # Individual license texts (GPL-3.0-or-later, LGPL-3.0-or-later)
├── .gitignore
├── config/
│   ├── app_config.toml               # Application configuration: general, MLX server, and proxy server settings
│   └── model_config.toml             # Per-model configuration: server variant, path, activation, access keys, request injection, server CLI args
├── docs/
│   ├── technical_description.md      # This document
│   ├── installation_guide.md         # Git-checkout installation instructions
│   ├── install_models.md             # Model download (Hugging Face) and model_config.toml setup
│   └── advanced_config.md            # Full reference for every configuration parameter
└── src/
    └── mab73_mlx_server_proxy/
        ├── __init__.py               # Exports start_llm and stop_llm modules
        ├── start_llm.py              # Supervisor: startup orchestration (config, model selection, spawn, health checks, rollback)
        ├── stop_llm.py               # Supervisor: shutdown orchestration (SIGTERM, port polling, force-shutdown prompt, pid cleanup)
        ├── classes/
        │   ├── __init__.py
        │   └── common_app_data.py    # CommonAppData: shared application state object with JSON (de)serialization
        └── functions/
            ├── __init__.py
            ├── param_configurator.py # Loads/validates TOML config into CommonAppData; generates the inference test key
            ├── utils.py              # Model path resolution, PYTHONPATH setup for child processes, deep-merge helper
            ├── pidfile_mgr.py        # Read/write/clear JSON pid files in the working directory
            ├── messenger.py          # Console output helpers (headings, OK/failure banners); failure exits by default
            ├── mlx_mgr.py            # Internal MLX server management: start/stop, readiness wait, inference health check
            ├── proxy_mgr.py          # Proxy server management: start/stop, readiness wait, health check delegation
            └── proxy_server.py       # The proxy application itself: Quart routes, forwarding, auth, streaming, Hypercorn runner
```

Runtime artifacts (not in the repository) are written to `working_dir` (default `~/mlx-server-proxy/run/`):

```
~/mlx-server-proxy/run/
├── mlx_srvr.pid          # JSON: {"pid": <int>, "model": "<resolved model path>"} for the MLX server
├── proxy_srvr.pid        # JSON: {"pid": <int>, "model": "<resolved model path>"} for the proxy server
├── mlx_logfile.log       # stdout/stderr of the MLX inference server (truncated on each start)
└── proxy_logfile.log     # stdout/stderr of the proxy server (truncated on each start)
```

---

## 4. Component description

Each component below is described by purpose, behaviour, inputs, and outputs. Subsection numbers are referenced from elsewhere in this document (e.g. §7.2 refers to §4.4).

### 4.1 Entry scripts (`start.py`, `stop.py`, `*.command`)

- **`start.py` / `stop.py`** (repository root) — thin wrappers. If `src/mab73_mlx_server_proxy` exists next to the script, `src/` is prepended to `sys.path` (so the git-checkout layout works without installing the package), then `start_llm.main()` / `stop_llm.main()` is called. No other logic.
- **`Start-LLM.command` / `Stop-LLM.command`** — macOS zsh desktop shortcuts ("copy to Desktop"): `cd ~/mlx-server-proxy`, activate `.venv`, run `python start.py` / `python stop.py`, then print "You can close this Terminal window." — safe because both servers are spawned detached (§4.9, §4.10).
- **Inputs:** none (configuration is loaded by the supervisor). **Outputs:** console output; the side effects described in §4.2 / §4.3.

### 4.2 `start_llm.py` — startup supervisor

Orchestrates a full startup. Key functions:

- **`model_selector()`** — interactive. Filters `CommonAppData.avail_models_conf` to entries whose `system_config.active` is true, prints a numbered list, and loops on `input()` until a valid number is entered or `q` is typed (exits with status 0). Sets `CommonAppData.active_model_key`. Raises if no models are active.
- **`is_mlx_available()` / `is_proxy_available()`** — pre-spawn availability checks. If the port does not answer, any stale pid file is cleared and `'START'` is returned. If the port answers, the pid file is read and the actual listener PID is obtained via `lsof`; a missing/misaligned PID or a model mismatch prints a failure (which exits the process, §4.8); a matching model returns `'RUNNING'`.
- **`main()`** — sequence: `run_configurator()` → `model_selector()` → `calc_local_model_name()` → availability checks → if `'START'`: `start_mlx_server()` + `write_pidfile('llm', pid)` → `wait_for_mlx_server()` → `mlx_inference_health_check()` → if `'START'`: `start_proxy_server()` + `write_pidfile('proxy', pid)` → `wait_for_proxy_server()` → `proxy_inference_health_check()`. Any exception in the MLX or proxy stage calls `stop_llm.main()` (rollback, §5.1) and then prints a failure (exit 1).

**Inputs:** the two TOML configuration files (§9) and the operator's model selection. **Outputs:** two running detached processes, pid files, log files, and a console summary.

### 4.3 `stop_llm.py` — shutdown supervisor

- **`main()`** — `run_configurator()` (the supervisor holds no state between runs, so ports, pid file names, and the working directory must be reloaded), then `shutdown_proxy_server()`, then `shutdown_mlx_server()` — the reverse of startup order.
- Each shutdown stage: read the pid file; if a PID is recorded, send SIGTERM; poll the port up to three times at 5-second intervals; if the port is still occupied, prompt the operator for a force shutdown (Y/N) — on acceptance, look up the listener via `lsof`, SIGTERM that PID, wait 5 seconds, and re-check; then clear the pid file.
- Errors are caught per stage (`print_failure(..., critical=False)`), so a failure in one stage does not prevent the other from being attempted, and pid files are always cleared at the end.

**Inputs:** pid files and configuration. **Outputs:** terminated processes, removed pid files, console report.

### 4.4 `CommonAppData` (`classes/common_app_data.py`)

The single shared state object of the system. It holds class attributes — `general_config`, `proxy_server_config`, `mlx_server_config`, `avail_models_conf` (dicts) plus `active_model_key` and `model_name_res` (strings or `None`). `to_json()` serialises all six fields; `from_json()` validates the payload (non-empty string, valid JSON, all six fields present with the expected types) before assigning anything, so a malformed payload cannot leave the class half-populated. It is populated by the configurator in the supervisor process and by `--common_app_data` in the proxy process. See §7.2 for the state flow.

### 4.5 `param_configurator.py`

- **`get_config_data()`** — resolves the two config paths (environment overrides `MLX_PROXY_APP_CONFIG_FILE` / `MLX_PROXY_MODEL_CONFIG_FILE`, else defaults relative to the package root), expands `~`, raises if either file is missing, and loads both with `tomllib`.
- **`populate_app_config()`** — for each declared parameter in the three requirement tables (`GEN_CONFIG_REQ`, `PROXY_SERV_CONFIG_REQ`, `MLX_SERV_CONFIG_REQ`), takes the TOML value or the built-in default, casts it to the declared type, and stores it in the corresponding `CommonAppData` dict. Then generates `inference_test_key`: 15 characters drawn with `secrets.choice` from `string.ascii_letters + string.digits` — regenerated on every configurator run, never read from configuration. `hypercorn_config` is copied only when it is a non-empty dict.
- **`populate_models_config()`** — validates every model entry: `system_config` must be a dict containing `rel_path`, `active`, and `model_server` ∈ {`VLM`, `LM`}; `model_config` must be a dict; an empty model file raises. Stores the result in `CommonAppData.avail_models_conf`.
- **`run_configurator()`** — the three steps above in order.

**Inputs:** the two TOML files (plus optional environment overrides). **Outputs:** a fully populated `CommonAppData`, including the fresh test key.

### 4.6 `utils.py`

- **`calc_local_model_name()`** — joins `general_config.models_path` with the selected model's `system_config.rel_path`, expands `~`, and resolves to an absolute path; raises if the directory does not exist; stores the result in `CommonAppData.model_name_res`. This is the value passed to the MLX server as `--model` and written into the pid files.
- **`generate_process_env()`** — copies `os.environ` and, if `src/mab73_mlx_server_proxy` exists in the application root, prepends `src/` to `PYTHONPATH` so child processes can import the package in the git-checkout layout (a no-op for PyPI installations). Used when spawning the proxy.
- **`deep_merge(first, second)`** — recursive dict merge in which `second` wins on conflicts; used for the `request_inject` merge (§6.2).

### 4.7 `pidfile_mgr.py`

- **`get_pidfile_name(pid_type)`** — `'proxy'` → `proxy_pid_file`, `'llm'` → `mlx_pid_file`; anything else raises.
- **`get_pidfile(pid_type)`** — reads `<working_dir>/<name>`; a missing directory, missing file, or empty content yields `{"pid": None, "model": None}`; malformed JSON or a non-dict payload raises.
- **`write_pidfile(pid_type, pid_id)`** — creates the working directory if needed, requires an `int` PID, and writes `{"pid": <pid>, "model": <model_name_res>}`.
- **`clear_pidfile(pid_type)`** — removes the file if it exists and returns whether it did; OS errors raise.

See §7.1 for the lifecycle and the `lsof` cross-check policy.

### 4.8 `messenger.py`

Console-output helpers: `print_heading` (`=` banner), `print_section` (`+` banner), `print_status_ok` (`✓`), `print_message` (`ℹ`), and `print_failure` (`✗`). `print_failure(message, critical=True)` raises `SystemExit(1)` unless `critical=False` — this is why most error paths in the supervisor terminate the process immediately, and why the shutdown stages pass `critical=False` so both servers are always attempted.

### 4.9 `mlx_mgr.py` — internal MLX server management

- **`get_model_settings()`** — copies the active model's configuration and injects `host`, `port`, and `log_level` from `mlx_server_config` into `model_config` (these become the `--host` / `--port` / `--log-level` CLI flags).
- **`mlx_server_listening(port=None, return_models=False)`** — `GET http://127.0.0.1:<port>/v1/models` with a 3-second timeout; HTTP 200 → `True` (or the list of model ids when `return_models`); any network/HTTP error or non-200 → `False`.
- **`wait_for_mlx_server()`** — polls the above every `retry_interval` until `ready_timeout` elapses; raises on timeout.
- **`mlx_inference_health_check(port=None)`** — POSTs a chat completion (payload in §8.2) with `Authorization: Bearer <inference_test_key>`; retries HTTP 503 every `retry_interval` while within `ready_timeout` and under 20 attempts; validates `finish_reason` and content semantically; raises on failure.
- **`get_pid_on_mlx_port()`** — `lsof -nP -iTCP:<port> -sTCP:LISTEN -t`; returns the first PID or `None`.
- **`start_mlx_server()`** — builds `[sys.executable, -u, -m, mlx_lm|mlx_vlm, server, --model <resolved path>, ...]`; `mlx_lm` vs `mlx_vlm` is chosen by `system_config.model_server` (`VLM` → `mlx_vlm`, otherwise `mlx_lm`). Each `model_config` key becomes a flag: underscores become dashes (`top_p` → `--top-p`); `None` values, the `model` key, and empty dicts are skipped; primitives are `str()`-ed, everything else is JSON-serialised. Environment: `APC_ENABLED=0` and `APC_DISK_ENABLED=0` (prefix/disk caching disabled). stdout/stderr → `<working_dir>/<mlx_log_file>` (truncated), `stdin=DEVNULL`, `start_new_session=True` (detached). Returns the child PID.
- **`stop_mlx_server(pid)`** — SIGTERM; `ProcessLookupError` → `True` (already gone); `PermissionError` raises.

### 4.10 `proxy_mgr.py` — proxy server management

Mirrors `mlx_mgr` for the proxy:

- **`proxy_process_exists(pid)`** — `os.kill(pid, 0)` probe (`PermissionError` counts as "exists").
- **`get_pid_on_proxy_port()`** — the same `lsof` technique on the proxy port.
- **`proxy_server_listening(port=None)`** — `GET http://127.0.0.1:<port>/health` with a 3-second timeout; logs the JSON body; 200 → `True`, otherwise `False`. Because the proxy's `/health` itself probes the MLX server, a `True` here also implies MLX reachability.
- **`wait_for_proxy_server()`** — the same polling pattern as the MLX variant.
- **`proxy_inference_health_check(port=None)`** — delegates to `mlx_mgr.mlx_inference_health_check(port)`: the same chat-completion test, but against the proxy port, exercising the full client path.
- **`start_proxy_server()`** — `[sys.executable, -u, -m, mab73_mlx_server_proxy.functions.proxy_server, --common_app_data, <CommonAppData.to_json()>]`, with `cwd` = the current directory, env = `generate_process_env()`, logs → `<working_dir>/<proxy_log_file>` (truncated), detached. Returns the PID.
- **`stop_proxy_server(pid)`** — SIGTERM; the proxy's handler triggers Hypercorn's graceful shutdown (§6.5).

### 4.11 `proxy_server.py` — the proxy application

The only network-facing component: a Quart app run under Hypercorn. At module level it creates `app = Quart(__name__)` with `strict_slashes = False` and defines `HOP_BY_HOP_HEADERS`. The `__main__` block requires `--common_app_data` (otherwise `SystemExit`), calls `CommonAppData.from_json()`, sets the logger level from `proxy_log_level`, prints a startup banner, and calls `run_proxy_server(app)`. `run_proxy_server()` builds a Hypercorn `Config` from defaults (`bind` from configuration, `accesslog=None`, `errorlog="-"`, `loglevel`, `graceful_timeout=120`, `shutdown_timeout=30`, `keep_alive_timeout=5`), merges the optional `hypercorn_config` overrides (must be a dict), then re-enforces `bind`, `use_reloader=False`, and `workers=1`. It runs `hypercorn.asyncio.serve` with a `shutdown_trigger` asyncio event set by a SIGTERM handler, giving graceful shutdown. Routes and request handling are detailed in §6.

---

## 5. Runtime flow

### 5.1 Startup

Startup begins when the operator runs `python start.py` (or the `Start-LLM.command` shortcut). The supervisor loads both TOML configuration files and validates them, generating a fresh random inference test key for this run. It then lists every model marked active in `model_config.toml` and waits for the operator to choose one. The chosen model is resolved to an absolute directory under `models_path`; if that directory does not exist, startup fails immediately — models must be downloaded first (see `install_models.md`).

Before spawning anything, the supervisor checks whether each server is already running. It probes the MLX port and the proxy port; if a port answers, it cross-checks the recorded pid file against the process actually listening (via `lsof`) and against the model recorded in the pid file. This makes the system resilient to repeated `start.py` invocations: if both servers are already up for the same model, nothing is spawned and the run simply re-verifies health. If a server is up but for a different model, or the pid bookkeeping is inconsistent, startup aborts with instructions to stop first — the application deliberately runs exactly one model at a time.

With the state settled, the supervisor starts the MLX inference server as a detached child process (`start_new_session=True`), with stdout/stderr redirected to `mlx_logfile.log` in the working directory (truncated on each start) and with `APC_ENABLED=0` / `APC_DISK_ENABLED=0` set in its environment. The model is passed as `--model <absolute path>`, and every key in the model's `model_config` block is translated into a CLI flag (`top_p = 0.95` becomes `--top-p 0.95`; dict values are JSON-serialized). The PID is written to `mlx_srvr.pid` together with the resolved model path. The supervisor then polls the MLX server's `/v1/models` endpoint until it answers (up to `ready_timeout` seconds, `retry_interval` between attempts), and once it answers, sends a real chat-completion request as an inference health check to prove the model can actually generate text.

Only after the MLX server passes both checks does the supervisor start the proxy. The proxy is launched as `python -m mab73_mlx_server_proxy.functions.proxy_server --common_app_data <JSON>`, where the JSON is the entire `CommonAppData` state serialized — this is how the proxy learns the ports, model path, access keys, injection parameters, and the inference test key without reading any configuration files itself. The proxy's stdout/stderr go to `proxy_logfile.log`, and its PID is recorded in `proxy_srvr.pid`. The supervisor waits for the proxy's `/health` endpoint to respond, then runs the same inference health check against the proxy port, proving the full client path (proxy → MLX server) works end to end.

If any stage fails, the supervisor calls the shutdown routine immediately, so a failed start never leaves half-running servers behind. On success, the supervisor prints a summary and exits; both servers keep running as detached processes, and the operator's terminal can be closed.

### 5.2 Request handling (steady state)

Once running, client applications talk only to the proxy. A typical request to `/v1/chat/completions` arrives at the proxy's catch-all route. The proxy reads the JSON body, deep-merges the model's `request_inject` defaults into it, and validates the `model` field: a request naming `active_model_name` (or omitting `model`) is accepted and the name is rewritten to the real local model path before forwarding; a request naming any other model is rejected with a 400 `model_not_loaded` error. If the model has `access_keys` configured, the proxy requires a matching bearer token (compared in constant time); the internally generated inference test key is also always accepted so health checks work on protected models.

The proxy then forwards the request to the internal MLX server over loopback using `httpx`, stripping hop-by-hop headers. If the request asked for streaming (`"stream": true`), the response is relayed chunk-by-chunk through an async generator with no read timeout, so long generations flow to the client as they are produced. Non-streaming responses are buffered and returned whole. Upstream failures are translated into OpenAI-style error envelopes: an unreachable MLX server becomes a 503, a timeout a 504, and other HTTP problems a 502 or 500. The `/v1/models` endpoint is special-cased: it fetches the upstream model list and rewrites the first entry's id to `active_model_name`, so clients always see one consistent model name. The `/health` endpoint probes the MLX server and reports `healthy` (200) or `degraded` (503).

### 5.3 Shutdown

Shutdown begins with `python stop.py` (or the `Stop-LLM.command` shortcut). The supervisor reloads configuration (it needs the ports, pid file names, and working directory, and it holds no state between runs), then shuts the proxy down first and the MLX server second — the reverse of startup order, so no new requests can be forwarded to a dying inference server. For each server, the PID recorded in its pid file is sent SIGTERM. The proxy's SIGTERM handler triggers Hypercorn's graceful shutdown, allowing in-flight requests to finish (up to `graceful_timeout`). The supervisor polls the port for up to three 5-second intervals; if the port is still occupied afterwards, it offers the operator a force shutdown, which looks up whatever process is listening via `lsof` and signals it. Finally, each pid file is removed. Errors in one stage do not prevent the other stage from being attempted, and pid files are always cleared at the end.

---

## 6. The proxy server (`proxy_server.py`)

The proxy is a Quart application (`app = Quart(__name__)`, `strict_slashes = False`) served by Hypercorn in a single worker. It receives all of its configuration through the `--common_app_data` argument (§4.11, §7.2) and exposes three route groups.

### 6.1 Routes

- **`GET /health`** — runs `mlx_server_listening()` in a worker thread (`asyncio.to_thread`). Returns HTTP 200 with `{"status": "healthy", "model_name": <active_model_key>, "model": <model_name_res>, "mlx_server": "connected"}`, or HTTP 503 with `"status": "degraded"` and `"mlx_server": "disconnected"`. This is the endpoint the supervisor's readiness poller uses (§8.1).
- **`GET /v1/models`** — forwards to the internal server's `/v1/models` (timeouts: connect/write/pool = `connect_timeout`, read = `ready_timeout`). Upstream connection errors map to `mlx_unavailable` (503), timeouts to `mlx_timeout` (504), other HTTP errors to `internal_error` (502), unexpected errors to `internal_error` (500). Any non-200 status, malformed JSON, non-dict payload, or missing/empty `data` list is passed through unchanged. On a valid response, the first entry's metadata is preserved but its `id` is replaced with `active_model_name` and `object` is set to `"model"`; the rewritten payload is returned with a single-element `data` list.
- **`/<path:path>` catch-all** — accepts GET/POST/PUT/DELETE/PATCH/OPTIONS/HEAD and forwards to `http://<mlx_host>:<mlx_port>/<path>`.

### 6.2 Catch-all request pipeline

1. If `CommonAppData.model_name_res` is `None` → 503 `no_model_loaded`.
2. The body is read once as raw bytes. If the request is JSON: it must parse (else 400 `invalid_json`) and must be an object (else 400 `invalid_json`).
3. **`request_inject` merge** — the model's `system_config.request_inject` dict is deep-merged *under* the client body (`deep_merge(inject, client)`), so client-supplied values win on conflicts.
4. `stream` must be a boolean if present (else 400 `invalid_stream`); its value selects the streaming path (§6.4).
5. **Model-name handling** — `model == active_model_name` → rewritten to `model_name_res` and the body is re-serialised; any other non-empty `model` → 400 `model_not_loaded`; an omitted `model` is accepted unchanged.
6. Headers are forwarded minus hop-by-hop headers, `host`, and `content-length` (§6.3).
7. **Authentication** — only when the model defines a non-empty `access_keys` list: the `Authorization` header must be `Bearer <token>` (else 401 `bad_header`); the token is compared with `secrets.compare_digest` against `access_keys + [inference_test_key]` (else 401 `incorrect_key`); a missing internal test key is a 500 `missing_inference_key` server error.
8. **Forwarding** — via `httpx.AsyncClient` with `stream=True`: connect/write/pool timeouts = `connect_timeout`; read timeout = `ready_timeout` for non-streaming requests and **`None` (no timeout)** for streaming requests.

### 6.3 Header filtering

`filter_headers()` removes the standard hop-by-hop set (`connection`, `keep-alive`, `proxy-authenticate`, `proxy-authorization`, `te`, `trailer`, `transfer-encoding`, `upgrade`, `proxy-connection`) plus `host`; when the body has been decoded or re-serialised it also removes `content-encoding` and `content-length`; and it removes any additional header named in the request's `Connection` header.

### 6.4 Streaming vs. non-streaming responses

- **Streaming** (`"stream": true`): the upstream response is wrapped in an async generator that yields chunks as they arrive (logging the time to first chunk and the finalisation time). The generator closes the upstream response and the HTTP client in its `finally` block, so cleanup happens when the stream ends or the client disconnects. The Quart response is returned with `response.timeout = None`.
- **Non-streaming**: the body is fully buffered (`await upstream.aread()`) and returned whole; cleanup happens in the route's `finally` block.

### 6.5 Error mapping and shutdown

All proxy-generated errors use the OpenAI-style envelope `{"error": {"message", "type", "param", "code"}}`:

| `error.code` | HTTP | Meaning |
|---|---|---|
| `no_model_loaded` | 503 | No model resolved for this proxy instance |
| `invalid_json` | 400 | Body is not valid JSON / not an object |
| `invalid_stream` | 400 | `stream` is not a boolean |
| `model_not_loaded` | 400 | Request names a model other than the active one |
| `bad_header` | 401 | Malformed or missing `Authorization` header on a protected model |
| `incorrect_key` | 401 | Bearer token matches no valid key |
| `missing_inference_key` | 500 | Internal test key absent (server-side misconfiguration) |
| `mlx_unavailable` | 503 | Internal MLX server unreachable |
| `mlx_timeout` | 504 | Upstream request timed out |
| `internal_error` | 502 / 500 | Other HTTP / unexpected errors |

**Shutdown:** a SIGTERM handler sets an asyncio event used as Hypercorn's `shutdown_trigger`, so the server stops accepting connections and lets in-flight requests finish (bounded by `graceful_timeout`, default 120 s; `shutdown_timeout` 30 s). This is what `stop_llm` relies on (§4.3, §5.3).

---

## 7. State management

### 7.1 Pid Files

Pid files are the only persistent record of running state. Each server has one JSON file in `working_dir` (default `~/mlx-server-proxy/run/`), with the filename taken from configuration (`mlx_pid_file` / `proxy_pid_file`, defaults `mlx_srvr.pid` / `proxy_srvr.pid`). The format is:

```json
{"pid": 12345, "model": "/Users/me/llm-models/Qwen3.5-122B-A10B-mxfp4"}
```

The `model` field stores the resolved absolute model path, which lets the supervisor detect the "already running, but for a different model" case at startup.

Lifecycle (managed by `functions/pidfile_mgr.py`):

- **Write** — immediately after a server process is spawned (`write_pidfile(pid_type, pid)`); the working directory is created if necessary and the PID must be an `int`.
- **Read** — at startup (`get_pidfile`) to cross-check the recorded PID against the actual `lsof` listener and the recorded model against the selected model; at shutdown to find the process to signal. A missing directory, missing file, or empty file all yield `{"pid": None, "model": None}` rather than an error; malformed JSON raises.
- **Clear** — when a port is found free but a stale pid file exists (startup), and after each server is shut down (`clear_pidfile`).

Pid files are deliberately *not* trusted on their own: every use is paired with a live port/process check, so a stale file (e.g. after a crash or reboot) can never cause the supervisor to signal the wrong process.

### 7.2 CommonAppData

`CommonAppData` (see §4.4) is the application's single source of truth for configuration and runtime selections. It is a class with class-level attributes, so each process effectively has one shared instance. It is populated in the supervisor process by `param_configurator.run_configurator()` and then extended during startup (`active_model_key` by `model_selector()`, `model_name_res` by `calc_local_model_name()`).

**Flow to the proxy.** The proxy subprocess does not read TOML files and does not import the configurator. Instead, the supervisor serializes the entire state with `CommonAppData.to_json()` and passes it as the `--common_app_data` command-line argument when spawning the proxy. At startup the proxy calls `CommonAppData.from_json()`, which validates the payload (all six fields present, correct types) before populating its own copy of the class. From that point the proxy's request handlers read ports, model path, access keys, injection parameters, timeouts, and the inference test key directly from `CommonAppData`.

Two consequences of this design:

1. **State is a startup snapshot.** The proxy's view of configuration is frozen at spawn time; editing TOML files requires a restart to take effect.
2. **The inference test key travels with the state.** `populate_app_config()` generates a fresh random 15-character key on every configurator run; it is included in the JSON handed to the proxy, and the proxy accepts it (alongside any configured `access_keys`) on authenticated requests. This is how the supervisor's inference health check can pass authentication on models that have access keys configured, without the key ever being written to disk or shown to the operator.

---

## 8. Health checks

Two distinct checks are used, at different levels:

### 8.1 Readiness (port-level)

Readiness checks answer "is something listening and answering HTTP on the expected port?". They are implemented with the standard library `urllib` (3-second timeout per probe):

- **MLX server** — `mlx_mgr.mlx_server_listening()` performs `GET http://127.0.0.1:<mlx_port>/v1/models`. HTTP 200 means ready; connection errors, timeouts, and non-200 statuses mean not ready. With `return_models=True` it also returns the list of model ids from the response body.
- **Proxy server** — `proxy_mgr.proxy_server_listening()` performs `GET http://127.0.0.1:<proxy_port>/health` and logs the JSON body. The proxy's `/health` route itself probes the internal MLX server, so a 200 from the proxy also implies the MLX server is reachable; a degraded proxy returns 503, which the probe treats as "not ready".

Readiness is polled by `wait_for_mlx_server()` / `wait_for_proxy_server()`: attempts repeat every `retry_interval` seconds until `ready_timeout` seconds have elapsed, then raise. Readiness is used in three places: the startup availability check (`is_mlx_available` / `is_proxy_available`), the post-spawn wait during startup, and the shutdown polling loop (where "still listening" means "has not exited yet").

### 8.2 Inference (functional)

Readiness only proves the HTTP server is up — a model can still be loading or broken. The inference health check therefore sends a real completion request:

`mlx_mgr.mlx_inference_health_check(port)` POSTs to `/v1/chat/completions` on the given port with:

```json
{
  "model": "<resolved model path>",
  "messages": [{"role": "user", "content": "Reply with exactly: I am operational."}],
  "chat_template_kwargs": {"enable_thinking": false},
  "stream": false,
  "max_tokens": <health_check_max_tokens>
}
```

The request carries `Authorization: Bearer <inference_test_key>` so it passes authentication even on models with `access_keys` configured, and uses `health_check_timeout` as the per-request timeout. Behaviour:

- **HTTP 503** (server up but not yet able to serve inference) is retried every `retry_interval` until `ready_timeout` elapses or 20 attempts are made.
- Any other HTTP error, connection failure, timeout, or malformed JSON raises immediately.
- On success the response is validated semantically: `finish_reason == "stop"` with content passes; `finish_reason == "length"` with content passes with a warning (token limit reached); `finish_reason == "length"` without content, or any other finish reason, fails.

`proxy_mgr.proxy_inference_health_check()` simply delegates to the same function against the proxy port, so the proxy is verified through the full client path (proxy → MLX server → model → back).

**Where checks run.** During startup, each server must pass readiness *and* the inference check before the next stage begins: MLX readiness → MLX inference → proxy spawn → proxy readiness → proxy inference. A failure at any point triggers the rollback shutdown (§5.1). During shutdown, the port-level probe is reused to detect when a SIGTERM'd process has actually released its port.

---

## 9. Configuration

### 9.1 Configuration files and environment overrides

Two TOML files drive everything:

- **`config/app_config.toml`** — application-wide settings (general, MLX server, proxy server).
- **`config/model_config.toml`** — per-model settings.

Paths are resolved by `param_configurator.get_config_data()` (§4.5): the environment variables `MLX_PROXY_APP_CONFIG_FILE` and `MLX_PROXY_MODEL_CONFIG_FILE` override the defaults; the defaults are `<package root>/config/...`, which only exists in the git-checkout layout. For PyPI installations both environment variables must be set (§11.2). `~` is expanded in both paths. A missing file raises at startup.

Every value has a built-in default in `param_configurator` (the `GEN_CONFIG_REQ`, `PROXY_SERV_CONFIG_REQ`, and `MLX_SERV_CONFIG_REQ` tables), and each value is cast to its declared type — so a TOML `mlx_port = 9130` (integer) becomes the string `"9130"`. Unknown keys in the TOML are ignored; missing keys fall back to the defaults.

### 9.2 `app_config.toml` reference

```toml
[general_config]
    working_dir = "~/mlx-server-proxy/run"      # pid files and log files live here
    ready_timeout = 30          # seconds: readiness polling and the 503-retry window of inference checks
    connect_timeout = 10        # seconds: httpx connect/write/pool timeouts
    retry_interval = 2          # seconds between readiness / inference-check retries
    health_check_timeout = 120  # seconds: per-request timeout of the inference health check
    health_check_max_tokens = 256  # max_tokens used by the inference health check request
    models_path = "~/llm-models"           # root that model rel_path values resolve against
    active_model_name = "mlx.server.local.active"  # virtual model id clients use

[mlx_server_config]
    mlx_host = "127.0.0.1"     # loopback only — the internal server is never exposed
    mlx_port = 9130
    mlx_pid_file = "mlx_srvr.pid"
    mlx_log_file = "mlx_logfile.log"
    mlx_log_level = "WARNING"  # passed to the MLX server as --log-level (see §13)

[proxy_server_config]
    proxy_host = "0.0.0.0"     # network-facing; restrict this if LAN access is not wanted
    proxy_port = 9121
    proxy_pid_file = "proxy_srvr.pid"
    proxy_log_file = "proxy_logfile.log"
    proxy_log_level = "WARNING"  # Quart / Hypercorn logger level

    [proxy_server_config.hypercorn_config]   # optional; merged over the proxy defaults
        graceful_timeout = 120
        shutdown_timeout = 30
        keep_alive_timeout = 5
```

Notes:

- `hypercorn_config` is only honoured when it is a non-empty dict; it is merged over the built-in defaults, but `bind`, `use_reloader = False`, and `workers = 1` are always re-enforced by the application (§4.11).
- `inference_test_key` is **not** configurable: it is generated fresh (15 random alphanumeric characters) on every configurator run and exists only in memory (§4.5, §7.2).

### 9.3 `model_config.toml` reference

One TOML table per model, keyed by an arbitrary model id (by convention the Hugging Face repository id, e.g. `["mlx-community/Qwen3.5-122B-A10B-mxfp4"]`). The key is what the supervisor shows in the model-selection menu; it is **not** what clients send (clients use `active_model_name`). Required structure (validated by `populate_models_config`, §4.5):

```toml
["mlx-community/Qwen3.5-122B-A10B-mxfp4"]

    ["mlx-community/Qwen3.5-122B-A10B-mxfp4".system_config]
        model_server = "LM"          # required: "LM" → mlx_lm.server, "VLM" → mlx_vlm.server
        rel_path = "Qwen3.5-122B-A10B-mxfp4"  # required: subdirectory under models_path
        active = true                # required: show in the selection menu
        access_keys = []             # optional: bearer tokens accepted by the proxy (§6.2 step 7)

        ["mlx-community/Qwen3.5-122B-A10B-mxfp4".system_config.request_inject]
        # optional: deep-merged into every JSON request body; client values win (§6.2 step 3)
        # e.g. reasoning_effort = "high", temperature = 0.3

    ["mlx-community/Qwen3.5-122B-A10B-mxfp4".model_config]
        # optional: server CLI parameters; each key becomes a flag (§4.9)
        temp = 0.5
        top_p = 0.95
        top_k = 20
        max_tokens = 32000
        chat_template_args = { thinking = true }   # non-primitives are JSON-serialised
```

Rules:

- `system_config` must be a dict containing `rel_path`, `active`, and `model_server`; `model_server` must be `VLM` or `LM`; `model_config` must be a dict. A model file with no entries raises.
- `model_config` keys are translated to CLI flags: underscores become dashes, `None` values / empty dicts / the `model` key are skipped, primitives are stringified, everything else is JSON-serialised. `host`, `port`, and `log_level` are injected automatically from `mlx_server_config` (§4.9).
- `access_keys`: an empty (or absent) list means no authentication. The proxy additionally always accepts the per-run `inference_test_key` (§6.2 step 7).
- `request_inject` applies to JSON request bodies only; it is skipped for non-JSON or empty bodies.

### 9.4 Runtime-generated values

`inference_test_key` (§4.5) is the only value that appears in no configuration file. It is generated in the supervisor, travels to the proxy inside `--common_app_data`, is used by the inference health check's `Authorization` header (§8.2), and is accepted by the proxy's authentication check alongside `access_keys` (§6.2). Because it is regenerated on every start, any client or script that hard-coded it from a previous run stops working after a restart — use a real `access_keys` entry for persistent clients.

---

## 10. Dependencies

### Platform

- **macOS on Apple Silicon only** — MLX is Apple's array framework for Apple Silicon; the classifier in `pyproject.toml` is `Operating System :: MacOS :: MacOS X`.
- **Python 3.13 or later** (`requires-python = ">=3.13"`; the code uses `tomllib`, `str | None` unions, and modern stdlib APIs).
- **`lsof`** — used to find the PID listening on a port (standard on macOS).
- **Git** — for the git-checkout installation workflow.
- **`hf` (Hugging Face CLI)** — for downloading models (`install_models.md`); not required at runtime.

### Python packages (runtime)

Declared in both `pyproject.toml` (`[project].dependencies`) and `requirements.txt`:

| Package | Role |
|---|---|
| `mlx-lm` | Apple's LLM inference package; provides `mlx_lm.server` (the internal server for `LM` models) |
| `mlx-vlm` | Vision-language extension; provides `mlx_vlm.server` (the internal server for `VLM` models) |
| `quart` | Async ASGI web framework (a Flask-compatible API) used to build the proxy |
| `hypercorn` | Async ASGI server that runs the Quart proxy app |
| `httpx` | Async HTTP client used by the proxy to forward requests to the MLX server |

Everything else the application uses is Python standard library: `tomllib` (config), `urllib.request` (health probes), `subprocess` / `os.kill` / `signal` (process control), `json`, `secrets`, `argparse`, `asyncio`.

### Development

The `[project.optional-dependencies].dev` group is currently empty; there is no test suite or linter configuration in the repository.

---

## 11. Running the application and using the API

### 11.1 Git-checkout workflow (recommended)

Follow `installation_guide.md`: clone the repository, create a virtual environment, and install dependencies:

```bash
cd ~
git clone https://github.com/mabennett1973/mlx-server-proxy.git
cd ~/mlx-server-proxy
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Download and configure models as described in `install_models.md` (models live under `~/llm-models` by default and must be listed in `config/model_config.toml`).

**Start:**

```bash
cd ~/mlx-server-proxy
source .venv/bin/activate
python start.py
```

The script prompts for a model selection, starts both servers, runs the health checks, prints a summary, and exits. The servers keep running as detached processes. Alternatively use the `Start-LLM.command` desktop shortcut (copy to Desktop and `chmod +x` per the installation guide), which does the same inside the venv.

**Stop:**

```bash
python stop.py        # or the Stop-LLM.command shortcut
```

SIGTERMs the proxy first, then the MLX server, waits for the ports to free up (offering a force-kill if they do not), and removes the pid files.

**Restart / switch model:** run `python stop.py`, then `python start.py` and choose a different model. Starting while a server is already running for a *different* model is refused by design.

### 11.2 PyPI installation workflow

The package is published as `mab73-mlx-server-proxy`. Install it into your environment:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install mab73-mlx-server-proxy
```

Two differences from the git workflow:

1. **No console scripts are defined** in `pyproject.toml`, so invoke the modules directly:

   ```bash
   python -m mab73_mlx_server_proxy.start_llm    # start
   python -m mab73_mlx_server_proxy.stop_llm     # stop
   ```

2. **Configuration files must be provided explicitly.** The built-in default config paths assume the git-checkout directory layout and do not exist inside `site-packages`. Create your own copies of `app_config.toml` and `model_config.toml` (e.g. in `~/mlx-server-proxy-config/`) and point the environment variables at them before starting:

   ```bash
   export MLX_PROXY_APP_CONFIG_FILE=~/mlx-server-proxy-config/app_config.toml
   export MLX_PROXY_MODEL_CONFIG_FILE=~/mlx-server-proxy-config/model_config.toml
   python -m mab73_mlx_server_proxy.start_llm
   ```

   The supervisor spawns the proxy with `sys.executable -m mab73_mlx_server_proxy.functions.proxy_server`, which resolves correctly from `site-packages`, and the state (including config-derived values) is passed to the proxy via `--common_app_data`, so the proxy needs no environment setup of its own.

### 11.3 Using the OpenAI-compatible API

The proxy (default `http://<host>:9121`) speaks the OpenAI Chat Completions API. Key points for clients:

- **Base URL:** `http://<host>:9121/v1` (the internal MLX server on port 9130 is loopback-only and should not be used directly).
- **Model name:** always use the `active_model_name` alias (default `mlx.server.local.active`). The proxy rewrites it to the real model path; any other model name is rejected with a 400 `model_not_loaded` error. Omitting `model` is also accepted.
- **Authentication:** only required when the selected model defines a non-empty `access_keys` list in `model_config.toml`. Send the key as `Authorization: Bearer <key>`. With no access keys configured, no header is needed.
- **Defaults:** the model's `request_inject` parameters are applied to every request, and the model's `model_config` values (temperature, top_p, etc.) are baked into the server at startup — clients only need to send `messages` (plus optional overrides such as `stream` or `max_tokens`).

**curl:**

```bash
curl http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <your-access-key>" \
  -d '{
        "model": "mlx.server.local.active",
        "messages": [{"role": "user", "content": "Hello!"}],
        "stream": false
      }'
```

**OpenAI Python SDK:**

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:9121/v1",
    api_key="<your-access-key>",   # any non-empty string if no access_keys are configured
)

response = client.chat.completions.create(
    model="mlx.server.local.active",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(response.choices[0].message.content)
```

**Generic agent configuration** (for tools that accept an OpenAI-compatible endpoint, e.g. coding agents, chat UIs, LangChain/OpenAI-compatible integrations):

```json
{
  "provider": "openai-compatible",
  "base_url": "http://<machine-ip>:9121/v1",
  "api_key": "<your-access-key>",
  "model": "mlx.server.local.active"
}
```

Because the proxy binds to `0.0.0.0` by default, it is reachable from other machines on the LAN — set `access_keys` and/or restrict `proxy_host` if you do that. Streaming (`"stream": true`) is fully supported and relayed chunk-by-chunk.

---
## 12. Diagnostics

The commands below assume default configuration (proxy on port 9121, MLX server on port 9130, working directory `~/mlx-server-proxy/run`) and are run on the machine hosting the servers. Replace `<your-access-key>` where the selected model has `access_keys` configured; omit the `Authorization` header otherwise.

### 12.1 Proxy server (port 9121)

**Health endpoint** — reports whether the proxy is up and whether it can reach the internal MLX server:

```bash
curl -s http://127.0.0.1:9121/health | python -m json.tool
```

Expected when healthy (HTTP 200):

```json
{
    "status": "healthy",
    "model_name": "mlx-community/Qwen3.5-122B-A10B-mxfp4",
    "model": "/Users/me/llm-models/Qwen3.5-122B-A10B-mxfp4",
    "mlx_server": "connected"
}
```

If the internal server is down the endpoint returns HTTP 503 with `"status": "degraded"` and `"mlx_server": "disconnected"`.

**Model listing** — the id should be the `active_model_name` alias, not the raw path:

```bash
curl -s http://127.0.0.1:9121/v1/models | python -m json.tool
```

**Chat completion (non-streaming):**

```bash
curl -s http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <your-access-key>" \
  -d '{
        "model": "mlx.server.local.active",
        "messages": [{"role": "user", "content": "Reply with exactly: proxy ok"}],
        "stream": false,
        "max_tokens": 64
      }' | python -m json.tool
```

Expected: HTTP 200 with an OpenAI-style body containing `choices[0].message.content`.

**Chat completion (streaming)** — `-N` disables curl buffering so SSE chunks appear as they arrive:

```bash
curl -N -s http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <your-access-key>" \
  -d '{
        "model": "mlx.server.local.active",
        "messages": [{"role": "user", "content": "Count to five"}],
        "stream": true
      }'
```

**Error-path checks:**

```bash
# Wrong model name → 400 with error.code "model_not_loaded"
curl -s http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model": "some/other-model", "messages": [{"role": "user", "content": "hi"}]}'

# Bad/missing key on a protected model → 401 with error.code "incorrect_key" or "bad_header"
curl -s http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer wrong-key" \
  -d '{"model": "mlx.server.local.active", "messages": [{"role": "user", "content": "hi"}]}'
```

### 12.2 Internal MLX server (port 9130, loopback only)

The internal server is the upstream `mlx_lm`/`mlx_vlm` server; it expects the **resolved model path** as the model id (use the `model` value reported by the proxy's `/health` endpoint).

**Model listing:**

```bash
curl -s http://127.0.0.1:9130/v1/models | python -m json.tool
```

**Chat completion:**

```bash
curl -s http://127.0.0.1:9130/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
        "model": "/Users/me/llm-models/Qwen3.5-122B-A10B-mxfp4",
        "messages": [{"role": "user", "content": "Reply with exactly: mlx ok"}],
        "stream": false,
        "max_tokens": 64
      }' | python -m json.tool
```

If this works but the proxy path (§12.1) does not, the problem is in the proxy (auth, model-name rewriting, or forwarding); if this fails, check `mlx_logfile.log`.

### 12.3 Process and log inspection

```bash
# Recorded PIDs (JSON: {"pid": ..., "model": ...})
cat ~/mlx-server-proxy/run/proxy_srvr.pid
cat ~/mlx-server-proxy/run/mlx_srvr.pid

# Actual listeners on the two ports (compare with the pid files)
lsof -nP -iTCP:9121 -sTCP:LISTEN
lsof -nP -iTCP:9130 -sTCP:LISTEN

# Live logs (both are truncated on every start)
tail -f ~/mlx-server-proxy/run/proxy_logfile.log
tail -f ~/mlx-server-proxy/run/mlx_logfile.log

# Verify a recorded PID is alive
kill -0 $(python -c "import json;print(json.load(open('$HOME/mlx-server-proxy/run/proxy_srvr.pid'))['pid'])")
```

A healthy system shows: both pid files present, `lsof` PIDs matching them, `/health` returning 200 `healthy`, and a successful completion through the proxy.

---

## 13. Known issues and caveats

### Log Level Behavior

#### Overview

The MLX server may emit log entries at INFO level despite `mlx_log_level = "WARNING"` in `config/app_config.toml`. This behavior stems from upstream package limitations, not proxy configuration issues.

#### Log Patterns by Model Path

| Model Path | Log Pattern | Source |
|---|---|---|
| **VLM** (`mlx-vlm`) | `INFO: 127.0.0.1:port - "POST /v1/..."` | `mlx-vlm/server/cli.py` -> `uvicorn.run()` |
| **LM** (`mlx-lm`) | `127.0.0.1 - - [...] "GET /v1/..."` | `http.server.BaseHTTPRequestHandler.log_message()` |

#### Root Cause

**VLM Path:** The `mlx-vlm` package (Neywa-Labs) calls `uvicorn.run()` in `mlx_vlm/server/cli.py` (lines 518-524) without passing the `log_level` parameter. Uvicorn defaults to INFO level with `propagate=False`, bypassing root logger settings.

**LM Path:** The `mlx-lm` package (Apple) uses Python's stdlib `http.server.ThreadingHTTPServer`. The `BaseHTTPRequestHandler.log_message()` method writes access logs directly to `stderr` without log-level checks.

#### Proxy Configuration

The proxy correctly passes log level settings:

```python
# In mlx_mgr.py
model_params['model_config']['log_level'] = CommonAppData.mlx_server_config['mlx_log_level']

# Results in CLI argument:
# --log-level WARNING
```

#### Workarounds

##### Option 1: Accept Current Behavior

Log files are truncated on every start, preventing unbounded growth.

##### Option 2: Wrapper Module

Create wrapper modules that inject `log_level` before calling upstream servers:

**VLM Wrapper** (`src/mab73_mlx_server_proxy/vlm_server_wrapper.py`):

```python
import os
import uvicorn

# Patch uvicorn.run to inject log_level
original_run = uvicorn.run
def patched_run(*args, **kwargs):
    if 'log_level' not in kwargs:
        kwargs['log_level'] = os.environ.get('APC_MLX_LOG_LEVEL', 'WARNING')
    return original_run(*args, **kwargs)
uvicorn.run = patched_run

# Call the real CLI
from mlx_vlm.server.cli import main as cli_main
cli_main()
```

**LM Wrapper** (`src/mab73_mlx_server_proxy/lm_server_wrapper.py`):

```python
import os
import logging
from http.server import BaseHTTPRequestHandler

# Patch log_message to respect log level
original_log_message = BaseHTTPRequestHandler.log_message
def patched_log_message(self, format, *args):
    log_level = os.environ.get('APC_MLX_LOG_LEVEL', 'WARNING')
    if logging.getLogger().isEnabledFor(getattr(logging, log_level.upper(), logging.WARNING)):
        pass  # Suppress access logs
    original_log_message(self, format, *args)

BaseHTTPRequestHandler.log_message = patched_log_message

# Call the real server
from mlx_lm.server import main as lm_main
lm_main()
```

**Update `mlx_mgr.py`** to set the environment variable and use wrappers:

```python
# In start_mlx_server(), before subprocess.Popen:
process_env['APC_MLX_LOG_LEVEL'] = mlx_config['model_config']['log_level']

# Update start_command for VLM:
if model_server == 'VLM':
    start_command = [sys.executable, "-u", "-m", "vlm_server_wrapper"]
else:
    start_command = [sys.executable, "-u", "-m", "lm_server_wrapper"]
```

##### Option 3: Output Filtering

Modify `mlx_mgr.py` to filter log patterns when writing to the log file:

```python
import re

LOG_FILTER_PATTERNS = [
    re.compile(r'^INFO: '),                          # uvicorn INFO lines
    re.compile(r'^\d+\.\d+\.\d+\.\d+ - - \['),      # http.server access logs
]

def should_log(line):
    return not any(pattern.match(line) for pattern in LOG_FILTER_PATTERNS)
```

#### References

- `mlx-vlm` repository: [Neywa-Labs/mlx-vlm](https://github.com/Neywa-Labs/mlx-vlm)
- `mlx-lm` repository: [ml-explore/mlx-lm](https://github.com/ml-explore/mlx-lm)
- `mlx-lm` referenced commit: `86e9b35` (tool/reasoning parsing bug fix)


