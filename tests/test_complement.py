"""核心算法的单元测试。

运行方式（在项目根目录下）：
    python -m unittest discover -s tests -v

测试思路：
    * 小位宽（4 位、5 位）穷举所有组合，和大整数的真实结果逐条比对；
    * 8 位随机抽样，覆盖大量正负组合；
    * 三种溢出判断方法必须与“真实结果是否越界”完全一致。
"""

import os
import random
import sys
import unittest

# 让测试可以直接在项目根目录运行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.complement import (  # noqa: E402
    OP_ADD,
    OP_SUB,
    bits_to_value,
    column_add,
    double_sign_bits,
    fits,
    group_bits,
    increment_bits,
    invert_bits,
    negate_bits,
    ones_complement,
    overflow_by_carry,
    overflow_by_double_sign,
    overflow_by_sign,
    sign_magnitude,
    solve,
    to_twos_bits,
    value_range,
)


class TestConversion(unittest.TestCase):
    """位串与整数互相转换。"""

    def test_round_trip(self):
        for bits in (4, 5, 8, 16):
            lo, hi = value_range(bits)
            for value in range(lo, hi + 1):
                self.assertEqual(bits_to_value(to_twos_bits(value, bits)), value)

    def test_known_values(self):
        self.assertEqual(to_twos_bits(-78, 8), "10110010")
        self.assertEqual(to_twos_bits(-1, 8), "11111111")
        self.assertEqual(to_twos_bits(-128, 8), "10000000")
        self.assertEqual(to_twos_bits(127, 8), "01111111")
        self.assertEqual(to_twos_bits(0, 4), "0000")
        self.assertEqual(to_twos_bits(-8, 4), "1000")
        self.assertEqual(bits_to_value("10110010"), -78)

    def test_group_bits(self):
        self.assertEqual(group_bits("10110010"), "1011 0010")
        self.assertEqual(group_bits("010110010"), "0 1011 0010")
        self.assertEqual(group_bits("1100"), "1100")


class TestMachineCodes(unittest.TestCase):
    """原码 / 反码 / 补码 的推导。"""

    def test_positive_codes_are_identical(self):
        for bits in (4, 8):
            for value in (0, 1, 42, value_range(bits)[1]):
                if value > value_range(bits)[1] or value < 0:
                    continue
                self.assertEqual(sign_magnitude(value, bits), to_twos_bits(value, bits))
                self.assertEqual(ones_complement(value, bits), to_twos_bits(value, bits))

    def test_negative_codes(self):
        # -78 在 8 位下的原码 / 反码 / 补码
        self.assertEqual(sign_magnitude(-78, 8), "11001110")
        self.assertEqual(ones_complement(-78, 8), "10110001")
        self.assertEqual(to_twos_bits(-78, 8), "10110010")

    def test_negative_codes_follow_definition(self):
        for bits in (4, 5, 8):
            lo, hi = value_range(bits)
            for value in range(lo + 1, 0):
                sm = sign_magnitude(value, bits)
                oc = ones_complement(value, bits)
                # 原码：符号位 1，数值位 = |value|
                self.assertEqual(sm[0], "1")
                self.assertEqual(int(sm[1:], 2), -value)
                # 反码：符号位 1，数值位是原码数值位逐位取反
                self.assertEqual(oc[0], "1")
                self.assertEqual(invert_bits(sm[1:]), oc[1:])
                # 补码 = 反码 + 1
                self.assertEqual(increment_bits(oc)[0], to_twos_bits(value, bits))

    def test_minimum_value_only_in_twos_complement(self):
        for bits in (4, 8, 16):
            lo, _ = value_range(bits)
            self.assertIsNone(sign_magnitude(lo, bits))
            self.assertIsNone(ones_complement(lo, bits))
            self.assertEqual(bits_to_value(to_twos_bits(lo, bits)), lo)

    def test_negate_bits(self):
        self.assertEqual(negate_bits("00000101"), ("11111010", "11111011"))
        self.assertEqual(negate_bits("11111011"), ("00000100", "00000101"))
        for bits in (4, 8):
            lo, hi = value_range(bits)
            for value in range(lo + 1, hi + 1):   # 最小负数的相反数不可表示
                inverted, negated = negate_bits(to_twos_bits(value, bits))
                self.assertEqual(bits_to_value(inverted), -value - 1)
                self.assertEqual(bits_to_value(negated), -value)


