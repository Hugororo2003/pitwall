"""Run the panel: python -m backend.server  (serves http://127.0.0.1:8000)."""
import uvicorn

from .app import create_app


def main() -> None:
    uvicorn.run(create_app(), host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    main()
