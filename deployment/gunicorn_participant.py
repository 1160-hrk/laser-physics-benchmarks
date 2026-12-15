"""Participant TLS backend: loopback bind, independently pinned canonical IPv4 Host."""
import os
from pathlib import Path
import ssl
from ipaddress import IPv4Address

port=int(os.environ["LASERBENCH_PARTICIPANT_BACKEND_PORT"])
if not 1024<=port<=65535:
    raise ValueError("staging port must be unprivileged")
host=os.environ["LASERBENCH_PARTICIPANT_HOST"]
address, separator, public_port=host.partition(":")
if (not separator or not public_port.isascii() or not public_port.isdecimal()
        or not 1024<=int(public_port)<=65535
        or str(int(public_port))!=public_port):
    raise ValueError("configure an explicit canonical IPv4 Host and unprivileged port")
ip=IPv4Address(address)
if ip.is_unspecified or ip.is_multicast or ip.is_reserved or ip.is_link_local:
    raise ValueError("invalid canonical IPv4 Host")
if os.environ.get("GUNICORN_CMD_ARGS"):
    raise ValueError("unexpected Gunicorn environment arguments")


def private_file(name):
    p=Path(os.environ[name])
    if not p.is_absolute() or not p.is_file():
        raise ValueError("configure an existing absolute TLS file")
    return str(p)


bind=f"127.0.0.1:{port}"
certfile=private_file("LASERBENCH_PARTICIPANT_CERT")
keyfile=private_file("LASERBENCH_PARTICIPANT_KEY")
if Path(keyfile).stat().st_mode & 0o077:
    raise ValueError("TLS private key must not be group/world accessible")
workers=1
worker_class="sync"
threads=1
timeout=20
graceful_timeout=10
backlog=16
limit_request_line=2048
limit_request_fields=32
limit_request_field_size=4096
forwarded_allow_ips=""
secure_scheme_headers={}
forwarder_headers=""
header_map="refuse"
accesslog=None
loglevel="warning"
control_socket_disable=True
preload_app=False
reload=False
umask=0o077


def ssl_context(conf,default_ssl_context_factory):
    context=default_ssl_context_factory()
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    return context


def on_starting(server):
    cfg=server.cfg
    if (cfg.bind!=[bind] or cfg.workers!=1 or cfg.threads!=1 or
            cfg.certfile!=certfile or cfg.keyfile!=keyfile or not cfg.is_ssl or
            cfg.preload_app or cfg.reload):
        raise RuntimeError("participant backend configuration must not be overridden")
