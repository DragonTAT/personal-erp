from pathlib import Path


def get_http_server_kwargs(base_dir: Path | None = None) -> dict[str, str | int]:
    root_dir = base_dir or Path(__file__).resolve().parent.parent
    certs_dir = root_dir / "certs"
    key_file = certs_dir / "127.0.0.1+1-key.pem"
    cert_file = certs_dir / "127.0.0.1+1.pem"

    kwargs: dict[str, str | int] = {
        "host": "127.0.0.1",
        "port": 8765,
    }
    if key_file.exists() and cert_file.exists():
        kwargs["ssl_keyfile"] = str(key_file)
        kwargs["ssl_certfile"] = str(cert_file)
    return kwargs
