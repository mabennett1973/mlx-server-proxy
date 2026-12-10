# MLX-LM-SERVER-PROXY Advanced configuration.

## Introduction

This application comes with a preconfigured `app_config.toml` file that provides an operating environment to start both the mlx server for inference and the front facing proxy server that facilitates greater control. However, users and developers may wish to have greater control over configuration. Therefore, the following app config parameters are exposed.

## General configuration

The `general_config` block of the configuration sets params that are common across the application.

- `working_dir`: The working directory is where the application will save process identification (pid) files and log files. The default is '~/mlx-server-proxy/run', which for an installation pulled from GitHub in accordance with the installation_guide.md would put the run folder inside the application main folder. The working directory path can be set to any folder to which the application has write access.

- `ready_timeout`: 

- `connect_timeout`: 

- `retry_interval`:

- `health_check_timeout`: 

- `health_check_max_tokens`: 

- `models_path`: 

- `active_models_name`: 

## MLX server configuration

The `mlx_server_config` block provides application level parameters for the inference server.

- `mlx_host`:

- `mlx_port`:

- `mlx_pid_file`:

- `mlx_log_file`:

- `mlx_log_level`:

## Proxy server configuration

The `proxy_server_config` block provides application level parameters for the proxy server.

### Proxy server hypercorn configuration

Within the `proxy_server_config` is a sub block `hypercorn_config` that can be used to futher configure the proxy. These params are passed directly to the config of hypercorn, therefore see hypercorn documentation for greater detail. The following defaults are set, that can be overridden.

- `loglevel` The logging level for hypercorn defaults to the overall logging level for the proxy server. To change this for both, use the `proxy_server_config`.

- `accesslog`: 

- `errorlog`: 

- `graceful_timeout`: 

- `shutdown_timeout`: 

- `keep_alive_timeout`:

The following defaults are set that cannot be overriden by the `hypercorn_config` block.

- `bind`: This sets the proxy host and port. To change these, use the settings in `proxy_server_config`.

- `use_reloader`: Set to false to ensure hypercorn does not start another subprocess that would stop the shutdown process working. Setting to true would result in a subprocess to the subprocess that would not be stopped on app exit.

- `workers`: Set to 1 as numerous workers would not be beneficial as the inference engine would become the processing bottleneck.