"""One private serial session per attempt. Only the trusted relay gets the device."""
import base64
import http.server
import io
import json
import select
import signal
import socket
import sys


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_error(426)  # Local WebSocket negotiation only.

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if (self.path != "/v1/responses" or not 0 < size <= 262144
                or len(self.headers.get_all("Content-Length", [])) != 1
                or "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers):
            raise ValueError("invalid route or framing")
        body = self.rfile.read(size)
        if len(body) != size:
            raise EOFError()
        reply = self.server.exchange("post", body=base64.b64encode(body).decode())
        data = base64.b64decode(reply["data"], validate=True)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(http.server.HTTPServer):
    def handle_error(self, request, client_address):
        raise RuntimeError("relay stopped")


def serve(port, control, output, context):
    seq = 0

    def exchange(action, **fields):
        nonlocal seq
        frame = dict(context, seq=seq, action=action, **fields)
        port.write(json.dumps(frame).encode() + b"\n")
        port.flush()
        line = port.readline(6000000)
        if not line.endswith(b"\n"):
            raise EOFError()
        reply = json.loads(line)
        if any(reply.get(k) != frame[k] for k in (*context, "seq", "action")):
            raise ValueError("unexpected gateway reply")
        seq += 1
        return reply

    with Server(("127.0.0.1", 8901), Handler) as server:
        server.exchange = exchange
        exchange("open")
        output.write(b"READY\n")
        output.flush()
        while True:
            ready, _, _ = select.select([server, control], [], [])
            if control in ready:
                if control.readline() != b"SEAL\n":
                    raise EOFError()
                ledger = exchange("seal")["ledger"]
                if len(ledger["requests"]) != seq - 2:
                    raise ValueError("incomplete request sequence")
                output.write(json.dumps(ledger).encode() + b"\n")
                output.flush()
                return
            server.handle_request()


if __name__ == "__main__":
    signal.alarm(20)
    if socket.if_nameindex() != [(1, "lo")]:
        raise RuntimeError("network must be loopback only")
    context = json.loads(sys.argv[1])
    signal.alarm(context["timeout"] + 30)
    with open("/dev/vport0p1", "r+b", buffering=0) as dev, io.BufferedRWPair(dev, dev) as port:
        serve(port, sys.stdin.buffer, sys.stdout.buffer, context)
