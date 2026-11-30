import unittest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QLabel,QToolButton
from compact_bubble import CompactBubble,Announcement
from dashboard_cards import CardDeck
from reset_credits import format_local_time, parse_reset_credits
from test_reset_presentation import NOW,snapshot

app=QApplication.instance() or QApplication([])

class ResetCardTests(unittest.TestCase):
    def tearDown(self):
        for w in app.topLevelWidgets():w.close();w.deleteLater()
        app.processEvents()
    def test_schedule_changes_in_place_and_hides_without_background_timer(self):
        clock=[NOW];card=Announcement(snapshot(3610),False,dense=True,with_refresh=False,clock=lambda:clock[0]);card.resize(106,78);card.show();app.processEvents()
        self.assertIn('可用重置 —',card.accessibleName())
        bounds=card.geometry();self.assertTrue(card.timer.isActive());self.assertEqual(card.schedule,'预计 '+format_local_time(NOW+3610))
        card.hide();self.assertFalse(card.timer.isActive());clock[0]+=4000;card.show();app.processEvents()
        self.assertEqual(card.schedule,'安排待确认');self.assertFalse(card.timer.isActive());self.assertEqual(card.geometry(),bounds)
    def test_available_credit_expires_even_without_an_announcement(self):
        clock=[NOW]
        credits=parse_reset_credits({'rateLimitResetCredits': {'availableCount': 1, 'credits': [
            {'id': 'demo', 'status': 'available', 'expiresAt': NOW+30},
        ]}})
        card=Announcement({},False,dense=True,with_refresh=False,clock=lambda:clock[0],credits=credits)
        card.show();app.processEvents()
        self.assertIn('可用重置 1 次',card.accessibleName());self.assertTrue(card.timer.isActive())
        clock[0]+=30;card.refresh_time()
        self.assertIn('可用重置 0 次',card.accessibleName());self.assertFalse(card.timer.isActive())
    def test_two_expiry_rows_fit_both_card_heights_above_the_schedule(self):
        stamps=[NOW+3600,NOW+7200]
        credits=parse_reset_credits({'rateLimitResetCredits': {'availableCount': 2, 'credits': [
            {'id': str(index), 'status': 'available', 'expiresAt': stamp} for index,stamp in enumerate(stamps)
        ]}})
        card=Announcement({},False,dense=True,with_refresh=False,clock=lambda:NOW,credits=credits)
        self.assertEqual(card.credit_text,'2 次')
        self.assertEqual(card.schedule,'暂无重置安排')
        for height in (78,70):
            with self.subTest(height=height):
                card.setFixedHeight(height)
                self.assertEqual(card.visible_expiry_rows(),[format_local_time(stamp)+' 到期' for stamp in stamps])
        self.assertNotIn('reset_source',[button.objectName() for button in card.findChildren(QToolButton)])
    def test_card_click_opens_reset_details_with_source_and_full_copy(self):
        import time
        bubble=CompactBubble();data=snapshot(7200);data['pending']['scheduled']=time.time()+7200
        deadline=time.time()+3600
        bubble.reset_credits=parse_reset_credits({'rateLimitResetCredits': {'availableCount': 2, 'credits': [
            {'id': 'demo', 'status': 'available', 'expiresAt': deadline},
        ]}})
        bubble.reset_snapshot=data;bubble.redraw();app.processEvents()
        card=next(w for w in bubble.findChildren(Announcement) if w.isVisible())
        self.assertIn('可用重置 2 次',card.accessibleName())
        QTest.mouseClick(card,Qt.MouseButton.LeftButton,pos=card.rect().center());bubble.size_transition.complete();app.processEvents()
        self.assertEqual(bubble.detail_tab,'reset');self.assertEqual(bubble.details_tabs.currentIndex(),2)
        labels=[w.text() for w in bubble.findChildren(QLabel) if w.isVisible()]
        self.assertIn('2 次',labels)
        self.assertIn(format_local_time(deadline,include_year=True)+' 到期',labels)
        self.assertIn(data['pending']['text'],labels);self.assertTrue(any('Codex Resets' in text for text in labels))
        # The redesigned details keep the full notice and its source together.
        source=next(w for w in bubble.details_tabs.areas['reset'].findChildren(QToolButton) if w.isVisible() and w.toolTip()=='公告来源')
        from unittest.mock import patch
        from reset_watch import SOURCE_URL
        with patch('detail_sections.QDesktopServices.openUrl',return_value=True) as opened:
            QTest.mouseClick(source,Qt.MouseButton.LeftButton)
            self.assertEqual(opened.call_count,1)
            self.assertEqual(opened.call_args.args[0].toString(),SOURCE_URL)
        self.assertEqual(bubble.details_tabs.currentIndex(),2)
        bubble.reset_credits=parse_reset_credits({'rateLimitResetCredits': {'availableCount': 0}})
        bubble.redraw();app.processEvents()
        self.assertEqual(bubble.details_tabs.currentIndex(),2)
        labels=[w.text() for w in bubble.details_tabs.areas['reset'].findChildren(QLabel) if w.isVisible()]
        self.assertIn('0 次',labels)
        self.assertNotIn('2 次',labels)
    def test_keyboard_opens_card_and_switch_to_tokens_stops_timer(self):
        import time
        data=snapshot(7200);data['pending']['scheduled']=time.time()+7200
        deck=CardDeck('reset',None,data,False,False);deck.resize(115,102);deck.show();app.processEvents()
        card=deck.content;seen=[];deck.reset_details_requested.connect(lambda:seen.append(True))
        QTest.keyClick(card,Qt.Key.Key_Return);self.assertEqual(seen,[True]);self.assertTrue(card.timer.isActive())
        deck.set_page('tokens');app.processEvents();self.assertFalse(card.timer.isActive())
    def test_additional_expiry_groups_are_available_in_the_tooltip(self):
        stamps=[NOW+3600,NOW+7200,NOW+10800]
        credits=parse_reset_credits({'rateLimitResetCredits': {'availableCount': 3, 'credits': [
            {'id': str(index), 'status': 'available', 'expiresAt': stamp} for index,stamp in enumerate(stamps)
        ]}})
        card=Announcement({},False,dense=True,with_refresh=False,clock=lambda:NOW,credits=credits)
        self.assertEqual(card.visible_expiry_rows(),[format_local_time(stamps[0])+' 到期','另有 2 组信息'])
        for stamp in stamps:
            self.assertIn(format_local_time(stamp)+' 到期',card.toolTip())

if __name__=='__main__':unittest.main()
