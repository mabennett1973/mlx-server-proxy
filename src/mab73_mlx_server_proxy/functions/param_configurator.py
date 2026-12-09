import tomllib
import secrets
import string

from pathlib import Path
from os import getenv

from ..classes.common_app_data import CommonAppData

GEN_CONFIG_REQ = [
    {'param_name': 'working_dir', 'param_type': str, 'default': '~/mlx-server-proxy/run'},
    {'param_name': 'ready_timeout', 'param_type': int, 'default': 30},
    {'param_name': 'connect_timeout', 'param_type': int, 'default': 10},
    {'param_name': 'retry_interval', 'param_type': int, 'default': 2},
    {'param_name': 'health_check_timeout', 'param_type': int, 'default': 120},
    {'param_name': 'health_check_max_tokens', 'param_type': int, 'default': 256},
    {'param_name': 'models_path', 'param_type': str, 'default': '~/llm-models'},
    {'param_name': 'active_model_name', 'param_type': str, 'default': 'mlx.server.local.active'},
    {'param_name': 'inference_test_key', 'param_type': str, 'default': 'INF_TEST_KDNPRKDNCHGKEPFWD_INF_TEST'}
]

PROXY_SERV_CONFIG_REQ = [
    {'param_name': 'proxy_host', 'param_type': str, 'default': '0.0.0.0'},
    {'param_name': 'proxy_port', 'param_type': str, 'default': '9121'},
    {'param_name': 'proxy_pid_file', 'param_type': str, 'default': 'proxy_srvr.pid'},
    {'param_name': 'proxy_log_file', 'param_type': str, 'default': 'proxy_logfile.log'},
    {'param_name': 'proxy_log_level', 'param_type': str, 'default': 'WARNING'},
]

MLX_SERV_CONFIG_REQ = [
    {'param_name': 'mlx_host', 'param_type': str, 'default': '127.0.0.1'},
    {'param_name': 'mlx_port', 'param_type': str, 'default': '9130'},
    {'param_name': 'mlx_pid_file', 'param_type': str, 'default': 'mlx_srvr.pid'},
    {'param_name': 'mlx_log_file', 'param_type': str, 'default': 'mlx_logfile.log'},
    {'param_name': 'mlx_log_level', 'param_type': str, 'default': 'WARNING'},
]


def get_config_data() -> dict:
    this_file_dir = Path(__file__).parent
    default_model_conf_path = this_file_dir.parent.parent.parent / 'config/model_config.toml'
    default_app_conf_path = this_file_dir.parent.parent.parent / 'config/app_config.toml'

    model_conf_path = str(getenv('MLX_PROXY_MODEL_CONFIG_FILE', default_model_conf_path))
    app_conf_path = str(getenv('MLX_PROXY_APP_CONFIG_FILE', default_app_conf_path))

    resolved_model_conf_path = Path(model_conf_path).expanduser()
    resolved_app_conf_path = Path(app_conf_path).expanduser()
    
    if not Path.is_file(resolved_model_conf_path):
        raise Exception(f'Model configuration file not found at \'{resolved_model_conf_path}\'.')

    if not Path.is_file(resolved_app_conf_path):
        raise Exception(f'App configuration file not found at \'{resolved_app_conf_path}\'.')

    try:
        with resolved_model_conf_path.open("rb") as f:
            model_configs = tomllib.load(f)
    except Exception as err:
        raise Exception(f'Error processing model configuration file {resolved_model_conf_path}: {err}') from err

    try:
        with resolved_app_conf_path.open("rb") as f:
            app_conf = tomllib.load(f)
    except Exception as err:
        raise Exception(f'Error processing app configuration file {resolved_app_conf_path}: {err}') from err

    return {
        'app_conf': app_conf,
        'model_configs': model_configs
    }


def populate_app_config(app_conf_data: dict):
    for params in GEN_CONFIG_REQ:
        CommonAppData.general_config[params['param_name']] = params['param_type'](
            app_conf_data.get(
                'general_config', {}
            ).get(
                params['param_name'], params['default']
            )
        )

    CommonAppData.general_config['inference_test_key'] = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(15))

    for params in PROXY_SERV_CONFIG_REQ:
        CommonAppData.proxy_server_config[params['param_name']] = params['param_type'](
            app_conf_data.get(
                'proxy_server_config', {}
            ).get(
                params['param_name'], params['default']
            )
        )

    hypercorn_config = app_conf_data.get('proxy_server_config', {}).get('hypercorn_config', {})

    if hypercorn_config and isinstance(hypercorn_config, dict):
        CommonAppData.proxy_server_config['hypercorn_config'] = hypercorn_config
    
    for params in MLX_SERV_CONFIG_REQ:
        CommonAppData.mlx_server_config[params['param_name']] = params['param_type'](
            app_conf_data.get(
                'mlx_server_config', {}
            ).get(
                params['param_name'], params['default']
            )
        )


def populate_models_config(models_conf_data: dict):
    if not models_conf_data:
        raise Exception('No models are configured in models configuration file.')

    for model_name, model_params in models_conf_data.items():     
        system_config = model_params.get('system_config', None)
        model_config = model_params.get('model_config', {})

        if not isinstance(system_config, dict):
            raise Exception(f'Model {model_name} does not contain system configuration (system_config).')

        for req_key in ['rel_path', 'active', 'model_server']:
            if req_key not in system_config:
                raise Exception(f'Model {model_name} does not contain {req_key} in system configuration (system_config).')

        if system_config['model_server'] not in ['VLM', 'LM']:
            raise Exception(f'Model {model_name} has invalid model server: {system_config['model_server']}.')

        if not isinstance(model_config, dict):
            raise Exception(f'Model {model_name} has invalid model config (model_config), should be type dict.')

    CommonAppData.avail_models_conf = models_conf_data

        
def run_configurator():
    config_data = get_config_data()
    populate_app_config(config_data['app_conf'])
    populate_models_config(config_data['model_configs'])



        


    

    




