"""A fake Steam holding a child's real protobuf settings, so grants exercise the
same encode/decode path the module sends to Steam."""

from app.services import protobuf_lite as pb
from app.services.steam_client import parse_playtime

ALL_DAY = (1 << 48) - 1
OTHER_SETTING = pb.string(11, "parent@example.test")  # stands for every field we must not touch


def settings_fields(daily=60, limited=True, per_day=None, windows=None):
    """`windows`: 7 masks, Sunday first (0 = Steam's "None"); all day by default."""
    days = [
        pb.message(15, [pb.varint(1, (windows or [ALL_DAY] * 7)[i]), pb.varint(2, (per_day or [daily] * 7)[i])])
        for i in range(7)
    ]
    return [pb.varint(9, 1), pb.message(15, [pb.varint(2, 1 if limited else 0), *days]), OTHER_SETTING]


class FakeSteam:
    def __init__(self, ignore_writes=False, **kw):
        self.fields = settings_fields(**kw)
        self.ignore_writes = ignore_writes
        self.writes = []
        self.totals = {}  # steamid -> seconds played, all games (GetPlaytimeSummary)

    def get_playtime_games(self):
        return {steamid: total if isinstance(total, dict) else {620: total} for steamid, total in self._totals().items()}

    def get_playtime_totals(self):
        return {steamid: sum(games.values()) for steamid, games in self.get_playtime_games().items()}

    def _totals(self):
        if self.totals is None:
            from app.services.steam_client import SteamError

            raise SteamError("summary unavailable")
        return dict(self.totals)

    def get_playtime(self, steamid):
        return parse_playtime(self.fields)

    def set_settings(self, steamid, settings, pin=None):
        self.writes.append(("set_settings", steamid, pin))
        if not self.ignore_writes:
            self.fields = settings
