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
# 界面主框架：顶部输入区、中部讲解区、下方位串画布、底部操作条 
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

# ---------------------------------------------------------------- 配色（黑白）
BG = "#F4F4F4"          # 页面背景（浅灰）
CARD = "#FFFFFF"        # 卡片背景
BORDER = "#DEDEDE"      # 卡片描边
LINE = "#D2D2D2"        # 输入框描边
TEXT = "#111111"        # 主文字
BODY = "#2B2B2B"        # 正文
MUTED = "#6E6E6E"       # 次要文字
PRIMARY = "#111111"     # 主色（黑）
PRIMARY_DARK = "#000000"
OK = "#1A1A1A"
OK_BG = "#F0F0F0"
DANGER = "#FAFAFA"
DANGER_BG = "#111111"
WARN = "#111111"
SOFT = "#F0F0F0"
SEG = "#EDEDED"         # 未选中分段按钮
SEG_HOVER = "#DCDCDC"

# 字体（字号用磅值，DPI 感知后由 Tk 按真实 DPI 换算）
FONT_UI = ("Microsoft YaHei UI", 10)
FONT_UI_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_TITLE = ("Microsoft YaHei UI", 17, "bold")
FONT_STEP = ("Microsoft YaHei UI", 12, "bold")
FONT_MONO = ("Consolas", 11)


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
def hover_bind(widget, normal, active):
    """给按钮加悬停变色。"""
    widget.bind("<Enter>", lambda _e: widget.configure(bg=active))
    widget.bind("<Leave>", lambda _e: widget.configure(bg=normal))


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
            self, textvariable=var, width=6, font=FONT_MONO, justify="center",
            bd=0, relief="flat", bg="#F7F7F7", fg=TEXT, insertbackground=TEXT,
            highlightthickness=1, highlightbackground=LINE,
            highlightcolor=PRIMARY, disabledbackground="#F7F7F7")
        self.entry.pack(side="left", ipady=self._px(3), padx=self._px(3))
        self.plus = self._arrow("+", 1)
        self.plus.pack(side="left")

    def _px(self, value):
        return int(round(value * self.scale))

    def _arrow(self, text, direction):
        button = tk.Button(
            self, text=text, font=FONT_UI_BOLD, bd=0, relief="flat",
            width=1, padx=self._px(6), pady=self._px(2), bg=SOFT, fg=BODY,
            activebackground=SEG_HOVER, activeforeground=TEXT,
            cursor="hand2", takefocus=0,
            command=lambda: self.bump(direction))
        hover_bind(button, SOFT, SEG_HOVER)
        return button

    def bump(self, direction):
        """点一次加/减 step，并夹在本位宽的表示范围内。"""
        try:
            value = int(self.var.get())
        except ValueError:
            value = 0
        value += direction * self.step
        value = max(self.lo, min(self.hi, value))
        self.var.set(str(value))

    def set_range(self, lo, hi):
        self.lo, self.hi = lo, hi


