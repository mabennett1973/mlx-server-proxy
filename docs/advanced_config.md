# MLX-Server-Proxy Advanced Configuration

## Introduction

This application comes with a preconfigured `app_config.toml` file that provides an operating environment to start both the mlx server for inference and the front facing proxy server that facilitates greater control. However, users and developers may wish to have greater control over configuration. Therefore, the following app config parameters are exposed.

## General configuration

The `general_config` block of the configuration sets params that are common across the application.

- `working_dir`: The working directory is where the application will save process identification (pid) files and log files. The default is `'~/mlx-server-proxy/run'`, which for an installation pulled from GitHub in accordance with the installation_guide.md would put the run folder inside the application main folder. The working directory path can be set to any folder to which the application has write access.

- `ready_timeout`: The maximum time in seconds to wait for the MLX server to become ready and start listening on its configured port. During startup, the application polls the MLX server until it responds or this timeout is reached. Default: `30`

- `connect_timeout`: The timeout in seconds for establishing connections to the MLX server and for individual HTTP requests (read/write/pool). This controls how long to wait before considering a connection attempt or request as failed. Default: `10`

- `retry_interval`: The interval in seconds between retry attempts when waiting for the MLX server to become ready or when retrying failed operations. Default: `2`

- `health_check_timeout`: The maximum time in seconds to wait for the inference health check to complete. The health check sends a test prompt to the model and waits for a response to verify the model is operational. Default: `120`

- `health_check_max_tokens`: The maximum number of tokens to request in the inference health check test. This limits how much the model can generate during the operational verification test. Default: `256`

- `models_path`: The path to the directory containing installed MLX models. This should point to the root folder where your MLX models are stored. Default: `'~/llm-models'`

- `active_model_name`: The name that will be used to identify the active model in API responses. This allows you to use a consistent model name in your client applications regardless of the actual model path. Default: `'mlx.server.local.active'`

## MLX server configuration

The `mlx_server_config` block provides application level parameters for the inference server.

- `mlx_host`: The hostname or IP address where the MLX inference server will listen. This is the internal server that handles model inference. Default: `'127.0.0.1'`

- `mlx_port`: The TCP port number on which the MLX inference server will listen for connections. The proxy server forwards requests to this port. Default: `'9130'`

- `mlx_pid_file`: The filename for storing the process ID (PID) of the MLX server process. This file is created in the `working_dir` and is used to manage the server lifecycle. Default: `'mlx_srvr.pid'`

- `mlx_log_file`: The filename for the MLX server log output. All logs from the inference server are written to this file in the `working_dir`. Default: `'mlx_logfile.log'`

- `mlx_log_level`: The logging level for the MLX server. Valid values are standard Python logging levels: `'DEBUG'`, `'INFO'`, `'WARNING'`, `'ERROR'`, `'CRITICAL'`. Default: `'WARNING'`

## Proxy server configuration

The `proxy_server_config` block provides application level parameters for the proxy server.

- `proxy_host`: The hostname or IP address on which the proxy server will listen. Set to `'0.0.0.0'` to accept connections from any network interface, or specify a specific IP/hostname. Default: `'0.0.0.0'`

- `proxy_port`: The TCP port number on which the proxy server will listen. This is the public-facing port that client applications connect to. Default: `'9121'`

- `proxy_pid_file`: The filename for storing the process ID (PID) of the proxy server process. This file is created in the `working_dir` and is used to manage the server lifecycle. Default: `'proxy_srvr.pid'`

- `proxy_log_file`: The filename for the proxy server log output. All logs from the proxy are written to this file in the `working_dir`. Default: `'proxy_logfile.log'`

- `proxy_log_level`: The logging level for the proxy server. Valid values are standard Python logging levels: `'DEBUG'`, `'INFO'`, `'WARNING'`, `'ERROR'`, `'CRITICAL'`. Default: `'WARNING'`

### Proxy server hypercorn configuration

Within the `proxy_server_config` is a sub block `hypercorn_config` that can be used to further configure the proxy. These params are passed directly to the config of Hypercorn, therefore see Hypercorn documentation for greater detail. The following defaults are set, that can be overridden.

- `loglevel`: The logging level for Hypercorn. This defaults to the overall `proxy_log_level` setting. To change the logging level specifically for Hypercorn while keeping the application log level different, use this parameter. Default: `'WARNING'` (inherited from `proxy_log_level`)

- `accesslog`: The file path for access logs. Set to `null` or `None` to disable access logging. When enabled, each HTTP request is logged here. Default: `null` (access logging disabled)

- `errorlog`: The file path for error logs. Set to `'-'` to write to stderr. Default: `'-'`

- `graceful_timeout`: The time in seconds to wait for existing connections to complete during a graceful shutdown. This allows in-flight requests to finish before the server stops. Default: `120`

- `shutdown_timeout`: The time in seconds to wait for the server to shut down before forcing termination. If graceful shutdown takes longer than this, remaining connections are terminated. Default: `30`

- `keep_alive_timeout`: The time in seconds to wait for the next request before closing an idle keep-alive connection. This controls how long persistent connections remain open. Default: `5`

The following defaults are set that cannot be overridden by the `hypercorn_config` block.

- `bind`: This sets the proxy host and port. To change these, use the settings in `proxy_server_config` (`proxy_host` and `proxy_port`).

- `use_reloader`: Set to `false` to ensure Hypercorn does not start another subprocess that would stop the shutdown process working. Setting to `true` would result in a subprocess to the subprocess that would not be stopped on app exit.

- `workers`: Set to `1` as numerous workers would not be beneficial as the inference engine would become the processing bottleneck.

## Model configuration

Model-specific settings are configured in `model_config.toml`. Each model has its own section with the following parameters:

### System configuration (`system_config`)

- `model_server`: Specifies which MLX server variant to use. Set to `'LM'` for language models (mlx-lm) or `'VLM'` for vision-language models (mlx-vlm).

- `rel_path`: The relative path to the model within the `models_path` directory.

- `active`: Boolean flag indicating whether this model is available for use.

- `access_keys`: An optional list of API keys that grant access to this model. If not provided or empty, no authentication is required.

- `request_inject`: An optional dictionary of parameters that will be merged into every completion request for this model. This allows setting default values for parameters like `temperature`, `top_p`, `max_tokens`, etc.

## Environment variables

The application can be configured using environment variables. To override the configuration file locations, set the environment variables before starting the application.

- `MLX_PROXY_APP_CONFIG_FILE`: Path to the application configuration file (default: `config/app_config.toml`)

- `MLX_PROXY_MODEL_CONFIG_FILE`: Path to the model configuration file (default: `config/model_config.toml`)
