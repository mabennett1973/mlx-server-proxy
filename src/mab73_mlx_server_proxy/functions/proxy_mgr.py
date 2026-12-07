import sys
import os
import subprocess
import signal
import urllib.error
import urllib.request
import time
import json

from pathlib import Path

from . import mlx_mgr
from ..classes.common_app_data import CommonAppData
from .utils import generate_process_env

def proxy_process_exists(pid):
    print(f'Checking proxy process exists for pid {pid}.')
    try:
        os.kill(pid, 0)
        return True

    except ProcessLookupError:
        return False

    except PermissionError:
        return True


def get_pid_on_proxy_port():
    port = CommonAppData.proxy_server_config['proxy_port']
    print(f"Getting PID for process on proxy port {port}.")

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


def proxy_server_listening(port=None):
    if port is None:
        port = CommonAppData.proxy_server_config['proxy_port']

    proxy_url = f"http://127.0.0.1:{port}/health"

    print(f'Checking proxy server listening at {proxy_url}.')

    try:
        request = urllib.request.Request(
            proxy_url,
            method="GET",
        )

        with urllib.request.urlopen(
            request,
            timeout=3,
        ) as response:

            if response.status != 200:
                return False

        try:
            body = json.loads(
                response.read().decode("utf-8"),
                indent=2
            )

            print(f'ℹ Proxy server health check response:\n{body}')

        except Exception:
            pass

        return True

    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        ConnectionError,
    ):
        return False


def wait_for_proxy_server():
    start_time = time.monotonic()
    attempt = 0
    port = CommonAppData.proxy_server_config['proxy_port']

    while time.monotonic() - start_time < CommonAppData.general_config['ready_timeout']:
        attempt += 1

        try:
            listening = proxy_server_listening()

            if listening:
                elapsed = time.monotonic() - start_time
                print(f'Proxy server ready on port {port} ({elapsed:.1f}s, attempt {attempt}).')

                return True

            print(f'︕ Waiting for proxy server on port {port} after {attempt} attempts.')

        except Exception:
            print(f'︕ Waiting for proxy server on port {port} after {attempt} attempts.')

        time.sleep(CommonAppData.general_config['retry_interval'])

    raise Exception (f'Proxy server did not achieve ready after {attempt} attempt(s)')


def proxy_inference_health_check(port=None):
    if port is None:
        port = CommonAppData.proxy_server_config['proxy_port']

    return mlx_mgr.mlx_inference_health_check(port)


def start_proxy_server():
    print(f'Starting proxy server for model {CommonAppData.model_name_res}.')

    CommonAppData.general_config['working_dir']
    working_dir = Path(CommonAppData.general_config['working_dir']).expanduser().resolve()

    try:
        working_dir.mkdir(parents=True, exist_ok=True)
    except Exception as err:
        raise Exception(f'Failed to create working directory: {working_dir}.')
    
    log_file = working_dir / CommonAppData.proxy_server_config['proxy_log_file']

    start_command = [
        sys.executable, "-u", "-m",
        "mab73_mlx_server_proxy.functions.proxy_server",
        "--common_app_data", CommonAppData.to_json()
        # "--host", str(CommonAppData.proxy_server_config['proxy_host']),
        # "--port", str(CommonAppData.proxy_server_config['proxy_port']),
        # "--model", str(CommonAppData.model_name_res)
    ]

    try:
        log_file_ref = open(log_file, "w")
    except Exception as err:
        raise Exception(f'Failed to open proxy log file: {log_file}.') from err

    try:
        process = subprocess.Popen(
            start_command,
            cwd=Path.cwd(),
            env=generate_process_env(),
            stdin=subprocess.DEVNULL,
            stdout=log_file_ref,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    finally:
        log_file_ref.close()
    
    return process.pid


def stop_proxy_server(pid):
    print(f'Stopping proxy server for process pid {pid}.')
    try:
        os.kill(pid, signal.SIGTERM)
        return True
    
    except ProcessLookupError:
        return True
    
    except PermissionError as err:
        raise Exception('Permission denied while stopping the Proxy process') from err
