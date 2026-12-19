"""Native messaging broker. Only transmit eligible tab hints during capture."""

import json
import os
import select
import struct
import sys

from .broker import request


def main():
    client = str(os.getpid())
    while True:
        try:
            active = request(dict(op="browser-active"))
        except OSError:
            active = False
        msg = json.dumps(dict(active=active)).encode()
        sys.stdout.buffer.write(struct.pack("=I", len(msg)) + msg)
        sys.stdout.buffer.flush()
        if not select.select([sys.stdin], [], [], 0.8)[0]:
            continue
        header = sys.stdin.buffer.read(4)
        if len(header) != 4:
            return
        (size,) = struct.unpack("=I", header)
        if size > 60000:
            return
        data = json.loads(sys.stdin.buffer.read(size))
        if active:
            try:
                request(dict(op="browser", client=client, windows=data["windows"]))
            except OSError:
                pass


if __name__ == "__main__":
    main()
