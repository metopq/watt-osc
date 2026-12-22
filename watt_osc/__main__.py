"""Enable `python -m watt_osc` invocation."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
