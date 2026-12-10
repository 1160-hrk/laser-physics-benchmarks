"""Separate participant HTTPS service, sharing bounded transport only."""
import os
from pathlib import Path

from . import participant_ranking_store as store
from .adaptive_wsgi import Application
from .comparison import require


def create_app(db_path,host):
    return Application(db_path,host,backend=store,default_metric="overall")


def from_environment():
    path=os.environ.get("LASERBENCH_PARTICIPANT_DB","")
    host=os.environ.get("LASERBENCH_PARTICIPANT_HOST","")
    require(path and Path(path).is_absolute(),"configure absolute participant database path")
    return create_app(path,host)
