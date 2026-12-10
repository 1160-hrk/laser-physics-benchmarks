"""Exact DNS HTTPS authority; does not resolve DNS or authorize ingress."""
import re
from .comparison import require

LABEL=re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def checked_dns_authority(value):
    require(isinstance(value,str) and value.isascii(),"ASCII DNS authority required")
    name,sep,port=value.partition(":")
    labels=name.split(".")
    require(0<len(name)<=253 and len(labels)>=2
            and all(LABEL.fullmatch(label) for label in labels)
            and re.search(r"[a-z]",labels[-1]) is not None,
            "canonical fully qualified DNS name required")
    require(not sep or (port.isdecimal() and len(port)<=5 and
            port==str(int(port)) and 1024<=int(port)<=65535),
            "omit standard HTTPS port or use explicit unprivileged port")
    return value
