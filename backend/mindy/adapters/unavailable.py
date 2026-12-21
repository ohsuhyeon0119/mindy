"""Unavailable real-world actions must never silently use the demo world."""


class UnavailableBooking:
    available = False

    def describe(self, listing_id):
        return None

    def get_hold(self, hold_id):
        return None

    def hold(self, listing_id, option, quantity):
        raise ValueError('실제 예약 연동은 아직 지원하지 않습니다.')

    def confirm(self, hold_id):
        raise RuntimeError('실제 예약 연동은 아직 지원하지 않습니다.')


class UnavailableCalendar:
    available = False

    def events(self, start, end):
        raise RuntimeError('실제 캘린더 연동은 아직 지원하지 않습니다. 일정을 확인할 수 없습니다.')

    def add(self, *, title, start, end, note):
        raise RuntimeError('실제 캘린더 연동은 아직 지원하지 않습니다.')
