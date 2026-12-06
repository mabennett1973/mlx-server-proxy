# MLX-LM-Server-Proxy — Technical Description

## 1. Overview

`mabennett1973-mlx-lm-server-proxy` is a small Python control-plane for running
local large language models on **Apple Silicon** via the
[`mlx-lm`](https://github.com/ml-explore/mlx-lm) inference server. It is not an
inference engine itself; instead it orchestrates two cooperating processes and
sits in front of the real model server to give clients a **stable, model-agnostic
endpoint**.

The two processes are:

1. **The MLX-LM server** — the upstream inference engine, started as
   `python -m mlx_lm server`. It binds to loopback only
   (`127.0.0.1:9130` by default) and serves the OpenAI-compatible API
   (`/v1/models`, `/v1/chat/completions`, …).
2. **The proxy server** — a [Quart](https://palletsprojects.com/quart/)
   (async Flask) application started by this project. It binds to all
   interfaces (`0.0.0.0:9121` by default) and forwards requests to the MLX
   server.

The central design idea is **model-name abstraction**. Whichever model is loaded,
the proxy advertises a single fixed model id — `mlx.server.local.active`
(configurable via `ACTIVE_MODEL_NAME`). Clients always send
`"model": "mlx.server.local.active"`; the proxy rewrites that to the real,
currently-loaded model name before forwarding. This means a client (e.g. an IDE
or chat tool) does not need to be reconfigured every time the operator swaps the
underlying model.

The project also provides a simple interactive lifecycle: a start script that
lets the operator pick a model and brings up both servers (with readiness and
inference health checks), and a stop script that tears them down gracefully.

---

## 2. Architecture

```
                        ┌──────────────────────────────────────────────┐
   Client (IDE / chat)  │                This project                  │
   ───────────────────► │  ┌────────────────────────────────────────┐  │
   http://host:9121/... │  │  Proxy server (Quart)  0.0.0.0:9121    │  │
   "model":             │  │  - /health                             │  │  ───────────► MLX /v1/models
   "mlx.server.local.   │  │  - /v1/models  (rewrites id)           │  │
    active"             │  │  - catch-all proxy (rewrites model)    │  │
                        │  └────────────────────────────────────────┘  │
                        │            │  http://127.0.0.1:9130/...      │
                        │            ▼                                 │
                        │  ┌────────────────────────────────────────┐  │
                        │  │  MLX-LM server  127.0.0.1:9130         │  │
                        │  │  (python -m mlx_lm server)             │  │
                        │  └────────────────────────────────────────┘  │
                        └──────────────────────────────────────────────┘
```

- The **proxy** is the only externally reachable component. It is stateless
  except for the name of the currently loaded model, which is passed to it at
  start-up via `--model`.
- The **MLX server** is reachable only from the local machine; the proxy is the
  sole intended client.
- **`start_llm.py` / `stop_llm.py`** are the operator-facing entry points. They
  manage process lifecycle, readiness polling, health checks, and PID-file
  bookkeeping. They are not long-running services; they start the daemons and
  exit.

---

## 3. Repository layout

```
.
├── config/
│   ├── __init__.py
│   ├── llm_config.py            # Global runtime configuration (hosts, ports,
│   │                            #   paths, timeouts, log levels, model name)
│   └── models_config.py         # Model catalogue: defaults, allowed-arg
│                                #   whitelist, and per-model settings
├── src/
│   └── mabennett1973_mlx_lm_server_proxy/
│       ├── __init__.py
│       ├── start_llm.py         # Entry point: select model, start both servers
│       ├── stop_llm.py          # Entry point: stop both servers
│       └── functions/
│           ├── __init__.py
│           ├── messenger.py     # Console output helpers (headings, OK/failure)
│           ├── pidfile_mgr.py   # Read / write / clear PID + model state files
│           ├── mlx_mgr.py       # MLX server lifecycle, readiness, health check
│           ├── proxy_mgr.py     # Proxy server lifecycle, readiness, health check
│           ├── proxy_server.py  # The Quart proxy application itself
│           └── utils.py         # Resolve a model id to a local filesystem path
├── docs/
│   ├── installation_guide.md
│   ├── install_models.md
│   └── technical_description.md # This document
├── Start-LLM.command            # macOS desktop shortcut → start_llm.py
├── Stop-LLM.command             # macOS desktop shortcut → stop_llm.py
├── requirements.txt             # mlx-lm, httpx, quart
├── pyproject.toml               # Packaging / tooling metadata
└── README.md
```

---

## 4. Component responsibilities

### `config/llm_config.py`
Module-level constants that define the global runtime environment: which hosts
and ports the two servers bind to, where working files (PID files and logs) are
stored, all timeout/retry values, log levels, the local model directory, and the
virtual "active model" name. See §9.1 for a full reference.

### `config/models_config.py`
The model catalogue. Defines:
- `mlx_lm_defaults` — baseline sampling parameters merged into every model.
- `MLX_ARGUMENTS` — a whitelist of the only keys a model entry may contain that
  are forwarded to the `mlx_lm server` command line.
- `MODELS` — a dictionary keyed by Hugging Face repository id, each value being
  that model's settings. See §9.2 for a full reference.

### `functions/messenger.py`
Pure presentation helpers for the console UI used by the start/stop scripts:
`print_heading`, `print_section`, `print_status_ok`, `print_message`, and
`print_failure` (which optionally raises `SystemExit(1)` when `critical=True`).

### `functions/pidfile_mgr.py`
Manages the on-disk state that records which process is running each server and
which model it is serving. Each PID file is a small JSON object
`{"pid": <int>, "model": <str|null>}`. Functions:
- `get_pidfile(pid_type)` — read and parse the file; returns
  `{"pid": None, "model": None}` if the directory or file is absent.
- `write_pidfile(pid_type, pid_id, model_name_res=None)` — create the working
  directory if needed and write the JSON state.
- `clear_pidfile(pid_type)` — remove the file if present.
- `get_pidfile_name(pid_type)` — map `'proxy'`/`'llm'` to the configured file
  name.

### `functions/mlx_mgr.py`
Everything related to the upstream MLX server:
- `get_model_settings(model_name)` — merge a model's catalogue entry with the
  global host/port/log-level and return the effective settings.
- `mlx_server_listening(port, return_models=False)` — probe
  `http://127.0.0.1:<port>/v1/models`; returns `True`/`False`, or the list of
  model ids when `return_models` is set.
- `wait_for_mlx_server()` — poll until the server answers or `READY_TIMEOUT`
  elapses.
- `mlx_inference_health_check(model, port)` — issue a real (non-streaming)
  chat completion and validate the response. See §8.
- `get_pid_on_mlx_port()` — use `lsof` to find the PID listening on the MLX port.
- `start_mlx_server(model_name, model_name_res)` — build the CLI argument list
  from the model settings and launch `python -u -m mlx_lm server …` as a new
  session, logging to the MLX log file. Returns the child PID.
- `stop_mlx_server(pid)` — send `SIGTERM` to the given PID.

### `functions/proxy_mgr.py`
The mirror of `mlx_mgr` for the proxy process:
- `proxy_process_exists(pid)` — `os.kill(pid, 0)` liveness probe.
- `get_pid_on_proxy_port()` — `lsof` lookup on the proxy port.
- `proxy_server_listening(port)` — probe `http://127.0.0.1:<port>/health`.
- `wait_for_proxy_server()` — poll until ready or `READY_TIMEOUT`.
- `proxy_inference_health_check(model_name_res, port)` — delegates to
  `mlx_mgr.mlx_inference_health_check` against the proxy port, proving the whole
  path (proxy → MLX) works.
- `start_proxy_server(model_name_res)` — launch the proxy module with
  `--host/--port/--model`, logging to the proxy log file. Returns the child PID.
- `stop_proxy_server(pid)` — send `SIGTERM`.

### `functions/proxy_server.py`
The actual Quart application (see §6). It is the only component that receives
client traffic.

### `functions/utils.py`
- `calc_local_model_name(model_name)` — resolve a catalogue model id to an
  absolute local path (`MODELS_PATH / rel_path`) and verify the directory
  exists. This resolved path is what is passed to `mlx_lm server --model`.

### `start_llm.py` / `stop_llm.py`
Operator entry points (see §5).

---

## 5. Runtime flow

### 5.1 Startup — `start_llm.py`

`main()` runs the following sequence:

1. **Model selection** (`model_selector`). Filters `MODELS` to entries whose
   `active` flag is `True`, prints a numbered menu, and reads the operator's
   choice (a number, or `q` to quit). If no model is active it raises.
2. **Model resolution** (`utils.calc_local_model_name`). Converts the chosen
   catalogue id into an absolute local path under `MODELS_PATH`. If the
   directory does not exist, startup aborts.
3. **MLX availability check** (`is_mlx_available`).
   - If nothing is listening on the MLX port, the stale MLX PID file is cleared
     and the result is `START`.
   - If something *is* listening, it cross-checks the PID file against the PID
     actually bound to the port (via `lsof`). It reports failures for: a missing
     PID file, a PID mismatch, or a running server that is serving a *different*
     model. If the running server is already serving the requested model, the
     result is `RUNNING` (no restart).
4. **Proxy availability check** (`is_proxy_available`). Identical logic against
   the proxy port and proxy PID file.
5. **Start MLX** (only if `START`). Launches the MLX server, records its PID and
   model in the MLX PID file, then blocks in `wait_for_mlx_server()` and runs
   `mlx_inference_health_check()`. On any failure it calls `stop_llm.main()` to
   roll the whole system back down and reports the failure.
6. **Start proxy** (only if `START`). Launches the proxy, records its PID and
   model in the proxy PID file, then blocks in `wait_for_proxy_server()` and
   runs `proxy_inference_health_check()` (which exercises the full proxy → MLX
   path). On failure it likewise shuts everything down.

Because the availability checks are idempotent, re-running `start_llm.py` with a
model that is already loaded is a no-op for that server, while switching to a
different model triggers a stop-and-restart of the affected server.

### 5.2 Shutdown — `stop_llm.py`

`main()` shuts down the **proxy first**, then the **MLX server** (reverse of the
start order), via `shutdown_proxy_server()` and `shutdown_mlx_server()`. Each:

1. Reads the relevant PID file and, if a PID is present, sends `SIGTERM`.
2. Polls the server's listening state for up to 3 × 5 s (15 s) to confirm it has
   stopped.
3. If it is still listening, prompts the operator to attempt a **force shutdown**
   (re-deriving the PID from the port via `lsof` and signalling it again).
4. Clears the PID file.

Individual failures are reported but do not abort the remaining shutdown steps,
so the operator always gets a best-effort full teardown.

---

## 6. The proxy server (`proxy_server.py`)

The proxy is a Quart app (`app = Quart(__name__)`) with `strict_slashes = False`
and its logger level set from `PROXY_LOG_LEVEL`. It is started with three
arguments: `--host`, `--port`, and `--model` (the resolved local model path).
The `--model` value is stored in the module-global `CURRENT_MODEL` and is the
name that incoming `mlx.server.local.active` requests are rewritten to.

### 6.1 Routes

- **`GET /health`** — probes the MLX server (`mlx_server_listening()`). Returns
  `200` with `{"status": "healthy", "model": …, "mlx_server": "connected"}` when
  the MLX server is reachable, otherwise `503` with `status: "degraded"` and
  `mlx_server: "disconnected"`. This is the endpoint the readiness poller uses.

- **`GET /v1/models`** — forwards to the MLX server's `/v1/models`, then
  **rewrites the response**: it keeps the first model entry's metadata but
  replaces its `id` with `ACTIVE_MODEL_NAME` and sets `object: "model"`, so the
  client only ever sees the single virtual model. Any non-200, malformed,
  non-dict, or empty upstream response is passed through unchanged.

- **`/<path:path>` (catch-all)** — forwards `GET/POST/PUT/DELETE/PATCH/OPTIONS/HEAD`
  to the MLX server at the same path. This is where chat completions and all
  other API calls flow.

### 6.2 Request handling in the catch-all

1. If `CURRENT_MODEL` is `None` (no model loaded) it returns `503`.
2. The request body is read once as raw bytes. If it is JSON it is parsed and
   validated (must be an object; `stream`, if present, must be a boolean).
3. **Model rewriting**: if the request's `model` equals the active virtual name,
   it is replaced with `CURRENT_MODEL` and the body re-serialised. If the
   request names a *different* real model, a `400 model_not_loaded` error is
   returned.
4. Incoming headers are filtered (see §6.3) and forwarded.
5. The upstream request is sent with `stream=True` so the body is not buffered.

### 6.3 Header filtering

`filter_headers` strips hop-by-hop headers (per RFC 7230: `connection`,
`keep-alive`, `proxy-authenticate`, `proxy-authorization`, `te`, `trailer`,
`transfer-encoding`, `upgrade`, `proxy-connection`) plus `host`. When the body is
being re-serialised it also drops `content-encoding` and `content-length`. Any
extra headers named in the request's `Connection` header are removed as well.

### 6.4 Streaming vs. non-streaming responses

- **Streaming** (`stream: true`): an async generator yields upstream bytes as
  they arrive (`upstream.aiter_bytes()`), so tokens are relayed to the client in
  real time. The response timeout is disabled (`response.timeout = None`). The
  generator's `finally` block closes the upstream stream and the client.
- **Non-streaming**: the full upstream body is read and returned as a single
  `Response`.

In both cases the upstream status code and filtered headers are preserved.

### 6.5 Error mapping

Upstream failures are translated into OpenAI-style JSON error bodies
(`{"error": {message, type, param, code}}`):

| Condition | HTTP | `code` |
|---|---|---|
| MLX server unreachable (`httpx.ConnectError`) | 503 | `mlx_unavailable` |
| Upstream timeout (`httpx.TimeoutException`) | 504 | `mlx_timeout` |
| Other `httpx.HTTPError` | 502 | `internal_error` |
| Unexpected exception | 500 | `internal_error` |
| Invalid JSON body | 400 | `invalid_json` |
| Non-object JSON body | 400 | `invalid_json` |
| `stream` not a boolean | 400 | `invalid_stream` |
| Model not loaded | 400 | `model_not_loaded` |
| No model loaded at all | 503 | `no_model_loaded` |

---

## 7. State management (PID files)

The start/stop scripts persist minimal state so that a later run can tell what
is already running and how to stop it. Two files live in `WORKING_DIR`:

| File (config) | Default name | Records |
|---|---|---|
| `MLX_PID_FILE` | `mlx_srvr.pid` | The MLX server PID and the model it serves |
| `PROXY_PID_FILE` | `proxy_srvr.pid` | The proxy PID and the model it serves |

Each file contains a single JSON object:

```json
{ "pid": 12345, "model": "/Users/…/llm-models/Qwen3.5-122B-A10B-mxfp4" }
```

Lifecycle:
- **Written** by `start_llm.py` immediately after a server is launched.
- **Read** by both start (availability checks) and stop (to find the PID to
  signal).
- **Cleared** when a server is found not to be listening (stale file) or after a
  successful shutdown.

The PID recorded in the file is cross-checked against the PID actually bound to
the port (via `lsof -nP -iTCP:<port> -sTCP:LISTEN -t`). A mismatch is reported as
a "PID misalignment", which typically means an unrelated process grabbed the
port.

---

## 8. Health checks

Two distinct checks are used, at different levels:

### 8.1 Readiness (port-level)
`wait_for_mlx_server()` / `wait_for_proxy_server()` poll their respective
endpoints (`/v1/models` for MLX, `/health` for the proxy) every `RETRY_INTERVAL`
seconds until they respond or `READY_TIMEOUT` seconds have elapsed. This only
proves the process is accepting connections — it does **not** prove the model is
loaded and usable.

### 8.2 Inference (functional)
`mlx_inference_health_check(model, port)` sends a real, non-streaming chat
completion:

```json
{
  "model": "<model>",
  "messages": [{"role": "user",
                "content": "Reply with exactly: I am operational."}],
  "chat_template_kwargs": {"enable_thinking": false},
  "stream": false,
  "max_tokens": <HEALTH_CHECK_MAX_TOKENS>
}
```

The request is given `HEALTH_CHECK_TIMEOUT` seconds. The response is then
classified by `finish_reason`:

- `stop` with content → **pass**.
- `length` with content → **pass** (with a warning that the token limit was hit).
- `length` with no content → **fail** (no usable output).
- any other `finish_reason` → **fail**.

Running this check against the **proxy** port (`proxy_inference_health_check`)
validates the entire chain: client → proxy (model rewrite) → MLX → back.

---

## 9. Configuration

All configuration is plain Python in `config/`. There are two files:
`llm_config.py` (global runtime settings) and `models_config.py` (the model
catalogue). Neither is loaded via environment variables or a config file; values
are edited directly in source.

### 9.1 Global configuration — `config/llm_config.py`

| Setting | Default | Type | Purpose |
|---|---|---|---|
| `MLX_HOST` | `"127.0.0.1"` | str | Interface the MLX server binds to. Loopback-only by default so the model server is not exposed to the network; the proxy is the only client. Passed to MLX as `--host`. |
| `PROXY_HOST` | `"0.0.0.0"` | str | Interface the proxy binds to. All interfaces by default so remote clients can reach the LLM through the proxy. Passed to the proxy as `--host`. |
| `MLX_PORT` | `9130` | int | TCP port for the MLX server. Used for readiness/health probes, as the proxy's upstream target, and for `lsof` PID lookups. |
| `PROXY_PORT` | `9121` | int | TCP port for the proxy (the client-facing port). Used for readiness/health probes, `lsof` lookups, and as the proxy's `--port`. |
| `WORKING_DIR` | `"~/mlx-lm-server-proxy/run"` | str | Directory (created if missing) that holds the PID files and log files. `~` is expanded. |
| `PROXY_PID_FILE` | `"proxy_srvr.pid"` | str | File name (within `WORKING_DIR`) for the proxy PID/model state. |
| `MLX_PID_FILE` | `"mlx_srvr.pid"` | str | File name (within `WORKING_DIR`) for the MLX PID/model state. |
| `PROXY_LOG_FILE` | `"proxy_logfile.log"` | str | File name (within `WORKING_DIR`) for the proxy's stdout/stderr. Truncated (`"w"`) on each start. |
| `MLX_LOG_FILE` | `"mlx_logfile.log"` | str | File name (within `WORKING_DIR`) for the MLX server's stdout/stderr. Truncated on each start. |
| `READY_TIMEOUT` | `30` | int (s) | Maximum time to wait for a server to become ready during start-up polling. Also reused as the `read` timeout for the proxy's `/v1/models` upstream call. |
| `CONNECT_TIMEOUT` | `10` | int (s) | `connect`/`write`/`pool` timeouts for the proxy's `/v1/models` upstream `httpx` client. |
| `RETRY_INTERVAL` | `2` | int (s) | Delay between readiness-poll attempts in `wait_for_*_server()`. |
| `HEALTH_CHECK_TIMEOUT` | `120` | int (s) | Timeout for the functional inference health-check request. Generous to allow first-token latency on large models. |
| `HEALTH_CHECK_MAX_TOKENS` | `256` | int | `max_tokens` for the health-check completion — enough to produce the expected short reply without a long generation. |
| `MODELS_PATH` | `"~/llm-models"` | str | Base directory where local model folders live. A model's full path is `MODELS_PATH / <rel_path>`. |
| `MLX_LOG_LEVEL` | `'WARN'` | str | Log level passed to the MLX server as `--log_level`. |
| `PROXY_LOG_LEVEL` | `'WARN'` | str | Log level for the Quart proxy app (`app.logger.setLevel`). |
| `ACTIVE_MODEL_NAME` | `'mlx.server.local.active'` | str | The virtual model id the proxy advertises and that clients must request. The proxy rewrites it to the real loaded model. |

> **Note on the catch-all timeouts.** The generic `/<path:path>` proxy route
> uses the same `CONNECT_TIMEOUT` / `READY_TIMEOUT` config values as the
> `/v1/models` route, with the `read` timeout set to `None` for streaming
> requests so long-lived SSE responses are not cut off.

### 9.2 Model configuration — `config/models_config.py`

This file has three top-level objects.

#### 9.2.1 `mlx_lm_defaults`
Baseline sampling parameters that are merged into **every** model entry via
`**mlx_lm_defaults`. Individual models override any key they define.

| Key | Default | Meaning |
|---|---|---|
| `temp` | `0.0` | Sampling temperature. `0.0` = deterministic (greedy). |
| `top_p` | `1.0` | Nucleus sampling threshold. `1.0` = disabled. |
| `top_k` | `0` | Keep only the top *k* tokens. `0` = disabled. |
| `min_p` | `0` | Minimum probability relative to the top token. `0` = disabled. |
| `max_tokens` | `512` | Default maximum number of generated tokens. |

#### 9.2.2 `MLX_ARGUMENTS`
A **whitelist** of the only keys a model entry may contain that are forwarded to
the `mlx_lm server` command line. Any other non-internal key in a model entry
causes start-up to fail with *"Unrecognised key for MLX server in model config"*.
The current whitelist is:

```
model, adapter_path, host, port, allowed_origins, draft_model,
num_draft_tokens, trust_remote_code, log_level, chat_template,
use_default_chat_template, temp, top_p, top_k, min_p, max_tokens,
chat_template_args, decode_concurrency, prompt_concurrency,
prefill_step_size, prompt_cache_size, prompt_cache, kv_bits,
kv_group_size, quantized_kv_start, pipeline
```

`host`, `port`, and `log_level` are always injected from `llm_config` (see
§9.1); `model` is handled separately as the resolved local path. The remaining
entries are the optional knobs an operator can set per model.

#### 9.2.3 `MODELS`
A dictionary keyed by **Hugging Face repository id** (e.g.
`"mlx-community/Qwen3.5-122B-A10B-mxfp4"`). Each value is that model's settings.
The catalogue is grouped by intended use in comments (heavy general, coding,
medium general, light general, fly).

**Per-model keys:**

| Key | Required | Internal? | Meaning |
|---|---|---|---|
| `rel_path` | yes | yes | Sub-directory name under `MODELS_PATH` where the model files live. Used to build the local path passed to `--model`. **Not** forwarded to MLX. |
| `active` | yes | yes | Whether the model appears in the start-up selector. `True` = selectable; `False` = hidden (kept for reference). **Not** forwarded to MLX. |
| `temp`, `top_p`, `top_k`, `min_p`, `max_tokens` | no | no | Sampling overrides (see `mlx_lm_defaults`). |
| `chat_template_args` | no | no | A dict of chat-template options, JSON-serialised and passed as `--chat-template-args`. Common keys seen in the catalogue: `thinking` (bool), `reasoning_effort` (e.g. `"medium"`), `preserve_thinking` (bool). |
| any other key | no | no | Must be in `MLX_ARGUMENTS` or start-up fails. Used for advanced MLX options (e.g. `kv_bits`, `decode_concurrency`, `draft_model`). |

**Example entry (from the catalogue):**

```python
"mlx-community/Qwen3.5-122B-A10B-mxfp4": {
    **mlx_lm_defaults,
    "rel_path": 'Qwen3.5-122B-A10B-mxfp4',
    "active": True,
    "temp": 0.5,
    "top_p": 0.95,
    "top_k": 20,
    "max_tokens": 32000,
    "chat_template_args": {
        "thinking": True
    }
}
```

#### 9.2.4 How a model entry becomes a command line

`mlx_mgr.start_mlx_server` builds the argument list as follows:

1. Start with `--model <resolved local path>` (from `rel_path` + `MODELS_PATH`).
2. For each key/value in the merged settings (model entry + injected
   `host`/`port`/`log_level`):
   - skip the value if it is `None`;
   - skip the internal keys `model`, `active`, `rel_path`;
   - **reject** any key not in `MLX_ARGUMENTS`;
   - serialise primitives (`int`/`str`/`float`/`bool`) with `str()`, and
     containers (dict/list) with `json.dumps()`;
   - convert the key to a flag by replacing `_` with `-` (so
     `chat_template_args` → `--chat-template-args`).
3. Prepend `python -u -m mlx_lm server` and launch the process in a new session
   (`start_new_session=True`), with stdout/stderr redirected to the MLX log file.

So the example entry above produces (conceptually):

```
python -u -m mlx_lm server \
  --model /Users/…/llm-models/Qwen3.5-122B-A10B-mxfp4 \
  --host 127.0.0.1 --port 9130 --log_level WARN \
  --temp 0.5 --top_p 0.95 --top_k 20 --max_tokens 32000 \
  --chat-template-args '{"thinking": true}'
```

---

## 10. Dependencies

From `requirements.txt`:

| Package | Role |
|---|---|
| `mlx-lm` | The MLX inference server (`python -m mlx_lm server`) and model runtime. Apple Silicon only. The README notes a specific commit (`86e9b35`) is pinned to work around a tool-call / reasoning-marker parsing bug. |
| `quart` | Async web framework used to build the proxy. |
| `httpx` | Async HTTP client used by the proxy to forward requests to the MLX server. |

`pyproject.toml` targets Python `>=3.10` (the installation guide recommends
3.11+) and declares dev extras (`build`, `pytest`, `pytest-cov`, `ruff`,
`mypy`).

---

## 11. Running the application and using the API

**Start** (interactive model picker):

```bash
cd ~/mlx-lm-server-proxy
source .venv/bin/activate
python start_llm.py        # or double-click Start-LLM.command
```

**Stop:**

```bash
python stop_llm.py         # or double-click Stop-LLM.command
```

Once running, clients talk to the **proxy** on port `9121` and always use the
virtual model name:

```bash
# List models (returns the single virtual model)
curl -s http://localhost:9121/v1/models -H "Accept: application/json"

# Streaming chat completion
curl -N http://127.0.0.1:9121/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{
    "model": "mlx.server.local.active",
    "messages": [{"role": "user",
                  "content": "Count from 1 to 5, one per line."}],
    "chat_template_kwargs": {"enable_thinking": false},
    "stream": true
  }'
```

Diagnostics: `lsof -nP -iTCP:9121 -sTCP:LISTEN` shows what is bound to the proxy
port; the MLX port is `9130`.

---

## 12. Known issues and caveats

No known issues remain. The previously tracked items — inconsistent upstream
timeouts, the proxy launch module path, mixed import styles / run path, and the
unused `psutil` dependency — have all been resolved.


