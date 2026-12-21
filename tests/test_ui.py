"""桌面环境下检查窗口启动、步骤切换、位串布局与播放状态。"""
import unittest

try:
    import tkinter as tk
except ImportError:
    tk = None
else:
    from src.ui.app import ComplementApp


@unittest.skipIf(tk is None, "未安装 Tkinter")
class TestInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.app = ComplementApp()
        except tk.TclError as error:
            if "display" in str(error).lower():
                raise unittest.SkipTest("当前环境没有图形显示器") from error
            raise
        cls.addClassCleanup(cls.app.destroy)
        cls.app.update()

    def test_bit_rows_fit(self):
        app = self.app
        width, height = app.minsize()
        app.geometry(f"{width}x{height}")
        for bits in (4, 8, 16, 32):
            app.bits_buttons[bits].invoke()
            for operator in ("+", "-"):
                app.a_var.set(str(-(1 << (bits - 1))))
                app.b_var.set(str((1 << (bits - 1)) - 1))
                app._set_op(operator)
                for index, button in enumerate(app.steps_nav):
                    with self.subTest(bits=bits, operator=operator, step=index+1):
                        button.invoke()
                        app.update()
                        self.assertEqual(app.index, index)
                        x, y, right, bottom = app.canvas.bbox("all")
                        self.assertGreaterEqual(min(x, y), 0)
                        self.assertLessEqual(right, app.canvas.winfo_width())
                        self.assertLessEqual(bottom, app.canvas.winfo_height())

    def test_play_and_edit(self):
        app = self.app
        app._example(100, "+", 60)
        app.btn_run.invoke()
        self.assertTrue(app.playing)
        app.btn_end.invoke()
        self.assertFalse(app.playing)
        self.assertIn("正溢出", app.result_label["text"])
        app.a_var.set("1")
        self.assertIsNone(app.solution)
        self.assertFalse(app.canvas.find_all())
        app._example(45, "-", 90)
        self.assertEqual(app.solution.wrap_value, -45)
        app.update()
