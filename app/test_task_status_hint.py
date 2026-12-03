"""Regression checks for the transparent task-status suffix."""

import os
import unittest
from unittest.mock import patch
from unicodedata import name as unicode_name

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from task_status_hint import SCRAMBLE_SECONDS, TaskStatusHint, dot_levels, scramble_text


APP = QApplication.instance() or QApplication([])


class TaskStatusHintTests(unittest.TestCase):
    def test_changed_letters_cycle_and_settle_from_left_to_right(self):
        old = '正在思考下一步'
        label = '正在执行'
        first = scramble_text(label, old, .05)
        self.assertEqual(first[:2], '正在')
        self.assertTrue(all(unicode_name(char).startswith('CJK UNIFIED IDEOGRAPH') for char in first[2:]))
        self.assertNotEqual(first, scramble_text(label, old, .10))
        late = scramble_text(label, old, .44)
        self.assertEqual(late[:3], '正在执')
        self.assertNotEqual(late, label)
        self.assertEqual(scramble_text(label, old, SCRAMBLE_SECONDS), label)
        self.assertEqual(scramble_text('完！', '', .15), '完！')
        self.assertEqual(scramble_text('字', '', .13), '字')

    def test_mixed_text_preserves_script_case_and_digit_width(self):
        target = '执行 Build 7３'
        current = scramble_text(target, '', .05)
        self.assertEqual(len(current), len(target))
        self.assertTrue(all(unicode_name(char).startswith('CJK UNIFIED IDEOGRAPH') for char in current[:2]))
        self.assertEqual(current[2], ' ')
        self.assertTrue(current[3:8].isascii())
        self.assertTrue(current[3].isupper() and current[4:8].islower())
        self.assertIn(current[9], '0123456789')
        self.assertIn(current[10], '０１２３４５６７８９')
        self.assertNotEqual(current[9:], target[9:])
        self.assertEqual(scramble_text(target, '', SCRAMBLE_SECONDS), target)

    def test_other_scripts_keep_their_own_glyphs(self):
        for target, prefix in (('かな', 'HIRAGANA '), ('カナ', 'KATAKANA '),
                               ('ｶﾅ', 'HALFWIDTH KATAKANA '), ('한글', 'HANGUL '),
                               ('Сбор', 'CYRILLIC '), ('عمل', 'ARABIC '), ('٣٤', 'ARABIC-INDIC DIGIT')):
            with self.subTest(target=target):
                frame = scramble_text(target, '', .08)
                self.assertNotEqual(frame, target)
                self.assertTrue(all(unicode_name(char).startswith(prefix) for char in frame))

    def test_scan_is_periodic_and_completion_reveals_the_reference_check(self):
        one, two = dot_levels('scan', .4), dot_levels('scan', 1.3)
        for first, second in zip(one, two):
            self.assertAlmostEqual(first, second)
        done = dot_levels('done', 1.)
        self.assertEqual({i for i, level in enumerate(done) if level > .5}, {9, 17, 11, 5})

    def test_paint_leaves_the_status_background_transparent(self):
        row = QWidget()
        hint = TaskStatusHint(row)
        hint.set_status('working', '正在执行')
        frame = QImage(150, 20, QImage.Format.Format_ARGB32_Premultiplied)
        frame.fill(Qt.GlobalColor.transparent)
        painter = QPainter(frame)
        try:
            hint.paint(painter, QRectF(0, 0, 150, 20))
        finally:
            painter.end()
        self.assertTrue(any(frame.pixelColor(x, 10).alpha() for x in range(5, 100)))
        for y in (0, 1, 18, 19):
            self.assertTrue(all(frame.pixelColor(x, y).alpha() == 0 for x in range(80)))

    def test_refreshed_text_uses_the_same_scan_and_hidden_rows_stop(self):
        row = QWidget()
        hint = TaskStatusHint(row)
        with patch('task_status_hint.motion_enabled', return_value=True):
            row.show()
            hint.show()
            hint.set_status('working', '正在执行')
            marker = hint._phase_at
            hint.set_status('working', '正在核对结果')
            self.assertEqual(hint._phase_at, marker)
            self.assertEqual(hint.previous_text, '正在执行')
            self.assertTrue(hint.timer.isActive())
            hint.hide()
            self.assertFalse(hint.timer.isActive())
            row.close()


if __name__ == '__main__':
    unittest.main()