class TestColumnAdd(unittest.TestCase):
    """竖式逐列相加。"""

    def test_basic(self):
        total, carries, carry_out = column_add("001100100", "001100100")
        self.assertEqual(total, "011001000")     # 100 + 100 = 200
        self.assertEqual(carries, "011001000")
        self.assertEqual(carry_out, 0)

    def test_carry_chain(self):
        # 01111 + 00001 = 10000，进位一路传到最高位
        total, carries, carry_out = column_add("01111", "00001")
        self.assertEqual(total, "10000")
        self.assertEqual(carries, "11110")
        self.assertEqual(carry_out, 0)
        # 11111 + 00001：最高位还要再产生一次进位，被丢弃
        total, carries, carry_out = column_add("11111", "00001")
        self.assertEqual(total, "00000")
        self.assertEqual(carry_out, 1)

    def test_carry_flags_match_math(self):
        """多补一位后：进位串第 0 位 = C_n，第 1 位 = C_(n-1)。"""
        for bits in (4, 5, 8):
            lo, hi = value_range(bits)
            mask = (1 << bits) - 1
            for a in range(lo, hi + 1):
                for b in range(lo, hi + 1):
                    a_bits = to_twos_bits(a, bits)
                    b_bits = to_twos_bits(b, bits)
                    # 不带前导进位位的 n 位相加：最左列的进位输入就是 C_(n-1)
                    _, carries_n, carry_out = column_add(a_bits, b_bits)
                    # 多补一位后，两位进位分别对应 C_n 与 C_(n-1)
                    pad_sum, pad_carries, _ = column_add("0" + a_bits, "0" + b_bits)
                    self.assertEqual(int(pad_carries[0]), carry_out)
                    self.assertEqual(int(pad_carries[1]), int(carries_n[0]))
                    self.assertEqual(int(pad_sum, 2),
                                     (a & mask) + (b & mask))


class TestSolve(unittest.TestCase):
    """完整求解流程：结果数值与溢出标志。"""

    def _check(self, bits, op, a, b):
        sol = solve(bits, op, a, b)
        expect = a + b if op == OP_ADD else a - b
        self.assertEqual(sol.true_result, expect)
        self.assertEqual(sol.wrap_value, bits_to_value(sol.sum_bits))
        self.assertEqual(sol.overflow, not fits(expect, bits))
        # 补码加法必须等价于“模 2^n 相加”
        self.assertEqual(int(sol.sum_bits, 2), expect & ((1 << bits) - 1))
        # 三种溢出判断法必须与真值判断一致
        a_bits = to_twos_bits(a, bits)
        addend_bits = to_twos_bits(sol.addend_value, bits)
        self.assertEqual(overflow_by_sign(a_bits, addend_bits, sol.sum_bits),
                         sol.overflow)
        self.assertEqual(overflow_by_carry(sol.carry_n, sol.carry_n_1), sol.overflow)
        ds_sum, _, _ = column_add(double_sign_bits(a_bits), double_sign_bits(addend_bits))
        self.assertEqual(overflow_by_double_sign(ds_sum)[0], sol.overflow)
        # 步骤数量与内容基本完整
        self.assertGreaterEqual(len(sol.steps), 5)
        for step in sol.steps:
            self.assertTrue(step.title)
            self.assertTrue(step.detail)
        return sol

    def test_exhaustive_small_widths(self):
        for bits in (4,):
            lo, hi = value_range(bits)
            for a in range(lo, hi + 1):
                for b in range(lo, hi + 1):
                    self._check(bits, OP_ADD, a, b)
                    if fits(-b, bits):        # 最小负数的相反数不可表示，跳过
                        self._check(bits, OP_SUB, a, b)

    def test_random_eight_bit(self):
        random.seed(20241202)
        for _ in range(1500):
            a = random.randint(-128, 127)
            b = random.randint(-128, 127)
            self._check(8, OP_ADD, a, b)
            if fits(-b, 8):
                self._check(8, OP_SUB, a, b)

    def test_classic_examples(self):
        sol = self._check(8, OP_ADD, -78, -49)
        self.assertEqual(sol.sum_bits, "10000001")   # -127，未溢出
        self.assertFalse(sol.overflow)

        sol = self._check(8, OP_ADD, 100, 100)
        self.assertEqual(sol.sum_bits, "11001000")   # -56，正溢出
        self.assertTrue(sol.overflow)
        self.assertEqual(sol.overflow_kind, "正溢出")

        sol = self._check(8, OP_SUB, 45, 90)         # 45 - 90 = -45
        self.assertEqual(sol.sum_bits, "11010011")
        self.assertEqual(sol.true_result, -45)

        sol = self._check(8, OP_ADD, -128, -1)
        self.assertTrue(sol.overflow)
        self.assertEqual(sol.overflow_kind, "负溢出")

        sol = self._check(4, OP_ADD, 7, 1)           # 4 位：7 + 1 = 8 -> 1000 = -8
        self.assertEqual(sol.sum_bits, "1000")
        self.assertTrue(sol.overflow)

    def test_subtraction_turns_into_addition(self):
        sol = self._check(8, OP_SUB, 30, 12)
        self.assertEqual(sol.addend_value, -12)
        titles = " ".join(s.title for s in sol.steps)
        self.assertIn("[−B]补", titles)

    def test_invalid_input(self):
        from src.core.complement import ComplementError
        with self.assertRaises(ComplementError):
            solve(8, OP_ADD, 128, 0)                  # 128 超出 8 位补码范围
        with self.assertRaises(ComplementError):
            solve(8, OP_ADD, 0, -129)
        with self.assertRaises(ComplementError):
            solve(8, "*", 1, 2)
        with self.assertRaises(ComplementError):
            solve(7, OP_ADD, 1, 2)
        with self.assertRaises(ComplementError):
            solve(8, OP_SUB, 0, -128)                 # -(-128) 无法表示


if __name__ == "__main__":
    unittest.main(verbosity=2)
