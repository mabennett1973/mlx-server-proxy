import json
import os

from ..classes.common_app_data import CommonAppData

def get_pidfile_name(pid_type):
    if pid_type == 'proxy':
        req_filename = CommonAppData.proxy_server_config['proxy_pid_file']

    elif pid_type == 'llm':
        req_filename = CommonAppData.mlx_server_config['mlx_pid_file']
   
    else:
        raise Exception(f'Pidfie type should be proxy or llm: {pid_type}')

    if not req_filename:
        raise Exception(f'Pid file name not specified for {pid_type}')

    return req_filename


def get_pidfile(pid_type):
    pidfile_name = get_pidfile_name(pid_type)
    pidfile_dir = os.path.expanduser(CommonAppData.general_config['working_dir'])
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


def write_pidfile(pid_type, pid_id):
    pidfile_name = get_pidfile_name(pid_type)
    pidfile_dir = os.path.expanduser(CommonAppData.general_config['working_dir'])
    pidfile = os.path.join(pidfile_dir, pidfile_name)

    os.makedirs(pidfile_dir, exist_ok=True)

    if not isinstance(pid_id, int):
        raise Exception(f'Pid for {pid_type} should be type int.')

    if CommonAppData.model_name_res is not None and not isinstance(CommonAppData.model_name_res, str):
        raise Exception(f'Resolved model path for {pid_type} should be type string.')

    try:
        pid_data_str = json.dumps({
            "pid": pid_id,
            "model": CommonAppData.model_name_res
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
    pidfile_dir = os.path.expanduser(CommonAppData.general_config['working_dir'])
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