"""Participant client uses the same pinned HTTPS protocol as adaptive."""
from .adaptive_client import AdaptiveClient,check_board as check_series


class ParticipantClient(AdaptiveClient):
    pass


def check_board(board,cfg):
    return check_series(board,cfg,kind="participant-ranking")