# ======================================================================
# 位串画布：把一行行 BitRow 画成带高亮的方格
# ======================================================================
# BitCanvas：逐位绘制位串，符号位/结果位/进位位分色高亮，溢出位单独标出
class BitCanvas(tk.Canvas):
    """专门用来画补码位串的 Canvas。

    每一行从左到右画格子，每 4 位（一个十六进制半字节）加宽一点间距；
    符号位列用蓝色、结果行用绿色、重点列用琥珀色，进位行只画数字不画格子。

    所有坐标都取整，格子用直角矩形（Tk 的画布不做抗锯齿，
    圆角反而会露出阶梯状的毛刺，直角 + 像素对齐最干净）。
    """

    def __init__(self, master, scale=1.0, **kwargs):
        super().__init__(master, bg=CARD, bd=0, highlightthickness=0, **kwargs)
        self.scale = scale
        self.cell_h = self._px(34)
        self.row_h = self._px(48)
        self.line_h = self._px(22)
        self.label_w = self._px(172)
        self.gap = self._px(7)
        self.nibble_extra = self._px(13)
        self._step = None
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
        avail = width - self.label_w - self._px(24)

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
        cell_w = int(max(self._px(14), min(self._px(38), cell_w)))

        def x_of(col):
            return self.label_w + col * (cell_w + self.gap) \
                + self.nibble_extra * (col // 4)

        # 内容整体在画布里垂直居中，窗口拉高时不会全部挤在顶部
        content_h = sum(self.line_h if r.kind == "line" else self.row_h
                        for r in rows if r.bits or r.kind == "line")
        y = max(self._px(10), (self.winfo_height() - content_h) // 2)

        digit_px = int(max(self._px(9), min(self._px(15), cell_w * 0.50)))
        for row in rows:
            if row.kind == "line":
                mid = y + self.line_h // 2
                self.create_line(x_of(0), mid, x_of(max_len - 1) + cell_w, mid,
                                 fill="#111111", width=max(1, self._px(2)))
                y += self.line_h
                continue
            if not row.bits:
                y += self.row_h
                continue

            cy = y + self.cell_h // 2
            if row.label:
                self.create_text(self.label_w - self._px(14), cy,
                                 text=row.label, anchor="e",
                                 font=FONT_UI_BOLD, fill=BODY)

            offset = max_len - len(row.bits)      # 右侧对齐
            for i, ch in enumerate(row.bits):
                col = offset + i
                x = x_of(col)
                center = x + cell_w // 2
                if row.kind == "carry":
                    # 进位行只画数字：有进位是黑的，没有是浅灰
                    self.create_text(center, cy, text=ch,
                                     font=("Consolas", -digit_px, "bold"),
                                     fill=WARN if ch == "1" else "#BFBFBF")
                    if i in row.marks:
                        r = cell_w // 2 + self._px(3)
                        self.create_oval(center - r, cy - r, center + r, cy + r,
                                         outline="#111111", width=max(1, self._px(2)))
                    continue
                fill, outline, fg = self._cell_style(row, i)
                self.create_rectangle(x, y, x + cell_w, y + self.cell_h,
                                      fill=fill, outline=outline, width=1)
                self.create_text(
                    center, cy, text=ch,
                    font=("Consolas", -digit_px,
                          "bold" if i < max(1, row.head) else "normal"),
                    fill=fg)

            note_x = x_of(max_len - 1) + cell_w + self._px(12)
            if row.note and show_notes and note_x < width - self._px(40):
                self.create_text(note_x, cy, text=row.note, anchor="w",
                                 font=FONT_SMALL, fill=MUTED)
            y += self.row_h

    @staticmethod
    def _cell_style(row, index):
        """返回 (填充色, 描边色, 文字色)。

        黑白设计里没有颜色可用，靠「明度 + 边框粗细 + 字重」区分三种位：
        普通位（白底细边）、符号位（浅灰底黑边）、重点位（深灰底），
        结果行反白（黑底白字），一眼就能看出那是答案。
        """
        if index in row.marks:
            return "#CFCFCF", "#6E6E6E", "#111111"
        if row.kind == "result":
            return "#111111", "#111111", "#FFFFFF"
        if index < max(1, row.head):
            return "#EBEBEB", "#111111", "#111111"
        return "#FFFFFF", "#D5D5D5", "#1A1A1A"


# ======================================================================
# 主窗口
# ======================================================================
class ComplementApp(tk.Tk):
    """补码加减法模拟器主窗口。"""

    def __init__(self):
# 高 DPI 感知：按实际缩放比例重算像素尺寸，避免文字和方格边缘发虚

        enable_dpi_awareness()
        super().__init__()

        self.scale = self._detect_scale()
        try:
            # 让磅值字号与下面按 scale 换算的像素尺寸保持同一比例
            self.tk.call("tk", "scaling", self.scale * 96.0 / 72.0)
        except tk.TclError:
            pass

        self.title("补码加减法运算模拟器 | 计算机导论综合实验")
        # 小屏幕（1366×768 一类）上不要让窗口超出屏幕
        width = min(self._px(1040), self.winfo_screenwidth() - self._px(24))
        height = min(self._px(730), self.winfo_screenheight() - self._px(80))
        self.geometry("{}x{}".format(width, height))
        self.minsize(min(self._px(980), width), min(self._px(680), height))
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

    def _build_header(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=self._px(22), pady=(self._px(14), self._px(8)))

        accent = tk.Frame(head, bg=PRIMARY, width=self._px(4),
                          height=self._px(26))
        accent.pack(side="left", pady=(self._px(4), 0))
        accent.pack_propagate(False)

        tk.Label(head, text="补码加减法运算模拟器", font=FONT_TITLE,
                 bg=BG, fg=TEXT).pack(side="left", padx=(self._px(10), 0))
        tk.Label(head, text="求补过程 · 竖式相加 · 三种溢出判断", font=FONT_SMALL,
                 bg=BG, fg=MUTED).pack(side="left", padx=(self._px(14), 0),
                                       pady=(self._px(10), 0))

    # ---------------------------------------------------------- 分段按钮
    def _segment(self, parent, text, command, width=None):
        button = tk.Button(parent, text=text, font=FONT_UI, bd=0, relief="flat",
                           padx=self._px(10), pady=self._px(5), bg=SEG,
                           fg="#3A3A3A", activebackground=SEG_HOVER,
                           activeforeground=TEXT, cursor="hand2", takefocus=0,
                           command=command)
        if width:
            button.configure(width=width)
        return button

    def _paint_segment(self, button, active):
        if active:
            button.configure(bg=PRIMARY, fg="white",
                             activebackground=PRIMARY_DARK,
                             activeforeground="white")
        else:
            button.configure(bg=SEG, fg="#3A3A3A",
                             activebackground=SEG_HOVER, activeforeground=TEXT)

    def _build_controls(self):
# 黑白高对比配色：卡片底用 CARD，主按钮 PRIMARY，分段按钮用 SEG，文字 BODY/TEXT
        card = tk.Frame(self, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1)
        card.pack(fill="x", padx=self._px(22), pady=(0, self._px(10)))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=self._px(16), pady=(self._px(13), self._px(4)))

        # 位宽：四个分段按钮
        tk.Label(row, text="位宽", font=FONT_UI, bg=CARD, fg=BODY).pack(side="left")
        self.bits_buttons = {}
        bits_wrap = tk.Frame(row, bg=CARD)
        bits_wrap.pack(side="left", padx=(self._px(8), self._px(20)))
        for bits in SUPPORTED_BITS:
            button = self._segment(bits_wrap, str(bits),
                                   lambda b=bits: self._set_bits(b), width=2)
            button.pack(side="left", padx=(0, self._px(3)))
            self.bits_buttons[bits] = button
        self._paint_bits()

        # 运算符
        tk.Label(row, text="运算", font=FONT_UI, bg=CARD, fg=BODY).pack(side="left")
        self.btn_add = self._segment(row, "A + B", lambda: self._set_op(OP_ADD))
        self.btn_add.pack(side="left", padx=(self._px(8), self._px(3)))
        self.btn_sub = self._segment(row, "A − B", lambda: self._set_op(OP_SUB))
        self.btn_sub.pack(side="left", padx=(0, self._px(20)))
        self._set_op(OP_ADD)

        # 操作数
        tk.Label(row, text="A", font=FONT_UI_BOLD, bg=CARD, fg=BODY).pack(side="left")
        self.a_var = tk.StringVar(value="-78")
        self.stepper_a = NumberStepper(row, self.a_var, self.scale)
        self.stepper_a.pack(side="left", padx=(self._px(8), self._px(14)))

        tk.Label(row, text="B", font=FONT_UI_BOLD, bg=CARD, fg=BODY).pack(side="left")
        self.b_var = tk.StringVar(value="-49")
        self.stepper_b = NumberStepper(row, self.b_var, self.scale)
        self.stepper_b.pack(side="left", padx=(self._px(8), self._px(16)))

        self.btn_run = tk.Button(row, text="开始演示  ▸", font=FONT_UI_BOLD,
                                 bd=0, relief="flat", padx=self._px(18),
                                 pady=self._px(7), bg=PRIMARY, fg="white",
                                 cursor="hand2", takefocus=0,
                                 activebackground=PRIMARY_DARK,
                                 activeforeground="white",
                                 command=lambda: self.compute(autoplay=True))
        self.btn_run.pack(side="left")
        self.btn_run.bind("<Enter>", lambda _e: self.btn_run.configure(bg=PRIMARY_DARK))
        self.btn_run.bind("<Leave>", lambda _e: self.btn_run.configure(bg=PRIMARY))

        # 一行小提示
        hint = tk.Frame(card, bg=CARD)
        hint.pack(fill="x", padx=self._px(16), pady=(0, self._px(10)))
        tk.Label(hint, text="试试：64 + 64（正溢出）　　−100 + (−50)（负溢出）　　"
                            "45 − 90（减法变加法）　　105 − 20（界内减法）",
                 font=FONT_SMALL, bg=CARD, fg=MUTED).pack(side="left")

    def _build_middle(self):
        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", expand=True, padx=self._px(22))

        # 步骤标题 + 进度点
        bar = tk.Frame(wrap, bg=BG)
        bar.pack(fill="x", pady=(0, self._px(6)))
        self.step_title = tk.Label(bar, text="", font=FONT_STEP, bg=BG, fg=TEXT)
        self.step_title.pack(side="left")
        self.dots = tk.Canvas(bar, bg=BG, height=self._px(14),
                              width=self._px(140), highlightthickness=0)
        self.dots.pack(side="right", pady=(self._px(3), 0))

        # 讲解文字
        detail_card = tk.Frame(wrap, bg=CARD, highlightbackground=BORDER,
                               highlightthickness=1)
        detail_card.pack(fill="x", pady=(0, self._px(8)))
        self.detail = tk.Text(detail_card, height=6, wrap="char", font=FONT_UI,
                              bg=CARD, fg=BODY, bd=0, relief="flat",
                              padx=self._px(16), pady=self._px(10),
                              spacing2=self._px(2), spacing3=self._px(3),
                              highlightthickness=0, insertwidth=0,
                              cursor="arrow")
        self.detail.pack(side="left", fill="both", expand=True)
        self.detail.configure(state="disabled")
        # 内容比 6 行长时，用滚轮翻看（平时不显示滚动条，界面更干净）
        self.detail.bind("<MouseWheel>",
                         lambda e: self.detail.yview_scroll(-1 * (e.delta // 120), "units"))

        # 位串画布（吃掉剩余空间，像一块黑板，内容在中间垂直居中）
        canvas_card = tk.Frame(wrap, bg=CARD, highlightbackground=BORDER,
                               highlightthickness=1)
        canvas_card.pack(fill="both", expand=True)
        self.canvas = BitCanvas(canvas_card, scale=self.scale,
                                height=self._px(238))
        self.canvas.pack(fill="both", expand=True,
                         padx=self._px(2), pady=self._px(2))

    def _build_nav(self):
        bar = tk.Frame(self, bg=BG)
        bar.pack(side="bottom", fill="x", padx=self._px(22),
                 pady=(self._px(8), self._px(6)))
        buttons = [
            ("◂ 上一步", self.prev_step, None),
            ("下一步 ▸", self.manual_next, self._px(8)),
            ("▶ 自动播放", self.toggle_play, self._px(8)),
            ("跳到结果 ⇥", self.jump_end, None),
        ]
        self.btn_prev = self.btn_next = self.btn_play = self.btn_end = None
        for text, command, gap in buttons:
            button = tk.Button(bar, text=text, font=FONT_UI, bd=0, relief="flat",
                               padx=self._px(16), pady=self._px(6), bg=CARD,
                               fg=BODY, cursor="hand2", takefocus=0,
                               highlightthickness=1, highlightbackground=BORDER,
                               disabledforeground="#B0B0B0",
                               activebackground=SOFT, activeforeground=TEXT,
                               command=command)
            button.pack(side="left", padx=(gap or 0, 0))
            hover_bind(button, CARD, SOFT)
            if text.startswith("◂"):
                self.btn_prev = button
            elif text.startswith("下一"):
                self.btn_next = button
            elif "自动播放" in text:
                self.btn_play = button
            else:
                self.btn_end = button
        tk.Label(bar, text="提示：← → 键翻页，空格自动播放", font=FONT_SMALL,
                 bg=BG, fg=MUTED).pack(side="right", pady=(self._px(5), 0))

    def _build_result_bar(self):
        self.result_bar = tk.Frame(self, bg=SOFT, highlightbackground=BORDER,
                                   highlightthickness=1)
        self.result_bar.pack(side="bottom", fill="x", padx=self._px(22),
                             pady=(0, self._px(12)))
        self.result_label = tk.Label(self.result_bar, text="", font=FONT_UI_BOLD,
                                     bg=SOFT, fg=BODY, anchor="w", justify="left")
        self.result_label.pack(side="left", padx=self._px(16), pady=self._px(10))

    # ------------------------------------------------------------ 输入
    def _bind_keys(self):
        self.bind("<Left>", lambda e: self._hotkey(self.prev_step))
        self.bind("<Right>", lambda e: self._hotkey(self.next_step))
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
            self._paint_segment(button, value == self.bits)

    def _set_op(self, op):
        self.op = op
        self._paint_segment(self.btn_add, op == OP_ADD)
        self._paint_segment(self.btn_sub, op == OP_SUB)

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
        try:
            a = int(self.a_var.get().strip())
            b = int(self.b_var.get().strip())
        except ValueError:
            messagebox.showwarning("输入有误", "A、B 必须是十进制整数。", parent=self)
            return
        try:
            solution = solve(self.bits, self.op, a, b)
        except ComplementError as exc:
            messagebox.showwarning("无法计算", str(exc), parent=self)
            return
        self.solution = solution
        self.index = 0
        self.stop_play()
        self.refresh()
        if autoplay:
            self.start_play()

    def refresh(self):
        solution = self.solution
        if solution is None:
            return
        step = solution.steps[self.index]
        self.step_title.configure(
            text="第 {} 步 · {}".format(self.index + 1, step.title))
        self._set_detail(step.detail)
        self.canvas.show(step)
        self._draw_dots()
        self.btn_prev.configure(state="normal" if self.index > 0 else "disabled")
        self.btn_next.configure(
            state="normal" if self.index < len(solution.steps) - 1 else "disabled")
        self.btn_end.configure(
            state="normal" if self.index < len(solution.steps) - 1 else "disabled")
        self._update_result()

    def _set_detail(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.see("1.0")
        # 卡片高度跟着内容走（2~6 行），短步骤就不会留一大块空白
        try:
            self.update_idletasks()
            lines = int(self.detail.count("1.0", "end-1c", "displaylines")[0])
        except (tk.TclError, TypeError, IndexError):
            lines = 6
        self.detail.configure(state="disabled",
                              height=max(2, min(6, lines or 2)))

    def _draw_dots(self):
        self.dots.delete("all")
        total = len(self.solution.steps)
        step_x = self._px(20)
        for i in range(total):
            x = self._px(8) + i * step_x
            if i == self.index:
                radius, color = self._px(5), PRIMARY
            elif i < self.index:
                radius, color = self._px(4), "#9A9A9A"
            else:
                radius, color = self._px(4), "#D5D5D5"
            cy = self._px(7)
            self.dots.create_oval(x - radius, cy - radius, x + radius, cy + radius,
                                  fill=color, outline="")
        self.dots.configure(width=self._px(16) + total * step_x)

    def _update_result(self):
        solution = self.solution
        lo, hi = value_range(solution.bits)
        if self.index < solution.reveal_from:
            self.result_bar.configure(bg=SOFT, highlightbackground=BORDER)
            self.result_label.configure(
                bg=SOFT, fg=MUTED,
                text="运算结果将在第 {} 步揭晓（也可以点“跳到结果”）".format(
                    solution.reveal_from + 1))
            return

        expr = "{} {} {}".format(
            "({})".format(solution.a) if solution.a < 0 else solution.a,
            "+" if solution.operator == OP_ADD else "−",
            "({})".format(solution.b) if solution.b < 0 else solution.b)
        grouped = group_bits(solution.sum_bits)
        hex_width = max(1, solution.bits // 4)
        head = "[{}]补 = {} (0x{}) → {} {}".format(
            expr, grouped,
            format(int(solution.sum_bits, 2), "0{}X".format(hex_width)),
            "位串对应" if solution.overflow else "真值",
            solution.wrap_value)
        if solution.overflow:
            tail = "　　⚠ {}：真实结果 {} 超出 {} ~ {}".format(
                solution.overflow_kind, solution.true_result, lo, hi)
            self.result_bar.configure(bg=DANGER_BG, highlightbackground="#111111")
            self.result_label.configure(bg=DANGER_BG, fg=DANGER, text=head + tail)
        else:
            tail = "　　✓ 未溢出（结果落在 {} ~ {} 之内）".format(lo, hi)
            self.result_bar.configure(bg=OK_BG, highlightbackground="#CFCFCF")
            self.result_label.configure(bg=OK_BG, fg=OK, text=head + tail)

    # ------------------------------------------------------------ 翻页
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
        self.btn_play.configure(text="⏸ 暂停")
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
        self._schedule_tick()

    def stop_play(self):
        self.playing = False
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        self.btn_play.configure(text="▶ 自动播放")


def main():
    app = ComplementApp()
    app.mainloop()


if __name__ == "__main__":
    main()
