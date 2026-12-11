from datetime import datetime

FMT = "%Y-%m-%d %H:%M"


def _p(s):
    return datetime.strptime(s, FMT)


def overlaps(a_start, a_end, b_start, b_end):
    return _p(a_start) <= _p(b_end) and _p(b_start) <= _p(a_end)


def can_book(bookings, start, end):
    for b in bookings:
        if overlaps(start, end, b["start"], b["end"]):
            return False
    return True
