import argparse
import json
import httpx
import time

from quart import Quart, Response, jsonify, request

from ....config import llm_config
from . import mlx_mgr

def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=9121)
    parser.add_argument("--model", default=None)
    return parser.parse_args()


CURRENT_MODEL = None
HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "proxy-connection",
}

app = Quart(__name__)
app.url_map.strict_slashes = False
app.logger.setLevel(llm_config.PROXY_LOG_LEVEL.upper())


def error_response(
    message,
    error_type,
    code,
    status,
    param=None,
):
    app.logger.error(f"Sending error response to client:\n{message}\n{error_type}\n{status}\n{param}\n")
    return jsonify({
        "error": {
            "message": message,
            "type": error_type,
            "param": param,
            "code": code,
        }
    }), status


def filter_headers(headers, decoded_body=False):
    """Remove headers that should not be forwarded as-is."""
    excluded = HOP_BY_HOP_HEADERS | {"host"}

    if decoded_body:
        excluded.update({"content-encoding", "content-length"})

    # Remove any additional hop-by-hop headers nominated by Connection.
    connection = headers.get("connection", "")
    excluded.update(
        item.strip().lower()
        for item in connection.split(",")
        if item.strip()
    )

    return {
        key: value
        for key, value in headers.items()
        if key.lower() not in excluded
    }


@app.route("/health", methods=["GET"])
async def health_status():
    try:
        connected = mlx_mgr.mlx_server_listening()
    except Exception:
        app.logger.exception("MLX health check failed.")
        connected = False

    return jsonify({
        "status": "healthy" if connected else "degraded",
        "model": CURRENT_MODEL,
        "mlx_server": (
            "connected" if connected else "disconnected"
        ),
    }), 200 if connected else 503


@app.route("/v1/models", methods=["GET"])
async def get_models():
    target_url = (
        f"http://127.0.0.1:{llm_config.MLX_PORT}/v1/models"
    )

    try:
        timeout = httpx.Timeout(
            connect=llm_config.CONNECT_TIMEOUT,
            read=llm_config.READY_TIMEOUT,
            write=llm_config.CONNECT_TIMEOUT,
            pool=llm_config.CONNECT_TIMEOUT,
        )

        async with httpx.AsyncClient(timeout=timeout) as client:
            upstream = await client.get(
                target_url,
                headers=filter_headers(request.headers),
                params=request.args,
            )

    except httpx.ConnectError:
        return error_response(
            "MLX server is not reachable",
            "service_unavailable",
            "mlx_unavailable",
            503,
        )

    except httpx.TimeoutException:
        return error_response(
            "Request to MLX server timed out",
            "timeout",
            "mlx_timeout",
            504,
        )

    except httpx.HTTPError:
        return error_response(
            "Error communicating with MLX server",
            "internal_error",
            "internal_error",
            502,
        )

    except Exception:
        return error_response(
            "Unexpected error requesting models",
            "internal_error",
            "internal_error",
            500,
        )

    # Pass through every non-200 response unchanged.
    if upstream.status_code != 200:
        app.logger.warning(f'MLX returned http response of {upstream.status_code}.')
        return Response(
            upstream.content,
            status=upstream.status_code,
            headers=filter_headers(
                upstream.headers,
                decoded_body=True,
            ),
        )

    # Parse the successful response.
    try:
        payload = upstream.json()
    except (json.JSONDecodeError, ValueError):
        # Preserve an unexpected or malformed upstream response.
        app.logger.warning(f'MLX returned unexpected or malformed response.')
        return Response(
            upstream.content,
            status=upstream.status_code,
            headers=filter_headers(
                upstream.headers,
                decoded_body=True,
            ),
        )

    # Pass through unexpected response structures and empty lists.
    if not isinstance(payload, dict):
        app.logger.warning(f'MLX returned unexpected response format.')
        return Response(
            upstream.content,
            status=upstream.status_code,
            headers=filter_headers(
                upstream.headers,
                decoded_body=True,
            ),
        )

    models = payload.get("data")

    if not isinstance(models, list) or not models:
        app.logger.warning(f'MLX returned missing or empty models list.')
        return Response(
            upstream.content,
            status=upstream.status_code,
            headers=filter_headers(
                upstream.headers,
                decoded_body=True,
            ),
        )

    # Only rewrite a response containing a valid model entry.
    if not isinstance(models[0], dict):
        return Response(
            upstream.content,
            status=upstream.status_code,
            headers=filter_headers(
                upstream.headers,
                decoded_body=True,
            ),
        )

    # Preserve the first model's metadata and replace its ID.
    active_model = dict(models[0])
    request_mdoel_name = active_model["id"]
    active_model["id"] = llm_config.ACTIVE_MODEL_NAME
    active_model["object"] = "model"

    payload["data"] = [active_model]

    app.logger.info(f"Rewriting first model name from {request_mdoel_name} to {llm_config.ACTIVE_MODEL_NAME} in models request.")

    return jsonify(payload), 200


