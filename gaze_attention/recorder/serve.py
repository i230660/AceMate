"""Serve this folder over https so a phone browser allows camera access.

    python recorder/serve.py            (from gaze_attention/)

Needs runs/cert/cert.pem + key.pem (self-signed; created once with
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "//CN=acemate-recorder"
          -keyout runs/cert/key.pem -out runs/cert/cert.pem   in Git Bash).
The phone shows a certificate warning once: Advanced -> Proceed.
"""
import functools
import http.server
import os
import socket
import ssl

here = os.path.dirname(os.path.abspath(__file__))
cert = os.path.join(here, "..", "runs", "cert")
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(os.path.join(cert, "cert.pem"), os.path.join(cert, "key.pem"))
srv = http.server.ThreadingHTTPServer(("0.0.0.0", 8443),
                                      functools.partial(http.server.SimpleHTTPRequestHandler, directory=here))
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.connect(("10.255.255.255", 1))  # no packet is sent; this only picks the LAN interface
print("On the phone open:  https://%s:8443/?speed=10" % s.getsockname()[0], flush=True)
srv.serve_forever()
