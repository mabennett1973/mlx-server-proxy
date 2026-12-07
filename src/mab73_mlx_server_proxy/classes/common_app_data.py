import json

class CommonAppData:
    general_config: dict = {}
    proxy_server_config: dict = {}
    mlx_server_config: dict = {}
    avail_models_conf: dict = {}
    active_model_key: str | None = None
    model_name_res: str | None = None

    @classmethod
    def to_json(cls) -> str:
        return json.dumps({
            "general_config": cls.general_config,
            "proxy_server_config": cls.proxy_server_config,
            "mlx_server_config": cls.mlx_server_config,
            "avail_models_conf": cls.avail_models_conf,
            "active_model_key": cls.active_model_key,
            "model_name_res": cls.model_name_res,
        })

    @classmethod
    def from_json(cls, json_data: str) -> None:
        """Populate CommonAppData from a JSON string."""

        if not isinstance(json_data, str) or not json_data.strip():
            raise ValueError("Configuration JSON must be a non-empty string.")

        try:
            data = json.loads(json_data)
        except json.JSONDecodeError as err:
            raise ValueError(
                f"Invalid configuration JSON: {err}"
            ) from err

        if not isinstance(data, dict):
            raise ValueError("Configuration JSON must contain an object.")

        required_fields = {
            "general_config": dict,
            "proxy_server_config": dict,
            "mlx_server_config": dict,
            "avail_models_conf": dict,
            "active_model_key": (str, type(None)),
            "model_name_res": (str, type(None)),
        }

        # Validate all fields before updating the class
        for field, expected_type in required_fields.items():
            if field not in data:
                raise ValueError(f"Missing required configuration field: '{field}'.")

            if not isinstance(data[field], expected_type):
                raise ValueError(
                    f"Invalid type for '{field}'. "
                    f"Expected {expected_type}, "
                    f"received {type(data[field]).__name__}."
                )

        # Populate class only after successful validation
        cls.general_config = data["general_config"]
        cls.proxy_server_config = data["proxy_server_config"]
        cls.mlx_server_config = data["mlx_server_config"]
        cls.avail_models_conf = data["avail_models_conf"]
        cls.active_model_key = data["active_model_key"]
        cls.model_name_res = data["model_name_res"]