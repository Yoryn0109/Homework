"""补码加减法运算模拟器 —— 界面层（Tkinter）。

界面只负责“画”，所有算术都在 src/core/complement.py 里完成。
这样界面可以随时换（Tkinter / Pygame / Web），算法不用动。

界面分四块：
    1. 顶部：位宽、运算符、操作数 A / B 的输入区；
    2. 中部：当前步骤的标题与讲解文字；
    3. 下方：位串画布，逐列高亮符号位、进位、结果；
    4. 底部：上一步 / 下一步 / 自动播放 / 跳到结果，以及结果条。

关于清晰度（“毛边”）：
    Windows 默认会把不认识 DPI 的程序按位图放大（150% 缩放下放大 1.5 倍），
    文字和方格边缘都会被插值糊掉。这里在创建窗口前声明 DPI 感知，
    然后按实际缩放比例（scale）重算所有像素尺寸，让界面直接以物理像素绘制，
    并且画布里的坐标全部取整，避免半像素导致的锯齿。
"""
# 界面分四块：顶部输入区 / 中部讲解区 / 下方位串画布 / 底部操作条
# 所有绘制坐标经 _px() 按缩放比例取整，避免高分屏锯齿

from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox

# 允许直接双击运行 src/ui/app.py 时也能找到 src 包
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

from src.core.complement import (  # noqa: E402
    OP_ADD,
    OP_SUB,
    SUPPORTED_BITS,
    ComplementError,
    group_bits,
    solve,
    value_range,
)

# 浅色界面与语义色
BG = "#F2F3F7"
CARD = "#FFFFFF"
TEXT = "#191B22"
BODY = "#353945"
MUTED = "#626A7B"
PRIMARY = "#0068DB"
PRIMARY_DARK = "#0056B8"
SOFT = "#EDF4FF"
LINE = "#DDE2EB"
SEG = "#F0F1F5"
SEG_HOVER = "#E3E7EE"
OK, OK_BG = "#116546", "#E0F6EB"
DANGER, DANGER_BG = "#AB371F", "#FFEBE6"
WARN = "#AE5700"
UI = {"darwin": "PingFang SC", "win32": "Microsoft YaHei UI"}.get(sys.platform, "sans-serif")
MONO = "Menlo" if sys.platform == "darwin" else "Consolas"
FONT_UI = (UI, 10)
FONT_UI_BOLD = (UI, 10, "bold")
FONT_SMALL = (UI, 9)
FONT_TITLE = (UI, 18, "bold")
FONT_STEP = (UI, 13, "bold")
FONT_MONO = (MONO, 12)


def rounded(canvas, x, y, w, h, radius, fill):
    r = min(radius, w / 2, h / 2)
    return canvas.create_polygon(
        x+r,y, x+w-r,y, x+w,y, x+w,y+r, x+w,y+h-r, x+w,y+h,
        x+w-r,y+h, x+r,y+h, x,y+h, x,y+h-r, x,y+r, x,y,
        smooth=True, splinesteps=16, fill=fill, outline="")


class Panel(tk.Canvas):
    """用画布绘制圆角底色，内部控件由 pack 排版。"""
    def __init__(self, parent, radius, color=CARD):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0)
        self.radius, self.color = radius, color
        self.bind("<Configure>", self.repaint)

    def repaint(self, event=None):
        self.delete("all")
        rounded(self, 0, 0, self.winfo_width(), self.winfo_height(),
                self.radius, self.color)


