from pathlib import Path

from ....config import llm_config, models_config

def calc_local_model_name(model_name):
    try:
        model_params = models_config.MODELS[model_name]
        models_path = Path(llm_config.MODELS_PATH).expanduser().resolve() / model_params['rel_path']

    except Exception:
        raise Exception('Error determining local model name.')

    if not models_path.is_dir():
        raise Exception(f'Path does not exist for local model {model_name} at {models_path}')

    return str(models_path)
