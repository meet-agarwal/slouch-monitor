import argparse


def main() -> None:
    p = argparse.ArgumentParser(prog="slouch_monitor", description="Slouch Monitor desktop app")
    p.add_argument("--minimized", action="store_true", help="start hidden in the system tray")
    p.add_argument("--cli", action="store_true", help="developer mode: OpenCV preview window")
    args, rest = p.parse_known_args()
    if args.cli:
        import sys
        sys.argv = [sys.argv[0]] + rest
        from .main import main as cli_main
        cli_main()
    else:
        from .ui import run
        run(start_hidden=args.minimized)


if __name__ == "__main__":
    main()
