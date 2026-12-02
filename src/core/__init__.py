"""核心计算模块：补码转换、求补过程、竖式运算与溢出判断。

本包不依赖任何界面库，可以单独运行与测试。
"""

from .complement import (  # noqa: F401
    OP_ADD,
    OP_SUB,
    SUPPORTED_BITS,
    BitRow,
    ComplementError,
    Solution,
    Step,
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
