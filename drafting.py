from pathlib import Path
import sys

app_root = Path(__file__).resolve().parent
src_dir = app_root / "src"
if (src_dir / "mab73_mlx_server_proxy").is_dir():
    sys.path.insert(0, str(src_dir))



from mab73_mlx_server_proxy import start_llm


from mab73_mlx_server_proxy.functions import param_configurator
from mab73_mlx_server_proxy.classes.common_app_data import CommonAppData



if __name__ == '__main__':
    # start_llm.main()
    param_configurator.run_configurator()

    print(CommonAppData.proxy_server_config)