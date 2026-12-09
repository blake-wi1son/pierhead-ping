from datetime import UTC, datetime

import pytest

from pierhead.ndbc import keep_recent, newest_observation

# The first rows of a real Muskegon buoy file (NDBC station 45161).
SAMPLE = """\
#YY  MM DD hh mm WDIR WSPD GST  WVHT   DPD   APD MWD   PRES  ATMP  WTMP  DEWP  VIS PTDY  TIDE
#yr  mo dy hr mn degT m/s  m/s     m   sec   sec degT   hPa  degC  degC  degC  nmi  hPa    ft
2026 12 07 00 25  MM   MM   MM   1.3     5    MM 320     MM    MM   7.9    MM   MM   MM    MM
2026 12 06 23 25  MM   MM   MM   1.0     4    MM 322     MM    MM   8.0    MM   MM   MM    MM
"""


def test_newest_observation_is_the_first_data_row():
    assert newest_observation(SAMPLE) == datetime(2026, 12, 7, 0, 25, tzinfo=UTC)


def test_newest_observation_skips_blank_lines():
    assert newest_observation("\n" + SAMPLE) == datetime(2026, 12, 7, 0, 25, tzinfo=UTC)


def test_file_with_only_headers_raises():
    headers_only = "\n".join(SAMPLE.splitlines()[:2])
    with pytest.raises(ValueError, match="no data rows"):
        newest_observation(headers_only)


def test_keep_recent_keeps_headers_and_rows_since_the_cutoff():
    kept = keep_recent(SAMPLE, since=datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
    lines = kept.splitlines()
    assert lines[0].startswith("#YY") and lines[1].startswith("#yr")  # both header lines
    assert lines[2].startswith("2026 12 07 00 25")  # newer than the cutoff: kept
    assert len(lines) == 3  # the 23:25 reading from the day before: dropped


def test_keep_recent_result_is_still_a_valid_file():
    kept = keep_recent(SAMPLE, since=datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
    assert newest_observation(kept) == datetime(2026, 12, 7, 0, 25, tzinfo=UTC)
