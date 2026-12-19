"""侧栏专注入口和沉浸视图。专注计时不写入自动采集的会话。"""
from __future__ import annotations

from .. import theme
from ..focus import FocusTimer
from ..icons import draw_icon
from ..widgets import RoundedButton
from .landscape import Landscape, SceneButton

s = theme.scale


class FocusTile(RoundedButton):
    """收起风景后仍可在任意页查看专注进度。"""

    def __init__(self, parent, view):
        self.view = view
        self._state_drawn = None
        super().__init__(parent, "", height=100, command=view.open, radius=16, fill="#F2F0FF",
                         fg=theme.ACCENT, hover="#EBE7FF")
        self.bind("<Map>", self._draw)

    def _draw(self, _event=None):
        if not self.view.visible and self.winfo_viewable():
            super()._draw()

    def _draw_content(self, w, h, fg):
        timer = self.view.timer
        self._state_drawn = timer.state
        label = {"idle": "专注计时", "running": "正在专注", "paused": "专注暂停",
                 "done": "专注完成"}[timer.state]
        draw_icon(self, s(23), s(23), "focus", fg, 16)
        self.create_text(s(36), s(23), text=label, font=theme.font(9, True), fill=fg, anchor="w")
        draw_icon(self, w-s(21), s(23), "next", fg, 13)
        self._display = timer.display
        self._digits = self.create_text(s(15), s(54), text=self._display, anchor="w",
                                        font=theme.number(19), fill=theme.TEXT_TITLE)
        y = h-s(19)
        x = s(17)
        self.create_line(x, y, w-x, y, fill="#DDD7FA", width=s(4), capstyle="round")
        self._bar = self.create_line(x, y, x+(w-x*2)*timer.progress, y,
                                     fill=fg, width=s(4), capstyle="round")
        if timer.state == "idle":
            self.create_oval(x-s(3), y-s(3), x+s(3), y+s(3), fill=fg, outline="")

    def refresh(self):
        if self.view.visible or not self.winfo_viewable():
            return
        timer = self.view.timer
        if self._state_drawn != timer.state:
            self._draw()
            return
        display = timer.display
        if self._display != display:
            self._display = display
            self.itemconfigure(self._digits, text=display)
            x, y = s(17), self.winfo_height()-s(19)
            self.coords(self._bar, x, y, x+(self.winfo_width()-x*2)*timer.progress, y)


