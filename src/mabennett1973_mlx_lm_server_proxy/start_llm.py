import sys
import traceback

import functions.messenger as messenger
import functions.mlx_mgr as mlx_mgr
import functions.proxy_mgr as proxy_mgr
import functions.utils as utils
import functions.pidfile_mgr as pidfile_mgr
import stop_llm

from ...config import llm_config, models_config

def model_selector():
    filtered_models = {key: value for key, value in models_config.MODELS.items() if value.get('active', False) is True}

    model_keys = list(filtered_models.keys())

    model_count = len(model_keys)

    if model_count < 1:
        raise Exception('There are no active models. Check models config.')

    print()
    print("? Please select an option: ")
    print("---------------------------")
    for i, option in enumerate(model_keys, start=1):
        print(f"{i}. {option}")

    while True:
        print()
        choice = input("Enter required model (q to quit): ")

        if choice == 'q' or choice == 'Q':
            print('Exiting..........')
            sys.exit(0)

        try:
            choice = int(choice)
        except:
            print(f"\nYou must enter a number from the list.\n")
            continue

        if choice > len(model_keys):
            print(f"\nYou must enter a number from the list.\n")
            continue

        selected = model_keys[choice - 1]
        messenger.print_status_ok(f"Selected model: {selected}")
        return selected


def is_mlx_available(model_name_res):
    try:
        messenger.print_message('Checking MLX Status')
        if not mlx_mgr.mlx_server_listening():
            pidfile_mgr.clear_pidfile('llm')
            messenger.print_status_ok('Ready to start MLX server')
            return 'START'

    
        pid_data = pidfile_mgr.get_pidfile('llm')

        port_usr_pid = mlx_mgr.get_pid_on_mlx_port()

        if not pid_data['pid']:
            messenger.print_failure(f'Port {llm_config.MLX_PORT} is not free for MLX, taken by pid {port_usr_pid}.')

        if pid_data['pid'] != port_usr_pid:
            messenger.print_failure(f'MLX server pid misalignment, occupied by: {port_usr_pid} / registered by: {pid_data['pid']}.')

        if pid_data['model'] == model_name_res:
            messenger.print_status_ok(f'MLX already running for model {model_name_res}.')
            return 'RUNNING'

        messenger.print_failure(f'MLX server running with different model {pid_data['model']}.')
    except Exception as err:
        traceback.print_exc()
        messenger.print_failure(f'MLX server availability check error: {err}')


def is_proxy_available(model_name_res):
    try:
        messenger.print_message('Checking Proxy Status')
        if not proxy_mgr.proxy_server_listening():
            pidfile_mgr.clear_pidfile('proxy')
            messenger.print_status_ok('Ready to start Proxy server')
            return 'START'

        pid_data = pidfile_mgr.get_pidfile('proxy')
        port_usr_pid = proxy_mgr.get_pid_on_proxy_port()

        if not pid_data['pid']:
            messenger.print_failure(f'Port {llm_config.PROXY_PORT} is not free for Proxy, taken by pid {port_usr_pid}.')

        if pid_data['pid'] != port_usr_pid:
            messenger.print_failure(f'Proxy server pid misalignment, occupied by: {port_usr_pid} / registered by: {pid_data['pid']}.')

        if pid_data['model'] == model_name_res:
            messenger.print_status_ok(f'Proxy already running for model {model_name_res}.')
            return 'RUNNING'

        messenger.print_failure(f'Proxy server running with different model {pid_data['model']}.')
    except Exception as err:
        messenger.print_failure(f'Proxy server availability check error: {err}')


def main():
    messenger.print_heading('Model Selection')
    
    try:
        selected_model = model_selector()
    except Exception as err:
        messenger.print_failure(f'Model selection error: {err}')

    try:
        model_name_res = utils.calc_local_model_name(selected_model)
    except Exception as err:
        messenger.print_failure(f'Model resolution error: {err}')

    messenger.print_heading('Checking Servers Status')

    mlx_start_rdy = is_mlx_available(model_name_res)
    proxy_start_rdy = is_proxy_available(model_name_res)

    try:
        if mlx_start_rdy == 'START':
            messenger.print_heading('Starting MLX Server')
            mlx_pid = mlx_mgr.start_mlx_server(selected_model, model_name_res)
            messenger.print_message(f"Mlx server pid: {mlx_pid}.")
            pidfile_mgr.write_pidfile('llm', mlx_pid, model_name_res)

        mlx_mgr.wait_for_mlx_server()
        mlx_mgr.mlx_inference_health_check(model_name_res)

        messenger.print_status_ok(f'MLX server running with model {model_name_res} on port {llm_config.MLX_PORT}.')

    except Exception as err:
        stop_llm.main()
        traceback.print_exc()
        messenger.print_failure(f'MLX server start failure and system shutdown: {err}')

    try:
        if proxy_start_rdy == 'START':
            messenger.print_heading('Starting Proxy Server')
            proxy_pid = proxy_mgr.start_proxy_server(model_name_res)
            messenger.print_message(f"Proxy server pid: {proxy_pid}.")
            pidfile_mgr.write_pidfile('proxy', proxy_pid, model_name_res)

        proxy_mgr.wait_for_proxy_server()
        proxy_mgr.proxy_inference_health_check(model_name_res)


        messenger.print_status_ok(f'Proxy server running with model {model_name_res} on port {llm_config.PROXY_PORT}.')

    except Exception as err:
        stop_llm.main()
        messenger.print_failure(f'Proxy server start failure and system shutdown: {err}')


if __name__ == "__main__":
    main()