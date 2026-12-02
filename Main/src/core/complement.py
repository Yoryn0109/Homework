"""补码加减法核心算法模块（纯计算，不含任何界面代码）。

本模块负责三件事：
    1. 十进制整数与定长补码位串之间的互相转换；
    2. 原码 / 反码 / 补码 三种机器数的推导，也就是“求补过程”；
    3. 补码加法、减法的竖式逐列运算，以及三种溢出判断方法
       （符号位法、双符号位法、进位异或法）。

界面层（src/ui/app.py）只负责把这里产出的 Step 对象画成图形，
所以算法完全可以脱离界面单独测试（见 tests/test_complement.py）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

# 允许使用的位宽：4 位方便手算讲解，8 位最常用，16/32 位用来做对比演示。
SUPPORTED_BITS: Tuple[int, ...] = (4, 8, 16, 32)

OP_ADD = "+"
OP_SUB = "-"


class ComplementError(ValueError):
    """输入不合法（越界、无法求补等），界面层捕获后提示用户。"""


# ======================================================================
# 一、位串与整数之间的转换
# ======================================================================
def value_range(bits: int) -> Tuple[int, int]:
    """返回 bits 位补码能表示的整数区间 [lo, hi]。"""
    if bits < 2:
        raise ComplementError("位宽至少为 2 位")
    return -(1 << (bits - 1)), (1 << (bits - 1)) - 1


def fits(value: int, bits: int) -> bool:
    """判断整数能否用 bits 位补码精确表示。"""
    lo, hi = value_range(bits)
    return lo <= value <= hi


def to_twos_bits(value: int, bits: int) -> str:
    """把整数写成 bits 位补码位串。

    超出范围时按模 2**bits 截断，这是硬件真实的“回绕”行为。
    """
    return format(value & ((1 << bits) - 1), "0{}b".format(bits))


def bits_to_value(bits_str: str) -> int:
    """把补码位串还原成有符号十进制整数（最高位按负权计算）。"""
    value = int(bits_str, 2)
    if bits_str.startswith("1"):
        value -= 1 << len(bits_str)
    return value


def group_bits(bits_str: str, size: int = 4) -> str:
    """按 size 位分组，便于阅读；分组从右往左对齐。

    例：'10110010' -> '1011 0010'，'010110010' -> '0 1011 0010'
    """
    if size <= 0:
        return bits_str
    parts: List[str] = []
    end = len(bits_str)
    while end > 0:
        start = max(0, end - size)
        parts.append(bits_str[start:end])
        end = start
    return " ".join(reversed(parts))


# ======================================================================
# 二、三种机器数（原码 / 反码 / 补码）
# ======================================================================
def sign_magnitude(value: int, bits: int) -> Optional[str]:
    """求原码：符号位 + 数值位绝对值。

    原码的表示范围比补码少一个数：无法表示最小负数 -2^(bits-1)，
    这种情况返回 None，由调用方解释原因。
    """
    if not fits(value, bits):
        raise ComplementError("{} 超出 {} 位补码的表示范围".format(value, bits))
    if value >= 0:
        return "0" + format(value, "0{}b".format(bits - 1))
    magnitude = -value
    if magnitude >> (bits - 1):          # 数值位放不下
        return None
    return "1" + format(magnitude, "0{}b".format(bits - 1))


def ones_complement(value: int, bits: int) -> Optional[str]:
    """求反码：负数把原码的数值位逐位取反，符号位保持 1。"""
    if not fits(value, bits):
        raise ComplementError("{} 超出 {} 位补码的表示范围".format(value, bits))
    if value >= 0:
        return "0" + format(value, "0{}b".format(bits - 1))
    magnitude = -value
    if magnitude >> (bits - 1):
        return None
    flipped = (~magnitude) & ((1 << (bits - 1)) - 1)
    return "1" + format(flipped, "0{}b".format(bits - 1))


def invert_bits(bits_str: str) -> str:
    """逐位取反（0→1，1→0），符号位也一起取反。"""
    return "".join("1" if ch == "0" else "0" for ch in bits_str)


def increment_bits(bits_str: str) -> Tuple[str, bool]:
    """末位加 1，返回 (结果位串, 是否产生最高位进位)。"""
    width = len(bits_str)
    value = int(bits_str, 2) + 1
    carried = bool(value >> width)       # 进位溢出最高位，会被丢弃
    return format(value & ((1 << width) - 1), "0{}b".format(width)), carried


def negate_bits(bits_str: str) -> Tuple[str, str]:
    """求补码的相反数：逐位取反后末位加 1。

    返回 (取反结果, 取反加一结果)。这是“减法变加法”的关键一步。
    """
    inverted = invert_bits(bits_str)
    incremented, _ = increment_bits(inverted)
    return inverted, incremented


# ======================================================================
# 三、竖式逐列相加与溢出判断
# ======================================================================
def column_add(a_bits: str, b_bits: str) -> Tuple[str, str, int]:
    """对两个等长位串做竖式逐列相加。

    返回 (和串, 进位串, 最高位进位)。
    进位串与输入等长，第 j 个字符表示“加进第 j 列（从左数）”的进位；
    最左列本身只可能是进位产生的 1，所以最左列的“和”数字
    恰好等于最高位的进位输出。
    """
    if len(a_bits) != len(b_bits):
        raise ComplementError("两个加数位串长度必须相同")
    width = len(a_bits)
    carry_in = ["0"] * width
    result = ["0"] * width
    carry = 0
    for j in range(width - 1, -1, -1):   # 从最低位往最高位算
        carry_in[j] = str(carry)
        column = int(a_bits[j]) + int(b_bits[j]) + carry
        result[j] = str(column % 2)
        carry = column // 2
    return "".join(result), "".join(carry_in), carry


def double_sign_bits(bits_str: str) -> str:
    """把补码的符号位复制一位，得到“变形补码”（双符号位）。"""
    return bits_str[0] + bits_str


def overflow_by_sign(a_bits: str, b_bits: str, sum_bits: str) -> bool:
    """符号位法：两数同号、而和的符号位与它们不同 -> 溢出。"""
    return a_bits[0] == b_bits[0] and sum_bits[0] != a_bits[0]


def overflow_by_double_sign(sum_bits: str) -> Tuple[bool, str]:
    """双符号位法：00 正确的正数，11 正确的负数，01 正溢出，10 负溢出。"""
    head = sum_bits[:2]
    if head == "00":
        return False, "双符号位是 00，表示结果是正确的正数"
    if head == "11":
        return False, "双符号位是 11，表示结果是正确的负数"
    if head == "01":
        return True, "双符号位是 01，发生了正溢出"
    return True, "双符号位是 10，发生了负溢出"


def overflow_by_carry(carry_n: str, carry_n_1: str) -> bool:
    """进位异或法：最高位进位 C_n 与次高位进位 C_(n-1) 不同 -> 溢出。"""
    return carry_n != carry_n_1


# ======================================================================
# 四、演示用的数据结构
# ======================================================================
@dataclass
class BitRow:
    """界面里的一行“位串”。

    label : 行首说明文字
    bits  : 位串本身（为空表示这一行是分隔线）
    note  : 行尾灰色注释
    kind  : operand 普通 / carry 进位 / result 结果 / line 分隔线
    head  : 最左边几列按“符号位”配色
    marks : 需要重点高亮的列号（从 0 起，从左往右）
    """

    label: str
    bits: str
    note: str = ""
    kind: str = "operand"
    head: int = 1
    marks: Tuple[int, ...] = ()


@dataclass
class Step:
    """一个演示步骤。"""

    title: str
    detail: str
    rows: List[BitRow] = field(default_factory=list)


@dataclass
class Solution:
    """一次运算的完整结果，既给界面用，也方便测试。"""

    bits: int
    operator: str
    a: int
    b: int
    addend_value: int          # 真正的加数（减法时是 -B）
    true_result: int           # 数学上的精确结果
    sum_bits: str              # 机器里保存的补码和
    wrap_value: int            # 补码和换算回的有符号值
    overflow: bool
    overflow_kind: str         # "正溢出" / "负溢出" / ""
    carry_n: str               # 最高位进位 C_n
    carry_n_1: str             # 次高位进位 C_(n-1)
    reveal_from: int           # 从第几步开始可以公布结果
    steps: List[Step] = field(default_factory=list)


# ======================================================================
# 五、求解：把一个算式拆成一步步的黑板讲解
# ======================================================================
def _signed_text(value: int) -> str:
    """负数加括号，便于阅读：-5 -> (-5)。"""
    return "({})".format(value) if value < 0 else str(value)


def _complement_rows(value: int, bits: int, name: str) -> Tuple[List[BitRow], str]:
    """生成“求 [X]补”这一步的行与讲解文字。"""
    two = to_twos_bits(value, bits)
    sm = sign_magnitude(value, bits)
    oc = ones_complement(value, bits)

    if value >= 0:
        rows = [
            BitRow("[{}]原码 = 反码 = 补码".format(name), two,
                   "{} = {} 是正数".format(name, value), head=2),
        ]
        detail = (
            "{} = {} 是正数，符号位写 0，数值位就是它的二进制。\n"
            "正数的原码、反码、补码完全相同，所以这一步一步到位，不需要任何变换。"
        ).format(name, value)
        return rows, detail

    if sm is None or oc is None:
        rows = [
            BitRow("[{}]补码".format(name), two,
                   "{} = {}，补码独有的最小值".format(name, value), head=2),
        ]
        detail = (
            "{} = {} 是 {} 位补码能表示的最小负数。\n"
            "它的绝对值 {} 已经占满了 {} 个数值位，原码和反码都写不出来"
            "（原码只能用 1 000…0 表示 -0，会丢掉这个数），"
            "只有补码能表示它——这正是补码比原码、反码多表示一个数的原因。"
        ).format(name, value, bits, -value, bits - 1)
        return rows, detail

    rows = [
        BitRow("[{}]原码".format(name), sm,
               "符号位 1，数值位是 |{}| = {}".format(value, -value)),
        BitRow("[{}]反码".format(name), oc,
               "符号位不变，数值位逐位取反", marks=tuple(range(1, bits))),
        BitRow("[{}]补码".format(name), two, "反码末位加 1"),
    ]
    detail = (
        "{} = {} 是负数，求补分三步：\n"
        "① 写原码：符号位写 1 表示负数，数值位写 |{}| = {} 的二进制；\n"
        "② 求反码：符号位保持 1 不动，数值位逐位取反（0→1，1→0）；\n"
        "③ 求补码：反码的末位加 1（若末位是 1 就向前进位）。\n"
        "熟练后的捷径：从右往左找到第一个 1，这个 1 和它右边的 0 照抄，"
        "左边（含符号位）全部取反，结果一样。"
    ).format(name, value, value, -value)
    return rows, detail


def solve(bits: int, operator: str, a: int, b: int) -> Solution:
    """计算 a ± b 的补码运算全过程，返回可直接播放的步骤列表。"""
    if bits not in SUPPORTED_BITS:
        raise ComplementError("暂不支持 {} 位，请选择 {}".format(bits, SUPPORTED_BITS))
    if operator not in (OP_ADD, OP_SUB):
        raise ComplementError("运算符只能是 '+' 或 '-'")
    lo, hi = value_range(bits)
    for name, value in (("A", a), ("B", b)):
        if not fits(value, bits):
            raise ComplementError(
                "{} = {} 超出 {} 位补码的表示范围 {} ~ {}".format(
                    name, value, bits, lo, hi))

    a_bits = to_twos_bits(a, bits)
    b_bits = to_twos_bits(b, bits)

    # 减法：A - B = A + (-B)，先把 B 变成相反数
    if operator == OP_ADD:
        addend_value = b
        true_result = a + b
    else:
        addend_value = -b
        true_result = a - b
        if not fits(addend_value, bits):
            # B 恰好是最小负数时，-B 超出表示范围，[-B]补 不存在
            raise ComplementError(
                "B = {} 时 −B = {} 超出 {} 位补码范围，求不出 [−B]补。\n"
                "请换一个 B，或改成 {} 位再试。".format(b, addend_value, bits, bits * 2))

    addend_bits = to_twos_bits(addend_value, bits)
    sum_bits = to_twos_bits(true_result, bits)
    wrap_value = bits_to_value(sum_bits)
    overflow = not fits(true_result, bits)
    if overflow:
        overflow_kind = "正溢出" if true_result > hi else "负溢出"
    else:
        overflow_kind = ""

    steps: List[Step] = []
    expr = "{} {} {}".format(_signed_text(a), "+" if operator == OP_ADD else "−",
                             _signed_text(b))

    # ---------------- 第 1 步：把操作数写成定长补码
    steps.append(Step(
        title="把操作数写成定长补码",
        detail=(
            "{bits} 位补码一共能表示 2^{bits} = {total} 个整数，范围是 {lo} ~ {hi}。\n"
            "计算机内部的有符号整数一律用补码保存，所以先把 A、B 各自写成 {bits} 位补码。"
            "注意：补码的符号位和数值位一起参加运算，运算时不做任何特殊处理。"
        ).format(bits=bits, total=1 << bits, lo=lo, hi=hi),
        rows=[
            BitRow("[A]补", a_bits, "A = {}".format(a), head=2),
            BitRow("[B]补", b_bits, "B = {}".format(b), head=2),
        ],
    ))

    # ---------------- 第 2 步：求 [A]补
    rows_a, detail_a = _complement_rows(a, bits, "A")
    steps.append(Step(title="求 [A]补（求补过程）", detail=detail_a, rows=rows_a))

    # ---------------- 第 3 步：求 [B]补 / 求 [-B]补
    if operator == OP_ADD:
        rows_b, detail_b = _complement_rows(b, bits, "B")
        steps.append(Step(title="求 [B]补（求补过程）", detail=detail_b, rows=rows_b))
    else:
        inverted, negated = negate_bits(b_bits)
        rows_b = [
            BitRow("[B]补", b_bits, "B = {}".format(b), head=2),
            BitRow("全部位取反", inverted, "连符号位一起取反",
                   marks=tuple(range(bits))),
            BitRow("[−B]补", negated, "取反后再末位加 1", head=2),
        ]
        detail_b = (
            "补码的减法公式：[A−B]补 = [A]补 + [−B]补。\n"
            "求 [−B]补 不必重新从原码做起：把 [B]补 连同符号位一起逐位取反，"
            "再在末位加 1，就得到 [−B]补。\n"
            "这一步是“减法变加法”的关键——硬件里只有加法器，减法靠它实现。"
        )
        steps.append(Step(title="求 [−B]补（减法变加法）", detail=detail_b, rows=rows_b))

    # ---------------- 第 4 步：列竖式相加
    # 多加一位“进位位”，这样最高位的进位也有地方显示（标准竖式写法）。
    width = bits + 1
    pad_a = "0" + a_bits
    pad_b = "0" + addend_bits
    total, carries, _ = column_add(pad_a, pad_b)
    # 进位串下标 0 = 最高位进位 C_n，下标 1 = 次高位进位 C_(n-1)
    carry_n, carry_n_1 = carries[0], carries[1]

    steps.append(Step(
        title="列竖式：两个补码直接相加",
        detail=(
            "补码运算规则：[A+B]补 = [A]补 + [B]补，[A−B]补 = [A]补 + [−B]补。\n"
            "两个补码把符号位也当成数位，从低位向高位逐位相加、逢二进一，"
            "最高位产生的进位如果超出 {bits} 位就自动丢弃（等价于对 2^{bits} 取模）。\n"
            "正因为“进位自动丢掉”，补码才能用一个加法器同时处理正数和负数。"
        ).format(bits=bits),
        rows=[
            BitRow("进位", carries, "上标 1 表示这一列有进位进来", kind="carry"),
            BitRow("[A]补", pad_a, "A = {}".format(a), head=2),
            BitRow("+ [{}]补".format("B" if operator == OP_ADD else "−B"), pad_b,
                   "加数 = {}".format(addend_value), head=2),
            BitRow("", "", kind="line"),
            BitRow("和", total, "低 {} 位就是机器里保存的结果".format(bits),
                   kind="result", head=2),
        ],
    ))

    # ---------------- 第 5 步：三种溢出判断
    ds_a = double_sign_bits(a_bits)
    ds_b = double_sign_bits(addend_bits)
    ds_sum, ds_carry, _ = column_add(ds_a, ds_b)
    ds_overflow, ds_text = overflow_by_double_sign(ds_sum)

    same_sign = a_bits[0] == addend_bits[0]
    rule_overflow = overflow_by_sign(a_bits, addend_bits, sum_bits)
    carry_overflow = overflow_by_carry(carry_n, carry_n_1)

    def _judge(flag: bool) -> str:
        return "溢出" if flag else "未溢出"

    steps.append(Step(
        title="判断溢出：三种方法互相验证",
        detail=(
            "溢出是指运算结果的真实值超出了 {bits} 位补码能表示的范围（{lo} ~ {hi}）。\n"
            "发生溢出时，和的位串看起来完全“合法”，光看结果发现不了，必须用标志位单独判断。\n"
            "① 符号位法：两个操作数同号、而和的符号位与它们不同，就溢出。"
            "本题 A 与加数{same}，和的符号位是 {sum_sign}，判为{judge_rule}。\n"
            "② 双符号位法：把符号位复制成 2 位（变形补码）再相加，"
            "00 表示正确的正数，11 表示正确的负数，01 正溢出，10 负溢出。"
            "本题{ds_text}。\n"
            "③ 进位异或法：最高位进位 C_n = {cn}，次高位进位 C_(n−1) = {cn1}，"
            "两者异或为 {xor}，判为{judge_carry}。\n"
            "三种方法结论一致：{conclusion}。"
        ).format(bits=bits, lo=lo, hi=hi,
                 same="同号" if same_sign else "异号",
                 sum_sign=sum_bits[0], judge_rule=_judge(rule_overflow),
                 ds_text=ds_text,
                 cn=carry_n, cn1=carry_n_1,
                 xor=int(carry_overflow), judge_carry=_judge(carry_overflow),
                 conclusion="发生了" + overflow_kind if overflow else "结果没有溢出"),
        rows=[
            BitRow("进位", ds_carry, "重点看最高两位进位", kind="carry", marks=(0, 1)),
            BitRow("[A]补（双符号位）", ds_a, "符号位写两遍", head=2),
            BitRow("+ 加数（双符号位）", ds_b, "符号位写两遍", head=2),
            BitRow("", "", kind="line"),
            BitRow("双符号位之和", ds_sum, ds_text, kind="result", head=2,
                   marks=(0, 1)),
        ],
    ))
    reveal_from = len(steps) - 1

    # ---------------- 第 6 步：结果还原成真值
    hex_digits = max(1, bits // 4)
    if bits <= 8:
        # 按权展开：最高位是负权 -2^(n-1)，其余位是正权
        terms: List[str] = []
        for i, ch in enumerate(sum_bits):
            weight = 1 << (bits - 1 - i)
            if i == 0:
                if ch == "1":
                    terms.append("−{}".format(weight))
            elif ch == "1":
                terms.append("+{}".format(weight))
        if not terms:
            weight_line = "① 按权展开：{} 每一位都是 0，值就是 0；\n".format(
                group_bits(sum_bits))
        elif len(terms) == 1:
            weight_line = "① 按权展开：{} 只有 {} 这一位是 1，值就是 {}；\n".format(
                group_bits(sum_bits), terms[0].lstrip("+"), wrap_value)
        else:
            weight_line = "① 按权展开（最高位是负权）：{} = {} = {}；\n".format(
                group_bits(sum_bits), " ".join(terms), wrap_value)
    else:
        weight_line = ("① 按权展开：最高位取负权 −2^{}，其余位取正权，"
                       "合计得到 {}；\n".format(bits - 1, wrap_value))

    if overflow:
        tail = (
            "真实结果 {} 超出了 {} ~ {}，发生{}。寄存器只能保留低 {} 位，"
            "于是存进来的是 {}，这就是溢出最直观的表现：数据“回绕”到了范围的另一端。"
        ).format(true_result, lo, hi, overflow_kind, bits, wrap_value)
    else:
        tail = (
            "真实结果 {} 落在 {} ~ {} 之内，没有溢出，所以 {} 就是正确结果。"
        ).format(true_result, lo, hi, wrap_value)

    steps.append(Step(
        title="读出结果：把补码还原成真值",
        detail=(
            "结果补码 = {grouped}（二进制）= 0x{hexs}（十六进制）。\n"
            "{weight_line}"
            "② 或者走“补码 → 原码”：结果符号位是 {sign}，{sign_desc}。\n"
            "{tail}"
        ).format(grouped=group_bits(sum_bits), hexs=format(int(sum_bits, 2),
                                                           "0{}X".format(hex_digits)),
                 weight_line=weight_line, sign=sum_bits[0],
                 sign_desc=("正数，直接读数值位就是真值" if sum_bits[0] == "0"
                            else "负数，需整体取反加一还原成原码再读绝对值"),
                 tail=tail),
        rows=[
            BitRow("[{}]补（结果）".format(expr), sum_bits,
                   "机器里保存的 {} 位结果".format(bits), kind="result", head=2),
        ],
    ))

    return Solution(
        bits=bits, operator=operator, a=a, b=b,
        addend_value=addend_value, true_result=true_result,
        sum_bits=sum_bits, wrap_value=wrap_value,
        overflow=overflow, overflow_kind=overflow_kind,
        carry_n=carry_n, carry_n_1=carry_n_1,
        reveal_from=reveal_from, steps=steps,
    )
