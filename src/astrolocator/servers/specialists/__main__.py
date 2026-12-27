import argparse

from astrolocator.common.settings import get_settings
from astrolocator.servers.specialists.a2a import BUILDERS, DEFAULT_PORTS, serve


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve one specialist agent over A2A.")
    parser.add_argument("name", choices=sorted(BUILDERS))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    serve(args.name, get_settings(), args.host, args.port or DEFAULT_PORTS[args.name])


if __name__ == "__main__":
    main()
