import os

from pathlib import Path
from copy import deepcopy


from ..classes.common_app_data import CommonAppData

def calc_local_model_name():
    model_name = CommonAppData.active_model_key

    if not model_name:
        raise Exception('No active model is selected.')

    try:
        model_params = CommonAppData.avail_models_conf[model_name]
        models_path = CommonAppData.general_config['models_path']
        models_path = Path(models_path).expanduser().resolve() / model_params['system_config']['rel_path']
    except Exception:
        raise Exception('Error determining local model name.')

    if not models_path.is_dir():
        raise Exception(f'Path does not exist for local model {model_name} at {models_path}')
    CommonAppData.model_name_res = str(models_path)


def generate_process_env():
    app_root = Path(__file__).resolve().parents[3]
    src_dir = app_root / "src"

    env_copy = os.environ.copy()

    if (src_dir / "mab73_mlx_server_proxy").is_dir():
        existing_pythonpath = env_copy.get("PYTHONPATH", "")

        env_copy["PYTHONPATH"] = (
            str(src_dir)
            if not existing_pythonpath
            else f"{src_dir}{os.pathsep}{existing_pythonpath}"
        )

    return env_copy


def deep_merge(first: dict, second: dict) -> dict:
    result = deepcopy(first)

    for key, value in second.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)

    return result