class _FocusButton(SceneButton):
    """隐藏的时长选项和重置按钮不参与风景重绘。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bind("<Map>", self._draw)

    def _draw(self, _event=None):
        if self.master.visible and self.winfo_viewable():
            super()._draw()


class FocusView(Landscape):
    """在同一个窗口内切换，返回统计页不会结束倒计时。"""

    def __init__(self, app):
        self.app = app
        self.timer = FocusTimer()
        self.visible = False
        self._return_focus = None
        self._last_state = None
        self._alarm = None
        self._layout = None
        super().__init__(app.root, app._scene, immersive=True)
        self.tile = FocusTile(app.sidebar, self)
        self.back = _FocusButton(self, "返回", self.hide, icon="back", width=87, height=36)
        self.back.place(x=s(24), y=s(24))
        self.switch = _FocusButton(self, "换风景", app._change_scene, icon="landscape", width=102, height=36)
        self.switch.place(relx=1, x=-s(24), y=s(24), anchor="ne")
        self.action = _FocusButton(self, "开始专注", self.toggle, primary=True, icon="play",
                                   width=152, height=48, font=theme.font(11, True))
        self.stop = _FocusButton(self, "重置", self.reset, icon="restart", width=104, height=48)
        self.options = {m: _FocusButton(self, f"{m} 分钟", lambda minutes=m: self.select(minutes),
                                         width=86, height=36, font=theme.font(10))
                        for m in (15, 25, 45, 60)}
        app.root.bind("<Map>", self._on_map, add="+")
        app.root.bind("<Tab>", lambda e: self._tab(e, 1), add="+")
        app.root.bind("<Shift-Tab>", lambda e: self._tab(e, -1), add="+")

    def _on_map(self, event):
        # 恢复窗口时可能只有父控件收到 Map，按钮并不一定重新映射。
        if event.widget in (self, self.app.root):
            self.refresh()
        elif event.widget is not self.action:
            return
        if self.visible and self.action.winfo_viewable():
            self.action.focus_set()

    def _tab(self, event, step):
        if not self.visible:
            return
        order = (self.back, self.switch, *self.options.values(), self.action, self.stop)
        buttons = [button for button in order if button.winfo_viewable()]
        if event.widget in buttons:
            buttons[(buttons.index(event.widget) + step) % len(buttons)].focus_set()
        elif self.action in buttons:
            self.action.focus_set()
        return "break"

    def open(self):
        if self.visible:
            return
        self.app._close_calendar()
        self._return_focus = self.focus_get()
        self.app._preview.set_active(False)
        self.visible = True
        self.place(x=0, y=0, relwidth=1, relheight=1)
        # Canvas.lift 是图元排序命令，这里要提升整个窗口。
        self.tk.call("raise", self._w)
        # 首次映射前 action 尚未布局，先把焦点从下层输入框移开。
        if self.action.winfo_viewable():
            self.action.focus_set()
        else:
            self.focus_set()
        self.refresh()

    def hide(self, *, restore=True):
        if not self.visible:
            return
        self.visible = False
        self.place_forget()
        self.tile._draw()
        self.photo = self._key = None
        previous, self._return_focus = self._return_focus, None
        if restore and not self.app._hidden_to_tray:
            self.app.show_page(self.app.current_page)
            # 专注期间产生首条记录后，概览的「进入专注」可能已收起。
            if (previous is not None and previous is not self.app.root
                    and previous.winfo_exists() and previous.winfo_viewable()):
                previous.focus_set()
                return
        self.tile.focus_set()

    def select(self, minutes):
        if self.timer.select(minutes):
            self.refresh()

    def toggle(self):
        if self.timer.state == "running":
            self.timer.pause()
        else:
            self.timer.start()
        self.refresh()

    def reset(self):
        self.timer.reset()
        self.refresh()

    def cancel_alarm(self):
        if self._alarm is not None:
            self.after_cancel(self._alarm)
            self._alarm = None

    def refresh(self):
        self.cancel_alarm()
        if self.app._closing:
            return
        if self.timer.tick():
            self.app._focus_complete(self.timer.minutes)
        shown = not self.app._hidden_to_tray and self.app.root.winfo_viewable()
        if shown:
            if self.visible:
                self.redraw()
            else:
                self.tile.refresh()
        if self.timer.state == "running":
            # 托盘中只需唤醒一次完成提醒。提前恢复时 Map 会重新同步剩余时间。
            delay = 500 if shown else max(1, self.timer.remaining * 1000)
            self._alarm = self.after(delay, self.refresh)

    def _controls(self, state):
        idle = state in ("idle", "done")
        focus = self.focus_get()
        if (idle and focus is self.stop) or (not idle and focus in self.options.values()):
            self.action.focus_set()
        labels = {"idle": "开始专注", "running": "暂停", "paused": "继续专注", "done": "再来一轮"}
        self.action.set_text(labels[state])
        self.action.set_icon("pause" if state == "running" else "play")
        self.action.place(relx=.5, rely=.64, x=0 if idle else -s(59), anchor="center")
        if idle:
            self.stop.place_forget()
        else:
            self.stop.place(relx=.5, rely=.64, x=s(83), anchor="center")
        for index, (minutes, button) in enumerate(self.options.items()):
            if idle:
                button.primary = self.timer.minutes == minutes
                button.place(relx=.5, rely=.51, x=s((index-1.5)*98), anchor="center")
                button._draw()
            else:
                button.place_forget()

    def redraw(self, _event=None):
        if not self.visible or not self.winfo_viewable():
            return
        super().redraw()
        if self.photo is None:
            return
        w, h = self.winfo_width(), self.winfo_height()
        state = self.timer.state
        if self._last_state != (state, self.timer.minutes):
            self._last_state = (state, self.timer.minutes)
            self._controls(state)
        layout = (w, h, self._last_state)
        display = self.timer.display
        if self._layout == layout:
            # 倒计时的每秒更新仅移动进度图元并替换数字，保留文字、风景和控件。
            if self._display != display:
                self._display = display
                self.itemconfigure(self._digits, text=display)
                if state in ("running", "paused"):
                    self._update_progress(w, h)
            return
        self._layout, self._display = layout, display
        self.delete("time")
        title = {"idle": "专注计时", "running": "正在专注", "paused": "已暂停", "done": "专注完成"}[state]
        self.create_text(w/2, h*.24, text=title, fill="white", font=theme.font(15, True), tags="time")
        self._digits = self.create_text(w/2, h*.365, text=display, fill="white",
                                        font=theme.number(64 if h > s(660) else 50), tags="time")
        if state in ("running", "paused"):
            y, left = h*.506, w/2 - s(181)
            self.create_line(left, y, w-left, y, fill="#9394B7", width=s(3), tags="time")
            self._bar = self.create_line(0, 0, 0, 0, fill="white", width=s(4), tags="time")
            self._knob = self.create_oval(0, 0, 0, 0, outline="", fill="white", tags="time")
            self._update_progress(w, h)
        caption = {"idle": "选择时长，留一段时间给手上的事", "running": "返回后，计时会继续",
                   "paused": "准备好了就继续", "done": f"你完成了 {self.timer.minutes} 分钟专注，休息一下吧"}
        self.create_text(w/2, h*.77, text=caption[state], font=theme.font(11), fill="white", tags="time")
        self.create_text(w/2, h-s(32), text="F O C U S    T I M E", font=theme.number(9),
                         fill="#EAE8FF", tags="time")

    def _update_progress(self, w, h):
        y, left = h*.506, w/2 - s(181)
        x = left + (w-left*2)*self.timer.progress
        self.coords(self._bar, left, y, x, y)
        self.coords(self._knob, x-s(5), y-s(5), x+s(5), y+s(5))
