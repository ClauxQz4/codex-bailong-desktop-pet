"""Regression checks for the transparent task-status suffix."""

import os
import unittest
from unittest.mock import patch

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
        self.assertTrue(first[2:].isascii())
        self.assertNotEqual(first, scramble_text(label, old, .10))
        late = scramble_text(label, old, .44)
        self.assertEqual(late[:3], '正在执')
        self.assertNotEqual(late, label)
        self.assertEqual(scramble_text(label, old, SCRAMBLE_SECONDS), label)
        self.assertEqual(scramble_text('完！', '', .15), '完！')
        self.assertEqual(scramble_text('字', '', .13), '字')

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
