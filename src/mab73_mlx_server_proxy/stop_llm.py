import time

from .functions import messenger
from .functions import mlx_mgr
from .functions import proxy_mgr
from .functions import pidfile_mgr
from .functions import param_configurator
from .classes.common_app_data import CommonAppData

def shutdown_proxy_server():
    messenger.print_section('Proxy server shutdown')
    try:
        proxy_pid_data = pidfile_mgr.get_pidfile('proxy')

        if proxy_pid_data['pid']:
            proxy_mgr.stop_proxy_server(proxy_pid_data['pid'])
   
        proxy_stop_count = 0
        sleep_time = 5
        while proxy_mgr.proxy_server_listening() and proxy_stop_count < 3:
            proxy_stop_count += 1
            time.sleep(sleep_time)


        if proxy_mgr.proxy_server_listening():
            messenger.print_failure(f"A service is still running on the Proxy server port {CommonAppData.proxy_server_config['proxy_port']} after {proxy_stop_count * sleep_time}s.", False)

            choice = input(f"Do you wish to attempt a force shutdown for the service on port {CommonAppData.proxy_server_config['proxy_port']} (Y/N): ")

            if choice.lower() not in ['y', 'yes']:
                raise Exception(f'Failed to shutdown service on port {CommonAppData.proxy_server_config['proxy_port']}.')

            proxy_port_pid = proxy_mgr.get_pid_on_proxy_port()
            if proxy_port_pid:
                proxy_mgr.stop_proxy_server(proxy_port_pid)
                time.sleep(5)
                if proxy_mgr.proxy_server_listening() or proxy_mgr.get_pid_on_proxy_port():
                    raise Exception(f'Failed to shutdown service on port {CommonAppData.proxy_server_config['proxy_port']}.')

        messenger.print_status_ok('Proxy server shutdown.')

    except Exception as err:
        messenger.print_failure(
            f"Proxy server error: {err}",
            False
        )

    try:
        pidfile_mgr.clear_pidfile('proxy')
        messenger.print_status_ok('Proxy pid data cleared.')
    except Exception as err:
        messenger.print_failure(
            f"Pid error: {err}",
            False
        )


def shutdown_mlx_server():
    messenger.print_section('MLX server shutdown')
    try:
        mlx_pid_data = pidfile_mgr.get_pidfile('llm')

        if mlx_pid_data['pid']:
            mlx_mgr.stop_mlx_server(mlx_pid_data['pid'])

        mlx_stop_count = 0
        sleep_time = 5
        while mlx_mgr.mlx_server_listening() and mlx_stop_count < 3:
            mlx_stop_count += 1
            time.sleep(sleep_time)

        if mlx_mgr.mlx_server_listening():
            messenger.print_failure(f"A service is still running on the MLX server port {CommonAppData.mlx_server_config['mlx_port']} after {mlx_stop_count * sleep_time}s.", False)

            choice = input(f"Do you wish to attempt a force shutdown for the service on port {CommonAppData.mlx_server_config['mlx_port']} (Y/N): ")

            if choice.lower() not in ['y', 'yes']:
                raise Exception(f'Failed to shutdown service on port {CommonAppData.mlx_server_config['mlx_port']}.')

            mlx_port_pid = mlx_mgr.get_pid_on_mlx_port()
            if mlx_port_pid:
                mlx_mgr.stop_mlx_server(mlx_port_pid)
                time.sleep(5)
                if mlx_mgr.mlx_server_listening():
                    raise Exception(f'Failed to shutdown service on port {CommonAppData.mlx_server_config['mlx_port']}.')

        messenger.print_status_ok('Mlx server shutdown.')
    except Exception as err:
        messenger.print_failure(
            f"Mlx server shutdown error: {err}",
            False
        )

    try:
        pidfile_mgr.clear_pidfile('llm')
        messenger.print_status_ok('Mlx pid data cleared.')
    except Exception as err:
        messenger.print_failure(
            f"Mlx pid shutdown error: {err}",
            False
        )


def main():
    messenger.print_heading('Shutdown Servers')
    param_configurator.run_configurator()
    shutdown_proxy_server()
    shutdown_mlx_server()


if __name__ == "__main__":
    main()