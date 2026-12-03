"""Paint the task suffix with the reference's seven-by-three dot matrix."""

import math
import time
from functools import lru_cache
from unicodedata import bidirectional, category, decimal, name as unicode_name

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter

from settings_controls import motion_enabled
from theme_registry import luminance, palette
from typography import ui_font


_LIGHT_DOTS = {'think': (26, 29, 28), 'quiet': (26, 29, 28),
               'scan': (0, 141, 241), 'done': (41, 163, 130)}
_DARK_DOTS = {'think': (184, 183, 196), 'quiet': (184, 183, 196),
              'scan': (100, 188, 255), 'done': (100, 218, 182)}
_PHASE = {'thinking': 'think', 'working': 'scan', 'responding': 'scan', 'complete': 'done'}
_ALPHABETS = {
    'LATIN': 'bdfhknpqrsuvxyz',
    'FULLWIDTH LATIN': 'ｂｄｆｈｋｎｐｑｒｓｕｖｘｙｚ',
    'HAN': '山水日月星辰竹石明光文心玉青秋春白雨',
    'HIRAGANA': 'かなひふへみめやゆれろこ',
    'KATAKANA': 'カキサシタニノフミムルレ',
    'HALFWIDTH KATAKANA': 'ｶｷｻｼﾀﾆﾉﾌﾐﾑﾙﾚ',
    'HANGUL': '가나다라마바사아자차카타파하',
    'CYRILLIC': 'бгдклмнпстфхчш',
    'GREEK': 'βγδεθκλμνπρσφχ',
    'HEBREW': 'בגדהזטכלמנסעפק',
    'ARABIC': 'بجدرسكمنهوي',
}
SCRAMBLE_SECONDS = .480
_CHECK = {(2, 1): 0, (3, 2): 1, (4, 1): 2, (5, 0): 3}
_DOTS = tuple(
    (col, row, 18 + (col - 3) * 14 / 3, 8 + (row - 1) * 14 / 3,
     math.hypot((col - 3) * .8, (row - 1) * 1.2), _CHECK.get((col, row), -1))
    for row in range(3) for col in range(7)
)


def smooth(value):
    t = max(0., min(1., value))
    return t * t * (3. - 2. * t)


def dot_levels(phase, elapsed, animate=True):
    if phase in ('think', 'quiet'):
        time_ms = elapsed * 1000 if animate and phase == 'think' else 800
        return tuple(.095 + (.31 + .16 * math.sin(time_ms / 280 - d * .9)) * math.exp(-.68 * d)
                     for _, _, _, _, d, _ in _DOTS)
    if phase == 'scan':
        if not animate:
            return tuple(.47 if col == 3 else .115 for col, *_ in _DOTS)
        head = (elapsed % .9) / .9 * 10 - 1.8
        return tuple(.105 + (.64 if row == 1 else .51)
                     * math.exp(-.5 * ((head - col) / (1.22 if col < head else .53)) ** 2)
                     for col, row, *_ in _DOTS)
    time_s = elapsed if animate else .8
    glow = .51 + .13 * (1. - smooth((time_s - .270) / .450))
    return tuple(.095 + .15 * math.exp(-.6 * d ** 2)
                 + (glow * smooth((time_s - .055 - order * .064) / .170) if order >= 0 else 0.)
                 for _, _, _, _, d, order in _DOTS)


@lru_cache(maxsize=512)
def scramble_alphabet(letter):
    """Return replacement glyphs from this character's writing system."""
    digit = decimal(letter, None)
    if digit is not None:
        zero = ord(letter) - digit
        return ''.join(chr(zero + value) for value in range(10) if value != digit)
    if not letter.isalpha():
        return ''
    label = unicode_name(letter, '')
    if label.startswith(('CJK UNIFIED IDEOGRAPH', 'CJK COMPATIBILITY IDEOGRAPH')):
        script = 'HAN'
    elif label.startswith(('FULLWIDTH LATIN ', 'HALFWIDTH KATAKANA ')):
        script = ' '.join(label.split(' ', 2)[:2])
    else:
        script = label.partition(' ')[0]
    pool = _ALPHABETS.get(script, '')
    return (pool.upper() if letter.isupper() else pool).replace(letter, '')


def scramble_text(target, previous, elapsed):
    """Cycle matched glyphs every 46 ms before settling from left to right."""
    if elapsed < 0 or elapsed >= SCRAMBLE_SECONDS:
        return target
    step = int(elapsed / .046)
    span = max(1, len(target) - 1)
    result = []
    for index, letter in enumerate(target):
        shared = index < len(previous) and letter == previous[index]
        unsettled = elapsed < .130 + .350 * index / span
        pool = scramble_alphabet(letter) if not shared and unsettled else ''
        result.append(pool[(step * 9 + index * (5 + step)) % len(pool)] if pool else letter)
    return ''.join(result)


