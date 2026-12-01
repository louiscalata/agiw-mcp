import os
import sys
import threading
import unittest


def unsupported_python_message(version_info):
    if version_info < (3, 10):
        return (
            "agiw-mcp tests require Python 3.10 or newer; "
            f"found Python {version_info[0]}.{version_info[1]}.{version_info[2]}"
        )
    return None


def _unraisablehook(args):
    try:
        sys.__unraisablehook__(args)
        sys.stderr.flush()
    finally:
        os._exit(1)


def _thread_excepthook(args):
    if args.exc_type is SystemExit:
        return
    try:
        threading.__excepthook__(args)
        sys.stderr.flush()
    finally:
        os._exit(1)


if __name__ == "__main__":
    message = unsupported_python_message(sys.version_info)
    if message is not None:
        raise SystemExit(message)
    sys.unraisablehook = _unraisablehook
    threading.excepthook = _thread_excepthook
    unittest.main(module=None)
