import sys
import os
import subprocess
import signal
import urllib.error
import urllib.request
import time
import json

from pathlib import Path

from ..classes.common_app_data import CommonAppData

def get_model_settings():
    if not CommonAppData.active_model_key:
        raise Exception('Model not selected')

    print(f'Retrieving model settings for {CommonAppData.active_model_key}.')

    try:
        model_params = CommonAppData.avail_models_conf[CommonAppData.active_model_key]

        model_params['model_config']['host'] = CommonAppData.mlx_server_config['mlx_host']
        model_params['model_config']['port'] = CommonAppData.mlx_server_config['mlx_port']
        model_params['model_config']['log_level'] = CommonAppData.mlx_server_config['mlx_log_level']

        return model_params
    
    except Exception as err:
        raise Exception('Model configuration error') from err


def mlx_server_listening(port=None, return_models=False):
    if port is None:
        port = CommonAppData.mlx_server_config['mlx_port']

    models_url = f"http://127.0.0.1:{port}/v1/models"
    
    print(f'Checking mlx server listening at {models_url}.')

    try:
        request = urllib.request.Request(
            models_url,
            method="GET",
        )

        with urllib.request.urlopen(
            request,
            timeout=3,
        ) as response:

            if response.status != 200:
                return False

            body = json.loads(
                response.read().decode("utf-8")
            )

        if not return_models:
            return True

    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        ConnectionError,
    ):
        return False

    return [
        model.get("id")
        for model in body.get("data", [])
    ]


def wait_for_mlx_server():
    start_time = time.monotonic()
    attempt = 0
    port = CommonAppData.mlx_server_config['mlx_port']
    
    while time.monotonic() - start_time < CommonAppData.general_config['ready_timeout']:
        attempt += 1

        try:
            listening = mlx_server_listening()

            if listening:
                elapsed = time.monotonic() - start_time
                print(f'Mlx server ready on port {port} ({elapsed:.1f}s, attempt {attempt}).')

                return True

            print(f'︕ Waiting for mlx server on port {port} after {attempt} attempts.')


        except Exception:
            print(f'︕ Waiting for mlx server on port {port} after {attempt} attempts.')

        time.sleep(CommonAppData.general_config['retry_interval'])

    raise Exception (f'MLX server did not achieve ready after {attempt} attempt(s)')


def mlx_inference_health_check(port=None):
    if port is None:
        port=CommonAppData.mlx_server_config['mlx_port']

    start_time = time.monotonic()
    safety_count = 0

    model = CommonAppData.active_model_key
    chat_url = f"http://127.0.0.1:{port}/v1/chat/completions"

    print(f'Running inference healthcheck for model {model} at {chat_url}.')

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": (
                    "Reply with exactly: I am operational."
                ),
            }
        ],
        "chat_template_kwargs": {
            "enable_thinking": False
        },
        "stream": False,
        "max_tokens": CommonAppData.general_config['health_check_max_tokens']
    }

    inference_test_key = CommonAppData.general_config.get('inference_test_key', "INF_TEST_KDNPRKDNCHGKEPFWD_INF_TEST")

    request = urllib.request.Request(
        chat_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {inference_test_key}"
        },
        method="POST",
    )

    while safety_count < 20:
        safety_count += 1

        try:
            with urllib.request.urlopen(
                request,
                timeout=CommonAppData.general_config['health_check_timeout'],
            ) as response:

                status = response.status

                body = json.loads(
                    response.read().decode("utf-8")
                )

        except urllib.error.HTTPError as err:
            if err.code == 503 and time.monotonic() - start_time < CommonAppData.general_config['ready_timeout'] and safety_count < 20:
                print(f'Server not ready for inference test on request {safety_count}, awaiting retry.')
                time.sleep(CommonAppData.general_config['retry_interval'])
                continue
            raise Exception(f"✗ Inference check, HTTP error: {err.code}.") from err

        except urllib.error.URLError as err:
            raise Exception(f"✗ Inference check, could not contact server: {err}") from err

        except TimeoutError:
            raise Exception("✗ Inference check, inference request timed out.")

        except json.JSONDecodeError:
            raise Exception("✗ Inference check, server returned invalid JSON.")

    print(f"Inference check, HTTP status: {status}")

    if status != 200:
        raise Exception(f"✗ Inference check, Health check failed with HTTP status {status}.")

    choices = body.get("choices", [])

    if not choices:
        raise Exception("✗ Inference check, response contained no choices.")

    choice = choices[0]

    finish_reason = choice.get("finish_reason")

    message = choice.get("message", {})

    content = message.get("content")

    print(f"Inference check, finish reason: {finish_reason}")

    # --------------------------------------------------------
    # Normal completion
    # --------------------------------------------------------

    if finish_reason == "stop" and content:
        print("Inference check, model response:")
        print(content)

        return True

    # --------------------------------------------------------
    # Truncated, but still usable
    # --------------------------------------------------------

    if finish_reason == "length" and content:
        print("Inference check, model response:")
        print(content)
        print("⚠ Inference check, response reached the token limit.")

        return True

    # --------------------------------------------------------
    # Token limit reached with no usable final content
    # --------------------------------------------------------

    if finish_reason == "length" and not content:
        print("⚠ Inference check, model reached the token limit without returning final content.")
        raise Exception("✗ Inference check, no usable response was received.")


    # --------------------------------------------------------
    # Unexpected completion state
    # --------------------------------------------------------

    print(
        f"✗ Inference check, unexpected finish_reason: "
        f"{finish_reason}"
    )

    if content:
        print("Inference check, model response:")
        print(content)

    raise Exception("✗ Inference check failure.")