@app.route("/<path:path>", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"])
async def proxy(path):
    if CURRENT_MODEL is None:
        return error_response(
            "No model is currently loaded. Please start the MLX server first.",
            "service_unavailable",
            "no_model_loaded",
            503,
            "model",
        )

    target_url = (
        f"http://127.0.0.1:{llm_config.MLX_PORT}/{path}"
    )

    # Read the request body once. Keep its original bytes for forwarding.
    raw_data = await request.get_data()
    request_json = None

    if request.is_json and raw_data:
        try:
            request_json = json.loads(raw_data)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return error_response(
                "Invalid JSON in request body",
                "invalid_request_error",
                "invalid_json",
                400,
            )

        if not isinstance(request_json, dict):
            return error_response(
                "JSON request body must be an object",
                "invalid_request_error",
                "invalid_json",
                400,
            )

    is_streaming = False

    if request_json is not None:
        is_streaming = request_json.get("stream", False)

        if not isinstance(is_streaming, bool):
            return error_response(
                "'stream' must be a boolean",
                "invalid_request_error",
                "invalid_stream",
                400,
                "stream",
            )

        request_model = request_json.get("model")

        if request_model == llm_config.ACTIVE_MODEL_NAME:
            app.logger.info(f'Model name rewrite from {request_model} to {CURRENT_MODEL}.')
            request_json["model"] = CURRENT_MODEL

            # Re-serialise the modified request body.
            raw_data = json.dumps(request_json).encode("utf-8")

        elif request_model and request_model != CURRENT_MODEL:
            return error_response(
                f"The model '{request_model}' is not currently loaded. "
                f"Current model: '{CURRENT_MODEL}'",
                "invalid_request_error",
                "model_not_loaded",
                400,
                "model",
            )

    # Forward appropriate incoming headers.
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in HOP_BY_HOP_HEADERS
        and key.lower() not in {"host", "content-length"}
    }

    timeout = httpx.Timeout(
        connect=llm_config.CONNECT_TIMEOUT,
        read=None if is_streaming else llm_config.READY_TIMEOUT,
        write=llm_config.CONNECT_TIMEOUT,
        pool=llm_config.CONNECT_TIMEOUT,
    )

    client = httpx.AsyncClient(timeout=timeout)
    upstream = None
    streaming_response = False

    try:
        upstream_request = client.build_request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=raw_data,
            params=request.args,
        )

        # Open the upstream response without buffering its full body.
        upstream = await client.send(
            upstream_request,
            stream=True,
        )

        response_headers = filter_headers(
            upstream.headers,
            decoded_body=True,
        )

        if is_streaming:
            async def generate():
                started = time.monotonic()
                first_chunk = True

                try:
                    async for chunk in upstream.aiter_bytes():
                        if first_chunk:
                            app.logger.info(
                                "First upstream chunk received after %.2fs",
                                time.monotonic() - started,
                            )
                            first_chunk = False

                        yield chunk

                finally:
                    app.logger.info(
                        "Streaming generator finalized after %.2fs",
                        time.monotonic() - started,
                    )
                    await upstream.aclose()
                    await client.aclose()

            streaming_response = True

            response = Response(
                generate(),
                status=upstream.status_code,
                headers=response_headers,
            )

            response.timeout = None
            return response

        # Non-streaming requests can safely buffer the response.
        body = await upstream.aread()

        return Response(
            body,
            status=upstream.status_code,
            headers=response_headers,
        )

    except httpx.ConnectError:
        return error_response(
            "MLX server is not reachable",
            "service_unavailable",
            "mlx_unavailable",
            503,
        )

    except httpx.TimeoutException:
        return error_response(
            "Request to MLX server timed out",
            "timeout",
            "mlx_timeout",
            504,
        )

    except httpx.HTTPError:
        app.logger.exception(
            "HTTP error forwarding request to MLX"
        )
        return error_response(
            "Error communicating with MLX server",
            "internal_error",
            "internal_error",
            502,
        )

    except Exception:
        app.logger.exception(
            "Unexpected error in proxy"
        )
        return error_response(
            "Unexpected error forwarding request to MLX",
            "internal_error",
            "internal_error",
            500,
        )

    finally:
        # The streaming generator owns cleanup after the response
        # has been handed to Quart.
        if not streaming_response:
            if upstream is not None:
                await upstream.aclose()
            await client.aclose()


if __name__ == "__main__":
    print(
        "Proxy server with Quart is starting...",
        flush=True,
    )

    args = parse_args()

    if not args.model:
        raise SystemExit(
            "Error: --model must be specified."
        )

    CURRENT_MODEL = args.model

    host = args.host.strip()
    port = int(args.port)

    print(
        f"Starting Quart proxy server with model "
        f"{CURRENT_MODEL} on port {port} "
        f"for host {host}.",
        flush=True,
    )

    app.run(
        host=host,
        port=port,
        use_reloader=False,
    )