class TaskStatusHint:
    """Own the suffix's paint clock while the conversation row is on screen."""

    def __init__(self, row):
        self.row = row
        self.text = ''
        self.previous_text = ''
        self.phase = 'quiet'
        self._hidden_at = time.monotonic()
        self._offset = 0.
        self._phase_at = self._text_at = self._hidden_at
        self._initial_pose = None
        self._layout_key = None
        self._layout = None
        self.timer = QTimer(row)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)

    def _now(self):
        return (self._hidden_at if self._hidden_at is not None else time.monotonic()) - self._offset

    def set_status(self, state, text):
        text = ' '.join(text.split())
        phase = _PHASE.get(state, 'quiet')
        if phase == self.phase and text == self.text:
            return
        now = self._now()
        animate = self._hidden_at is None and motion_enabled()
        if phase != self.phase:
            self._initial_pose = self.matrix(now) if self.text and animate else None
            self.phase = phase
            self._phase_at = now
        if text != self.text:
            self.previous_text = self.text
            self.text = text
            self._text_at = now if animate and self.previous_text else -math.inf
        self.sync()

    def matrix(self, now, animate=True):
        elapsed = max(0., now - self._phase_at)
        levels = dot_levels(self.phase, elapsed, animate)
        tones = _DARK_DOTS if luminance(palette()['surface']) < .15 else _LIGHT_DOTS
        color = tones[self.phase]
        if not animate or self._initial_pose is None or elapsed >= .165:
            return color, levels
        before, previous = self._initial_pose
        amount = smooth(elapsed / .165)
        return (tuple(round(a + (b - a) * amount) for a, b in zip(before, color)),
                tuple(a + (b - a) * amount for a, b in zip(previous, levels)))

    def show(self):
        if self._hidden_at is not None:
            self._offset += time.monotonic() - self._hidden_at
            self._hidden_at = None
        self.sync()

    def hide(self):
        if self._hidden_at is None:
            self._hidden_at = time.monotonic()
        self.timer.stop()

    def sync(self):
        now = self._now()
        moving = (self.phase in ('think', 'scan') or self.phase == 'done' and now - self._phase_at < .8
                  or now - self._phase_at < .165 or now - self._text_at < SCRAMBLE_SECONDS)
        running = self.text and self._hidden_at is None and self.row.isVisible() and motion_enabled() and moving
        if running and not self.timer.isActive():
            self.timer.start()
        elif not running:
            self.timer.stop()

    def _tick(self):
        self.sync()
        if self.row.updatesEnabled():
            self.row.update(self.row.task_hint_rect().toAlignedRect())

    def _layout_for(self, width, font):
        key = (width, font.key(), self.text)
        if self._layout_key != key:
            metrics = QFontMetricsF(font)
            available = max(0., width - 2.)
            gap = 5.
            dots = min(30., max(21., available - metrics.horizontalAdvance(self.text) - gap))
            if available - gap - dots < 14:
                dots, gap = 0., 0.
            label = metrics.elidedText(self.text, Qt.TextElideMode.ElideRight, available - dots - gap)
            stops = tuple(metrics.horizontalAdvance(label[:index]) for index in range(len(label) + 1))
            shaped = any(category(char).startswith('M') or category(char) == 'Cf'
                         or bidirectional(char) in ('R', 'AL', 'AN') for char in label)
            self._layout = dots, gap, label, stops, (metrics.ascent() - metrics.descent()) / 2, shaped
            self._layout_key = key
        return self._layout

    def paint(self, painter, slot):
        if not self.text or slot.width() < 8:
            return
        painter.save()
        painter.setClipRect(slot, Qt.ClipOperation.IntersectClip)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = ui_font(11)
        painter.setFont(font)
        dots, gap, label, stops, baseline, shaped = self._layout_for(slot.width(), font)
        left, center = slot.x() + 1., slot.center().y()
        now = self._now()
        animate = motion_enabled()
        if dots:
            color, levels = self.matrix(now, animate)
            self._paint_dots(painter, left, center, dots, color, levels)
        label_x = left + dots + gap
        colors = palette()
        ink = QColor(colors['ink'])
        display = scramble_text(label, self.previous_text, now - self._text_at) if animate else label
        if display == label or shaped:
            painter.setPen(ink)
            painter.drawText(QPointF(label_x, center + baseline), display)
        else:
            accent = QColor(colors['accentText'])
            for index, glyph in enumerate(display):
                x = label_x + stops[index]
                if glyph == label[index]:
                    painter.setPen(ink)
                    painter.drawText(QPointF(x, center + baseline), glyph)
                else:
                    painter.setPen(accent)
                    cell = QRectF(x, slot.y(), stops[index + 1] - stops[index], slot.height())
                    painter.drawText(cell, Qt.AlignmentFlag.AlignCenter, glyph)
        painter.restore()

    @staticmethod
    def _paint_dots(painter, left, center, width, color, levels):
        scale = width / 36
        painter.save()
        painter.translate(left, center - 8 * scale)
        painter.scale(scale, scale)
        painter.setPen(Qt.PenStyle.NoPen)
        ink = QColor(*color)
        for (_, _, x, y, _, _), level in zip(_DOTS, levels):
            radius = 1.54 + .21 * level
            point = QPointF(x, y)
            if level > .32:
                ink.setAlphaF((level - .32) * .23)
                painter.setBrush(ink)
                painter.drawEllipse(point, radius + .6, radius + .6)
            ink.setAlphaF(level)
            painter.setBrush(ink)
            painter.drawEllipse(point, radius, radius)
        painter.restore()