def get_pid_on_mlx_port():
    port = CommonAppData.mlx_server_config['mlx_port']
    print(f"Getting PID for process on MLX port {port}.")

    try:
        result = subprocess.run(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            capture_output=True,
            text=True,
            check=False,
        )

        pids = result.stdout.strip().splitlines()
        return int(pids[0]) if pids else None

    except (ValueError, OSError) as exc:
        print(f"Failed to find PID on port {port}: {exc}")
        return None


def start_mlx_server():
    model_name = CommonAppData.active_model_key
    model_name_res = CommonAppData.model_name_res

    if not model_name or not model_name_res:
        raise Exception(f'Active model not set or resolved.')

    print(f'Starting mlx server for model {model_name_res}.')
    mlx_config = get_model_settings()

    working_dir = Path(CommonAppData.general_config['working_dir']).expanduser().resolve()
    
    try:
        working_dir.mkdir(parents=True, exist_ok=True)
    except Exception as err:
        raise Exception(f'Failed to create working directory: {working_dir}.')

    log_file = working_dir / CommonAppData.mlx_server_config['mlx_log_file']
    
    model_arg_list = []
    model_arg_list.append('--model')
    model_arg_list.append(str(CommonAppData.model_name_res))

    model_server = mlx_config['system_config'].get('model_server')

    for setting_key, setting_value in mlx_config.get('model_config', {}).items():
        if setting_value is None or setting_key in ['model']:
            continue

        if isinstance(setting_value, (int, str, float, bool)):
            rslv_value = str(setting_value)
        else:
            if isinstance(setting_value, dict) and not setting_value:
                continue
            try:
                rslv_value = json.dumps(setting_value)
            except Exception:
                raise Exception(f'Failed to json parse non primitive setting: {setting_key}')

        rslv_key = f'--{setting_key.replace('_', '-')}'
        
        model_arg_list.append(rslv_key)
        model_arg_list.append(rslv_value)

    server_variant = 'mlx_vlm' if model_server == 'VLM' else 'mlx_lm'

    start_command = [
        sys.executable, "-u", "-m", server_variant, "server",
        *model_arg_list
    ]

    # Disable APC and disk-backed storage for MLX-VLM
    process_env = os.environ.copy()
    process_env['APC_ENABLED'] = '0'
    process_env['APC_DISK_ENABLED'] = '0'

    try:
        log_file_ref = open(log_file, "w")
    except Exception as err:
        raise Exception(f'Failed to open mlx log file: {log_file_ref}.') from err

    try:
        process = subprocess.Popen(
            start_command,
            env=process_env,
            stdin=subprocess.DEVNULL,
            stdout=log_file_ref,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    finally:
        log_file_ref.close()

    return process.pid


def stop_mlx_server(pid):
    print(f'Stopping mlx server for process pid {pid}.')
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    
    except ProcessLookupError:
        return True
    
    except PermissionError:
        raise Exception(f'Permission denied while stopping the MLX process at pid {pid}.')