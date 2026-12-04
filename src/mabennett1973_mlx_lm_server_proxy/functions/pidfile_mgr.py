import json
import os

from ....config import llm_config

def get_pidfile_name(pid_type):
    if pid_type == 'proxy':
        return llm_config.PROXY_PID_FILE
    elif pid_type == 'llm':
       return llm_config.MLX_PID_FILE
    else:
        raise Exception(f'Pidfie type should be proxy or llm: {pid_type}')


def get_pidfile(pid_type):
    pidfile_name = get_pidfile_name(pid_type)
    pidfile_dir = os.path.expanduser(llm_config.WORKING_DIR)
    pidfile = os.path.join(pidfile_dir, pidfile_name)

    if not os.path.isdir(pidfile_dir):
        return {"pid": None, 'model': None}

    if not os.path.isfile(pidfile):
        return {"pid": None, 'model': None}
    
    try:
        with open(pidfile, "r") as f:
            file_data_raw = f.read().strip()
    except Exception as err:
        raise Exception(f'Error reading {pid_type} pid file.') from err

    if len(file_data_raw) < 1:
        return {"pid": None, 'model': None}

    try:
        pid_data = json.loads(file_data_raw)
    except Exception as err:
        raise Exception(f'Failed to read json for {pid_type} pidfile read.') from err

    if not isinstance(pid_data, dict):
        raise Exception(f'Invalid data from pidfile: {pid_type}')

    return{
        "pid": pid_data.get('pid'),
        "model": pid_data.get('model'),
    }


def write_pidfile(pid_type, pid_id, model_name_res=None):
    pidfile_name = get_pidfile_name(pid_type)
    pidfile_dir = os.path.expanduser(llm_config.WORKING_DIR)
    pidfile = os.path.join(pidfile_dir, pidfile_name)

    os.makedirs(pidfile_dir, exist_ok=True)

    if not isinstance(pid_id, int):
        raise Exception(f'Pid for {pid_type} should be type int.')

    if model_name_res != None and not isinstance(model_name_res, str):
        raise Exception(f'Model for {pid_type} should be type int.')

    try:
        pid_data_str = json.dumps({
            "pid": pid_id,
            "model": model_name_res
        })
    except Exception as err:
        raise Exception('Failed to stringify json for pid file write') from err

    try:
        with open(pidfile, "w") as f:
            f.write(pid_data_str)
    except Exception as err:
        raise Exception(f'Error writing {pid_type} pid file.') from err


def clear_pidfile(pid_type):
    pidfile_name = get_pidfile_name(pid_type)
    pidfile_dir = os.path.expanduser(llm_config.WORKING_DIR)
    pidfile = os.path.join(pidfile_dir, pidfile_name)

    if not os.path.isdir(pidfile_dir):
        return False

    if not os.path.isfile(pidfile):
        return False

    try:
        if os.path.exists(pidfile):
            os.remove(pidfile)
            return True
    except Exception as err:
        raise Exception(f'Error removing {pid_type} pid file.') from err