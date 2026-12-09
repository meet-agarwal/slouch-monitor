import socket

PORT = 47653


def acquire():
    """Return a bound socket (keep a reference!) or None if another instance is running."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", PORT))
        s.listen(1)
        return s
    except OSError:
        s.close()
        return None
