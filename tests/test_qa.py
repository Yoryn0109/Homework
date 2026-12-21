"""设计文档第 4、5 章的桌面验收用例。"""
import unittest
from unittest.mock import patch

try:
    import tkinter as tk
except ImportError:
    tk = None
else:
    from src.ui.app import ComplementApp


@unittest.skipIf(tk is None, "未安装 Tkinter")
class TestAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.app = ComplementApp()
        except tk.TclError as exc:
            if "display" in str(exc).lower():
                raise unittest.SkipTest("需要图形桌面") from exc
            raise
        cls.addClassCleanup(cls.app.destroy)
        # 先让 Tk 完成排队中的排版回调，再销毁窗口。
        cls.addClassCleanup(cls.app.update_idletasks)
        cls.app.update()

    def enter(self, bits, a, op, b):
        app = self.app
        app._example(0, "+", 0)
        app.bits_buttons[bits].invoke()
        app.a_var.set(str(a))
        app.b_var.set(str(b))
        (app.btn_add if op == "+" else app.btn_sub).invoke()
        app.update()

    def test_results(self):
        for bits, a, op, b, word, value, status in [
            (4, 7, "+", 1, "1000", -8, "正溢出"),
            (8, 3, "-", 5, "11111110", -2, "未溢出"),
            (8, -1, "+", 1, "00000000", 0, "未溢出"),
            (8, 100, "+", 60, "10100000", -96, "正溢出"),
            (8, -128, "-", 1, "01111111", 127, "负溢出"),
            (16, 100, "+", 60, "0000000010100000", 160, "未溢出"),
            (32, 2147483647, "+", 1, "1" + "0"*31, -2147483648, "正溢出"),
        ]:
            with self.subTest(bits=bits, a=a, op=op, b=b):
                self.enter(bits, a, op, b)
                self.app.btn_end.invoke()
                self.assertEqual(self.app.solution.sum_bits, word)
                self.assertEqual(self.app.solution.wrap_value, value)
                self.assertIn(status, self.app.result_label["text"])
                self.assertIn(str(value), self.app.result_label["text"])

    def test_invalid_and_recovery(self):
        for a, op, b, title in [
            ("", "+", 1, "输入有误"), ("1.5", "+", 1, "输入有误"),
            ("abc", "+", 1, "输入有误"), (128, "+", 1, "无法计算"),
            (-1, "-", -128, "无法计算"),
        ]:
            with self.subTest(a=a, b=b), patch("src.ui.app.messagebox.showwarning") as warn:
                self.enter(8, a, op, b)
                warn.assert_called_once()
                self.assertEqual(warn.call_args.args[0], title)
                self.assertIsNone(self.app.solution)
                self.app.a_var.set("-1")
                self.app.b_var.set("-2")
                self.app.btn_run.invoke()
                self.assertEqual(self.app.solution.true_result, 1 if op == "-" else -3)
                self.app.stop_play()

    def test_change_width(self):
        self.enter(8, 100, "+", -100)
        self.app.bits_buttons[4].invoke()
        self.assertEqual((self.app.a_var.get(), self.app.b_var.get()), ("7", "-8"))
        self.enter(16, -1, "-", -128)
        self.assertEqual(self.app.solution.wrap_value, 127)

    def test_pause_and_restart(self):
        app = self.app
        self.enter(8, 3, "-", 5)
        app.btn_run.invoke()
        app.btn_play.invoke()
        self.assertFalse(app.playing)
        self.assertIsNone(app._after_id)
        app.btn_next.invoke()
        self.assertEqual(app.index, 1)
        app.btn_prev.invoke()
        self.assertEqual(app.index, 0)
        app.btn_end.invoke()
        self.assertEqual(app.index, 5)
        app.btn_run.invoke()
        self.assertEqual(app.index, 0)
        self.assertTrue(app.playing)
        app.stop_play()
