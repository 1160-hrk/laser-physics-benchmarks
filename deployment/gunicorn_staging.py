"""Loopback-only TLS rehearsal. Not a laboratory-network configuration."""
import os
from pathlib import Path
import ssl

port=int(os.environ.get("LASERBENCH_STAGING_PORT","8443"))
if not 1024<=port<=65535:
    raise ValueError("staging port must be unprivileged")
if os.environ.get("LASERBENCH_RANKING_HOST")!=f"127.0.0.1:{port}":
    raise ValueError("configure the exact loopback Host")
if os.environ.get("GUNICORN_CMD_ARGS"):
    raise ValueError("unexpected Gunicorn environment arguments")


def private_file(name):
    p=Path(os.environ[name])
    if not p.is_absolute() or not p.is_file():
        raise ValueError("configure an existing absolute TLS file")
    return str(p)


bind=f"127.0.0.1:{port}"
certfile=private_file("LASERBENCH_STAGING_CERT")
keyfile=private_file("LASERBENCH_STAGING_KEY")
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
forwarder_headers=[]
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
        raise RuntimeError("staging configuration must not be overridden")