class Action(tk.Canvas):
    """支持键盘焦点、禁用和选中状态的圆角按钮。"""
    def __init__(self, parent, text, command, width, height, scale, style="plain"):
        self.scale, self.caption, self.command = scale, text, command
        self.style, self.active, self.hover = style, False, False
        background = parent.color if isinstance(parent, Panel) else parent["bg"]
        super().__init__(parent, width=round(width*scale), height=round(height*scale),
                         bd=0, bg=background, highlightthickness=0, takefocus=1,
                         cursor="hand2")
        self.bind("<Configure>", self.draw)
        self.bind("<Enter>", lambda e: self.highlight(True))
        self.bind("<Leave>", lambda e: self.highlight(False))
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", self.invoke)
        self.bind("<space>", self.invoke)

    def _release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def highlight(self, value):
        self.hover = value
        self.draw()

    def invoke(self, event=None):
        if self["state"] != "disabled":
            self.winfo_toplevel().focus_set()
            self.command()
        return "break"

    def paint(self, active=None, enabled=None, text=None):
        if active is not None:
            self.active = active
        if enabled is not None:
            self.configure(state="normal" if enabled else "disabled",
                           cursor="hand2" if enabled else "arrow", takefocus=int(enabled))
        if text is not None:
            self.caption = text
        self.draw()

    def draw(self, event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 or h < 2:
            return
        colors = {"plain": (CARD, SOFT, BODY), "blue": (PRIMARY, PRIMARY_DARK, CARD),
                  "link": (self["bg"], "#DFEAFE", PRIMARY),
                  "segment": (SEG, SEG_HOVER, BODY), "step": (CARD, SEG, MUTED)}
        base, hover, fg = colors[self.style]
        if self.active:
            base = hover = CARD if self.style == "segment" else SOFT
            fg = PRIMARY
        if self["state"] == "disabled":
            fg, hover = "#9CA3B1", base
        inset = 0
        if self.focus_get() == self:
            rounded(self, 0, 0, w, h, 10*self.scale, PRIMARY)
            inset = round(2*self.scale)
        rounded(self, inset, inset, w-2*inset, h-2*inset, 9*self.scale,
                hover if self.hover else base)
        font = FONT_UI_BOLD if self.active or self.style == "blue" else FONT_UI
        self.create_text(w//2, h//2, text=self.caption, font=font, fill=fg)


def enable_dpi_awareness():
    """声明 DPI 感知，让窗口直接按物理像素绘制，避免系统位图放大导致的模糊。"""
    if sys.platform != "win32":
        return
    try:
        # 2 = PROCESS_PER_MONITOR_DPI_AWARE
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# ======================================================================
# 小工具控件
# ======================================================================


class NumberStepper(tk.Frame):
    """自定义步进输入框： [−] [ 数值 ] [+] 。

    比原生 Spinbox 更干净：边框粗细、颜色、箭头都由自己控制，
    也不会出现系统主题那两枚毛糙的小三角。
    """

    def __init__(self, master, var, scale, step=1):
        super().__init__(master, bg=CARD)
        self.var = var
        self.scale = scale
        self.step = step
        self.lo, self.hi = -128, 127

        self.minus = self._arrow("−", -1)
        self.minus.pack(side="left")
        self.entry = tk.Entry(
            self, textvariable=var, width=11, font=FONT_MONO, justify="center",
            bd=0, relief="flat", bg="#FFFFFF", fg=TEXT, insertbackground=TEXT,
            highlightthickness=1, highlightbackground=LINE,
            highlightcolor=PRIMARY, disabledbackground="#FFFFFF")
        self.entry.pack(side="left", ipady=self._px(4), padx=self._px(4))
        self.plus = self._arrow("+", 1)
        self.plus.pack(side="left")

    def _px(self, value):
        return int(round(value * self.scale))

    def _arrow(self, text, direction):
        return Action(self, text, lambda: self.bump(direction), 25, 32, self.scale, "link")


    def bump(self, direction):
        """点一次加/减 step，并夹在本位宽的表示范围内。"""
        try:
            value = int(self.var.get())
        except ValueError:
            value = 0
        value += direction * self.step
        value = max(self.lo, min(self.hi, value))
        self.var.set(str(value))
        self.winfo_toplevel().compute()

    def set_range(self, lo, hi):
        self.lo, self.hi = lo, hi


# ======================================================================
# 位串画布：把一行行 BitRow 画成带高亮的方格
# ======================================================================
class BitCanvas(tk.Canvas):
    """绘制定长位串，按四位分组，右对齐进位和加数。"""

    def __init__(self, master, scale=1.0, **kwargs):
        super().__init__(master, bg=CARD, bd=0, highlightthickness=0, **kwargs)
        self.scale = scale
        self.label_w = self._px(180)
        self._step = None
        self._label_font = tkfont.Font(font=FONT_UI_BOLD)
        self._note_font = tkfont.Font(font=FONT_SMALL)
        self.bind("<Configure>", self._on_configure)

    def _px(self, value):
        return int(round(value * self.scale))

    def show(self, step):
        """显示一个步骤，None 表示清空。"""
        self._step = step
        self._draw()

    def _on_configure(self, _event):
        self._draw()

    # ---------------------------------------------------------- 绘制主体
    def _draw(self):
        self.delete("all")
        step = self._step
        if step is None or not step.rows:
            return
        rows = step.rows
        width = max(self.winfo_width(), self._px(480))
        max_len = max((len(r.bits) for r in rows), default=8) or 8

        nib_count = max(0, (max_len - 1) // 4)
        self.gap = self._px(3 if max_len > 17 else 6)
        self.nibble_extra = self._px(6 if max_len > 17 else 11)
        avail = width - self.label_w - self._px(12)

        def fit_cell(extra):
            """在预留 extra 像素给行尾注释的前提下，算出格子宽度。"""
            return (avail - extra - (max_len - 1) * self.gap
                    - nib_count * self.nibble_extra) / float(max_len)

        # 注释优先：先留出最宽注释的位置；格子被压得太窄时干脆不画注释
        notes = [r.note for r in rows if r.note]
        widest_note = max((self._note_font.measure(t) for t in notes), default=0)
        show_notes = True
        cell_w = fit_cell(widest_note + self._px(26) if widest_note else 0)
        if widest_note and cell_w < self._px(22):
            show_notes = False
            cell_w = fit_cell(0)
        cell_w = int(max(self._px(14), min(self._px(45), cell_w)))

        def x_of(col):
            return self.label_w + col * (cell_w + self.gap) \
                + self.nibble_extra * (nib_count - (max_len-1-col)//4)

        # 根据可用高度缩放行距，保证溢出判断中的全部位串可见。
        height = self.winfo_height()
        lines = sum(r.kind == "line" for r in rows)
        self.line_h = self._px(12)
        self.row_h = min(self._px(52), max(1, (height - lines*self.line_h - 4)
                                            // max(1, len(rows)-lines)))
        self.cell_h = min(self._px(40), max(1, self.row_h-self._px(5)))
        content_h = self.line_h*lines + self.row_h*(len(rows)-lines)
        y = max(1, (height-content_h+self.row_h-self.cell_h)//2)

        digit_px = int(max(self._px(12), min(self._px(18), cell_w * 0.78)))
        for row in rows:
            if row.kind == "line":
                mid = y + self.line_h // 2
                self.create_line(x_of(0), mid, x_of(max_len - 1) + cell_w, mid,
                                 fill="#9DA9BA", width=max(1, self._px(2)))
                y += self.line_h
                continue
            if not row.bits:
                y += self.row_h
                continue

            cy = y + self.cell_h // 2
            if row.label:
                label = row.label
                if row.kind == "result" and self._label_font.measure(label) > self.label_w-self._px(20):
                    # 完整算式已在标题栏显示，长操作数不挤占位串空间。
                    label = "结果补码"
                self.create_text(self.label_w - self._px(16), cy,
                                 text=label, anchor="e",
                                 font=FONT_UI_BOLD, fill=BODY)

            offset = max_len - len(row.bits)      # 右侧对齐
            for i, ch in enumerate(row.bits):
                col = offset + i
                x = x_of(col)
                center = x + cell_w // 2
                if row.kind == "carry":
                    # 强调非零进位
                    self.create_text(center, cy, text=ch,
                                     font=(MONO, -digit_px, "bold"),
                                     fill=WARN if ch == "1" else "#8591A3")
                    if i in row.marks:
                        r = min(cell_w, self.cell_h) // 2
                        self.create_oval(center - r, cy - r, center + r, cy + r,
                                         outline=WARN, width=max(1, self._px(2)))
                    continue
                fill, fg = self._cell_style(row, i)
                rounded(self, x, y, cell_w, self.cell_h, self._px(7), fill)

                self.create_text(
                    center, cy, text=ch,
                    font=(MONO, -digit_px,
                          "bold" if i < max(1, row.head) else "normal"),
                    fill=fg)

            note_x = x_of(max_len - 1) + cell_w + self._px(12)
            if row.note and show_notes and note_x < width - self._px(40):
                self.create_text(note_x, cy, text=row.note, anchor="w",
                                 font=FONT_SMALL, fill=MUTED)
            y += self.row_h

        bounds = self.bbox("all")
        if bounds:
            self.move("all", (width - bounds[0] - bounds[2]) // 2, 0)

    @staticmethod
    def _cell_style(row, index):
        if index in row.marks:
            return "#FFE2AC", WARN
        if row.kind == "result":
            return "#DDF6EB", OK
        if index == 0 or (index == 1 and ("双符号位" in row.label or row.bits.startswith(" "))):
            return "#DCEBFF", PRIMARY
        return "#F0F3F8", TEXT


class ComplementApp(tk.Tk):
    """补码加减法模拟器主窗口。"""

    def __init__(self):
        enable_dpi_awareness()
        super().__init__()

        self.scale = min(self._detect_scale(), self.winfo_screenwidth()/1040,
                         self.winfo_screenheight()/760)
        try:
            # 让磅值字号与下面按 scale 换算的像素尺寸保持同一比例
            self.tk.call("tk", "scaling", self.scale * 96.0 / 72.0)
        except tk.TclError:
            pass

        self.title("补码加减法运算模拟器 | 计算机导论综合实验")
        # 小屏幕（1366×768 一类）上不要让窗口超出屏幕
        width = min(self._px(1080), self.winfo_screenwidth() - self._px(24))
        height = min(self._px(760), self.winfo_screenheight() - self._px(80))
        self.geometry("{}x{}".format(width, height))
        self.minsize(min(self._px(1000), width), min(self._px(680), height))
        self.configure(bg=BG)

        # 运行时状态
        self.solution = None
        self.index = 0
        self.op = OP_ADD
        self.bits = 8
        self.playing = False
        self._after_id = None

        self._build()
        self._bind_keys()
        for var in (self.a_var, self.b_var):
            var.trace_add("write", self._mark_edited)
        self._sync_ranges()
        self.compute()          # 启动就演示一组默认数据

    # ------------------------------------------------------------ 缩放
    def _detect_scale(self):
        """取当前屏幕的缩放比例（96 DPI 记为 1.0）。"""
        try:
            dpi = float(self.winfo_fpixels("1i"))
        except tk.TclError:
            dpi = 96.0
        return max(1.0, min(2.5, dpi / 96.0))

    def _px(self, value):
        """把设计稿上的逻辑像素换算成当前屏幕的物理像素。"""
        return int(round(value * self.scale))

    # ------------------------------------------------------------ 布局
    def _build(self):
        self._build_header()
        self._build_controls()
        self._build_result_bar()     # 先占住底部
        self._build_nav()
        self._build_middle()

    def _action(self, parent, text, command, width, height=34, style="plain"):
        return Action(parent, text, command, width, height, self.scale, style)

    def _build_header(self):
        px = self._px
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=px(24), pady=(px(16), px(14)))
        icon = tk.Canvas(head, width=px(40), height=px(40), bg=BG, highlightthickness=0)
        icon.pack(side="left", padx=(0, px(12)))
        rounded(icon, 0, 0, px(40), px(40), px(12), PRIMARY)
        for i, char in enumerate("0110"):
            icon.create_text(px(14+12*(i%2)), px(12+15*(i//2)), text=char,
                             fill=CARD, font=(MONO, 11, "bold"))
        tk.Label(head, text="补码加减法模拟器", font=FONT_TITLE,
                 bg=BG, fg=TEXT).pack(side="left")
        for label, a, op, b in [("减法转换", 45, OP_SUB, 90),
                                ("负溢出", -100, OP_ADD, -50),
                                ("正溢出", 100, OP_ADD, 60)]:
            self._action(head, label, lambda x=a, o=op, y=b: self._example(x, o, y),
                         80, 32, "link").pack(side="right")
        tk.Label(head, text="示例", bg=BG, fg=MUTED, font=FONT_SMALL).pack(side="right")

    def _example(self, a, op, b):
        self.bits = 8
        self._paint_bits()
        self._sync_ranges()
        self.a_var.set(str(a))
        self.b_var.set(str(b))
        self._set_op(op)

    def _build_controls(self):
        px = self._px
        card = Panel(self, px(18))
        card.pack(fill="x", padx=px(22), pady=(0, px(12)))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=px(20), pady=px(15))

        def field(title):
            box = tk.Frame(row, bg=CARD)
            box.pack(side="left", expand=True, fill="x")
            tk.Label(box, text=title, font=FONT_SMALL, fg=MUTED, bg=CARD,
                     padx=0).pack(anchor="w", pady=(0, px(5)))
            return box

        bits_wrap = Panel(field("位宽"), px(10), SEG)
        bits_wrap.pack(anchor="w")
        self.bits_buttons = {}
        for bits in SUPPORTED_BITS:
            btn = self._action(bits_wrap, str(bits), lambda b=bits: self._set_bits(b),
                               40, 30, "segment")
            btn.pack(side="left", padx=px(2), pady=px(3))
            self.bits_buttons[bits] = btn
        self._paint_bits()
        ops = Panel(field("运算"), px(10), SEG)
        ops.pack(anchor="w")
        self.btn_add = self._action(ops, "A + B", lambda: self._set_op(OP_ADD), 64, 30, "segment")
        self.btn_sub = self._action(ops, "A − B", lambda: self._set_op(OP_SUB), 64, 30, "segment")
        for btn in (self.btn_add, self.btn_sub):
            btn.pack(side="left", padx=px(2), pady=px(3))
        self._set_op(OP_ADD)
        self.a_var, self.b_var = tk.StringVar(value="-78"), tk.StringVar(value="-49")
        self.stepper_a = NumberStepper(field("操作数 A"), self.a_var, self.scale)
        self.stepper_b = NumberStepper(field("操作数 B"), self.b_var, self.scale)
        for stepper in (self.stepper_a, self.stepper_b):
            stepper.pack(anchor="w")
        self.btn_run = self._action(row, "开始演示", lambda: self.compute(autoplay=True),
                                    124, 38, "blue")
        self.btn_run.pack(side="right", anchor="s")

    def _build_middle(self):
        px = self._px
        wrap = Panel(self, px(18))
        wrap.pack(fill="both", expand=True, padx=px(22))
        rail = tk.Frame(wrap, bg=CARD)
        rail.pack(fill="x", padx=px(16), pady=(px(13), px(10)))
        self.steps_nav = []
        for i, title in enumerate(("操作数", "求补 A", "求补 B", "竖式相加", "溢出判断", "结果")):
            button = self._action(rail, f"{i+1}   {title}", lambda n=i: self._go(n),
                                  100, 34, "step")
            button.pack(side="left", expand=True, fill="x", padx=px(2))
            self.steps_nav.append(button)
        tk.Frame(wrap, height=1, bg=LINE).pack(fill="x", padx=px(22))
        bar = tk.Frame(wrap, bg=CARD)
        bar.pack(fill="x", padx=px(24), pady=(px(12), px(4)))
        self.step_title = tk.Label(bar, font=FONT_STEP, bg=CARD, fg=TEXT)
        self.step_title.pack(side="left")
        self.expr = tk.Label(bar, font=FONT_UI_BOLD, bg=CARD, fg=PRIMARY)
        self.expr.pack(side="right")
        self.detail = tk.Text(wrap, height=3, wrap="char", font=FONT_UI, bg=CARD,
                              fg=BODY, bd=0, padx=0, pady=0, spacing3=px(2),
                              highlightthickness=0, takefocus=0, cursor="arrow")
        self.detail.bind("<Configure>", self._resize_detail)
        self.detail.pack(fill="x", padx=px(26))
        self.canvas = BitCanvas(wrap, scale=self.scale, height=px(230))
        self.canvas.pack(fill="both", expand=True, padx=px(14), pady=(px(4), px(12)))

    def _go(self, index):
        if self.solution:
            self.stop_play()
            self.index = index
            self.refresh()

    def _build_nav(self):
        px = self._px
        bar = tk.Frame(self, bg=BG)
        bar.pack(side="bottom", fill="x", padx=px(22), pady=px(12))
        self.btn_prev = self._action(bar, "‹   上一步", self.prev_step, 100)
        self.btn_next = self._action(bar, "下一步   ›", self.manual_next, 100)
        self.btn_play = self._action(bar, "自动播放", self.toggle_play, 110, style="blue")
        self.btn_end = self._action(bar, "跳到结果", self.jump_end, 94, style="link")
        for btn in (self.btn_prev, self.btn_next, self.btn_play, self.btn_end):
            btn.pack(side="left", padx=(0, px(8)))
        tk.Label(bar, text="←  →  切换步骤      空格  播放 / 暂停", font=FONT_SMALL,
                 bg=BG, fg=MUTED).pack(side="right")

    def _build_result_bar(self):
        self.result_bar = Panel(self, self._px(13))
        self.result_bar.pack(side="bottom", fill="x", padx=self._px(22), pady=(0,self._px(14)))
        self.result_label = tk.Label(self.result_bar, font=FONT_UI_BOLD, anchor="center",
                                     wraplength=self._px(920), justify="center")
        self.result_label.pack(padx=self._px(12), pady=self._px(10))


    def _mark_edited(self, *_):
        if self.solution is None:
            return
        self.stop_play()
        self.solution = None
        self.canvas.show(None)
        self.step_title.configure(text="输入操作数")
        self.expr.configure(text="")
        self._set_detail("按回车计算，或点击“开始演示”逐步播放。")
        self.result_bar.color = CARD
        self.result_bar.repaint()
        self.result_label.configure(text="等待计算", bg=CARD, fg=MUTED)
        for btn in self.steps_nav + [self.btn_prev, self.btn_next, self.btn_end, self.btn_play]:
            btn.paint(active=False, enabled=False)

    def _bind_keys(self):
        self.bind("<Left>", lambda e: self._hotkey(self.prev_step))
        self.bind("<Right>", lambda e: self._hotkey(self.manual_next))
        self.bind("<space>", lambda e: self._hotkey(self.toggle_play))
        for stepper in (self.stepper_a, self.stepper_b):
            stepper.entry.bind("<Return>", lambda e: self.compute())

    def _hotkey(self, action):
        """方向键 / 空格翻页；焦点在输入框里时不抢按键。"""
        widget = self.focus_get()
        if widget is not None and widget.winfo_class() in (
                "Entry", "TEntry", "Text", "Spinbox", "TSpinbox"):
            return
        action()

    def _set_bits(self, bits):
        if bits == self.bits:
            return
        self.bits = bits
        self._paint_bits()
        self._sync_ranges()
        self.compute()

    def _paint_bits(self):
        for value, button in self.bits_buttons.items():
            button.paint(active=value == self.bits)

    def _set_op(self, op):
        self.op = op
        self.btn_add.paint(active=op == OP_ADD)
        self.btn_sub.paint(active=op == OP_SUB)
        if hasattr(self, "canvas"):
            self.compute()


    def _sync_ranges(self):
        """位宽变化后更新输入框的取值范围，并夹紧当前值。"""
        lo, hi = value_range(self.bits)
        for stepper in (self.stepper_a, self.stepper_b):
            stepper.set_range(lo, hi)
        for var in (self.a_var, self.b_var):
            try:
                value = int(var.get())
            except ValueError:
                continue
            if value < lo:
                var.set(str(lo))
            elif value > hi:
                var.set(str(hi))

    # ------------------------------------------------------------ 计算与刷新
    def compute(self, autoplay=False):
        """读输入、算一遍、回到第 1 步。

        autoplay=True 时（点“开始演示”）算完立刻自动播放一遍，
        这样即使输入没变、画面和刚才一模一样，点击也有明确的反馈。
        """
        self.stop_play()
        try:
            a = int(self.a_var.get().strip())
            b = int(self.b_var.get().strip())
        except ValueError:
            messagebox.showwarning("输入有误", "A、B 必须是十进制整数。", parent=self)
            return
        try:
            solution = solve(self.bits, self.op, a, b)
        except ComplementError as exc:
            self._mark_edited()
            messagebox.showwarning("无法计算", str(exc), parent=self)
            return
        self.solution = solution
        self.btn_play.paint(enabled=True)
        self.index = 0
        self.refresh()
        if autoplay:
            self.start_play()

    def refresh(self):
        solution = self.solution
        if solution is None:
            return
        step = solution.steps[self.index]
        self.step_title.configure(text=step.title)
        self.steps_nav[2].paint(text="3   求补 B" if solution.operator == OP_ADD else "3   求补 −B")
        b = f"({solution.b})" if solution.b < 0 else str(solution.b)
        op = "+" if solution.operator == OP_ADD else "−"
        self.expr.configure(text=f"{solution.bits} 位     {solution.a} {op} {b}")
        self._set_detail(step.detail)
        self.canvas.show(step)
        for i, btn in enumerate(self.steps_nav):
            btn.paint(active=i == self.index, enabled=True)
        self.btn_prev.paint(enabled=self.index > 0)
        self.btn_next.paint(enabled=self.index < len(solution.steps)-1)
        self.btn_end.paint(enabled=self.index < len(solution.steps)-1)
        self._update_result()


    def _set_detail(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.see("1.0")
        self.detail.configure(state="disabled", height=min(6, text.count("\n")+1))
        self.detail.after_idle(self._resize_detail)

    def _resize_detail(self, event=None):
        lines = self.detail.count("1.0", "end-1c", "displaylines")
        height = min(6, (lines[0] if lines else 0) + 1)
        if int(self.detail["height"]) != height:
            self.detail.configure(height=height)

    def _update_result(self):
        s = self.solution
        if self.index < s.reveal_from:
            bg, fg = CARD, MUTED
            lo, hi = value_range(s.bits)
            text = f"{s.bits} 位补码范围   {lo} 至 {hi}       ·       第 {s.reveal_from+1} 步显示运算结果"
        else:
            bg, fg = (DANGER_BG, DANGER) if s.overflow else (OK_BG, OK)
            code = format(int(s.sum_bits, 2), f"0{s.bits//4}X")
            text = f"{s.overflow_kind or '未溢出'}     {group_bits(s.sum_bits)}    ·    0x{code}    ·    机器读数 {s.wrap_value}"
            if s.overflow:
                text += f"    ·    数学结果 {s.true_result}"
        self.result_bar.color = bg
        self.result_bar.repaint()
        self.result_label.configure(bg=bg, fg=fg, text=text)


    def prev_step(self):
        if self.solution and self.index > 0:
            self.stop_play()
            self.index -= 1
            self.refresh()

    def next_step(self):
        if self.solution and self.index < len(self.solution.steps) - 1:
            self.index += 1
            self.refresh()

    def manual_next(self):
        """用户手动点“下一步”：先停下自动播放，避免和定时器抢着翻页。"""
        self.stop_play()
        self.next_step()

    def jump_end(self):
        if self.solution:
            self.stop_play()
            self.index = len(self.solution.steps) - 1
            self.refresh()

    def toggle_play(self):
        if self.playing:
            self.stop_play()
        else:
            self.start_play()

    def start_play(self):
        """从当前步骤开始自动播放（已经在最后一步就从头放）。

        先停一拍再前进，这样点了“开始演示”之后第 1 步能看清楚，
        而不是一闪而过直接跳到第 2 步。
        """
        if self.solution is None:
            return
        if self.index >= len(self.solution.steps) - 1:
            self.index = 0
            self.refresh()
        self.playing = True
        self.btn_play.paint(text="暂停")
        self._schedule_tick()

    def _schedule_tick(self):
        self._after_id = self.after(1800, self._play_tick)

    def _play_tick(self):
        self._after_id = None
        if not self.playing:
            return
        if self.index >= len(self.solution.steps) - 1:
            self.stop_play()
            return
        self.next_step()
        if self.index == len(self.solution.steps)-1:
            self.stop_play()
        else:
            self._schedule_tick()

    def stop_play(self):
        self.playing = False
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        self.btn_play.paint(text="自动播放")


def main():
    app = ComplementApp()
    app.mainloop()


if __name__ == "__main__":
    main()
