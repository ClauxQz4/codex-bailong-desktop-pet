"""Available account resets, their expiry dates and the public schedule."""
import math
import time
from PySide6.QtCore import Qt,QRectF,QTimer,Signal
from PySide6.QtGui import QPainter,QColor,QFontMetrics
from PySide6.QtWidgets import QWidget
from theme_registry import color as theme_color,palette
from typography import ui_font
from ui_theme import SELECTED,PANEL
from reset_credits import credit_view,expiry_lines
from reset_presentation import reset_view,schedule_caption

HEADER_HEIGHT=23
EXPIRY_ROW_HEIGHT=15
SCHEDULE_HEIGHT=16

class ResetCard(QWidget):
    refresh_requested=Signal()
    expand=Signal()
    def __init__(self,snapshot,error,busy=False,parent=None,with_refresh=True,dense=False,clock=None,credits=None):
        super().__init__(parent);self.snapshot=snapshot;self.error=error;self.dense=dense;self.clock=clock or time.time
        self.credits=credits;self.balance={}
        self.setObjectName('reset_countdown');self.setFixedHeight(78 if dense else 96)
        self.hovered=False;self.pressed=False;self.focus_visible=False;self.view={};self.refresh_button=None
        self.setCursor(Qt.CursorShape.PointingHandCursor if dense else Qt.CursorShape.ArrowCursor)
        if dense:self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.refresh_time)
        if with_refresh:
            from compact_bubble import action_button
            self.refresh_button=action_button('refresh','刷新重置公告',parent=self);self.refresh_button.setObjectName('reset_refresh')
            self.refresh_button.setEnabled(not busy);self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.refresh_time()
    def refresh_time(self):
        now=self.clock()
        fresh=reset_view(self.snapshot,self.error,now)
        balance=credit_view(self.credits,now)
        changed=balance!=self.balance or any(fresh[k]!=self.view.get(k) for k in fresh if k!='next_change')
        self.view=fresh;self.balance=balance
        if changed:
            count=balance['count']
            self.credit_text='—' if count is None else f'{count} 次'
            self.schedule=schedule_caption(self.snapshot,fresh)
            self.expiries=expiry_lines(balance)
            if not self.expiries:
                self.expiries=['账户次数未返回' if count is None else '暂无可用的重置']
            heading='可用重置 '+self.credit_text
            self.setAccessibleName(heading+('；点击查看重置详情' if self.dense else ''))
            lines=[heading,*self.expiries,self.schedule]
            if balance['groups'] or fresh['phase']=='scheduled':lines.append('卡片上的时间为本机时间')
            description='\n'.join([*lines,fresh['description']])
            self.setAccessibleDescription(description);self.setToolTip(description);self.update()
        self.timer.stop()
        expiry=balance['next_change']
        delays=[delay for delay in (fresh['next_change'],expiry-now if expiry is not None else None) if delay is not None]
        if self.isVisible() and delays:
            self.timer.start(max(25,min(60000,math.ceil(min(delays)*1000))))
    def showEvent(self,event):super().showEvent(event);self.refresh_time()
    def hideEvent(self,event):self.timer.stop();self.hovered=False;self.pressed=False;super().hideEvent(event)
    def resizeEvent(self,event):
        if self.refresh_button:self.refresh_button.move(max(0,self.width()-22),0)
        super().resizeEvent(event)
    def enterEvent(self,event):
        if self.dense:self.hovered=True;self.update()
        super().enterEvent(event)
    def leaveEvent(self,event):self.hovered=False;self.pressed=False;self.update();super().leaveEvent(event)
    def mousePressEvent(self,event):
        if self.dense and event.button()==Qt.MouseButton.LeftButton:self.pressed=True;self.update();event.accept()
        else:super().mousePressEvent(event)
    def mouseReleaseEvent(self,event):
        clicked=self.pressed and event.button()==Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint())
        self.pressed=False;self.update()
        if clicked:self.expand.emit();event.accept()
        else:super().mouseReleaseEvent(event)
    def keyPressEvent(self,event):
        if self.dense and event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Space):self.expand.emit();event.accept()
        else:super().keyPressEvent(event)
    def focusInEvent(self,event):
        self.focus_visible=event.reason() in (Qt.FocusReason.TabFocusReason,Qt.FocusReason.BacktabFocusReason,Qt.FocusReason.ShortcutFocusReason)
        self.update();super().focusInEvent(event)
    def focusOutEvent(self,event):self.focus_visible=False;self.update();super().focusOutEvent(event)
    def visible_expiry_rows(self):
        available=self.height()-SCHEDULE_HEIGHT-1-HEADER_HEIGHT
        slots=max(0,min(2,available//EXPIRY_ROW_HEIGHT))
        if slots==2 and len(self.expiries)>2:
            return [self.expiries[0],f'另有 {len(self.expiries)-1} 组信息']
        return self.expiries[:slots]
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.dense and (self.hovered or self.pressed or self.focus_visible):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme_color(SELECTED if self.pressed else PANEL)));p.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),7,7)
        inset=4
        width=max(0,self.width()-2*inset)
        heading_width=max(0,width-(22 if self.refresh_button else 0))
        colors=palette()
        middle=Qt.AlignmentFlag.AlignVCenter
        elide=Qt.TextElideMode.ElideRight
        p.setFont(ui_font(16,True));p.setPen(QColor(colors['muted'] if self.balance['count'] is None else colors['ink']))
        count_metrics=QFontMetrics(p.font())
        count=count_metrics.elidedText(self.credit_text,elide,heading_width)
        p.drawText(QRectF(inset,0,heading_width,HEADER_HEIGHT),middle|Qt.AlignmentFlag.AlignRight,count)
        label_width=max(0,heading_width-count_metrics.horizontalAdvance(count)-6)
        p.setFont(ui_font(11));p.setPen(QColor(colors['muted']))
        metrics=QFontMetrics(p.font())
        label=metrics.elidedText('可用重置',elide,label_width)
        p.drawText(QRectF(inset,0,label_width,HEADER_HEIGHT),middle,label)
        for index,row in enumerate(self.visible_expiry_rows()):
            top=HEADER_HEIGHT+index*EXPIRY_ROW_HEIGHT
            p.drawText(QRectF(inset,top,width,EXPIRY_ROW_HEIGHT),middle,metrics.elidedText(row,elide,width))
        footer=self.height()-SCHEDULE_HEIGHT
        p.setPen(QColor(colors['border']));p.drawLine(inset,footer-1,self.width()-inset,footer-1)
        p.setPen(QColor(colors['accentText'] if self.view['phase']=='scheduled' else colors['muted']))
        p.drawText(QRectF(inset,footer,width,SCHEDULE_HEIGHT),middle,metrics.elidedText(self.schedule,elide,width))
