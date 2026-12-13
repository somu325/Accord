import argparse

from ..config import Settings
from ..container import build_container
from ..logging import configure_logging
from . import seed


def main() -> None:
    parser = argparse.ArgumentParser(description="Load the canonical Accord demo data")
    parser.add_argument("--reset", action="store_true", help="Clear both demo tenants first")
    args = parser.parse_args()
    settings = Settings()
    if settings.accord_env == "prod":
        parser.error("Demo seeding and reset require ACCORD_ENV=dev or test")
    configure_logging(settings.log_level)
    seed(build_container(settings), settings, reset=bool(args.reset))


if __name__ == "__main__":
    main()
