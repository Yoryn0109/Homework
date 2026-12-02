"""补码加减法运算模拟器 —— 程序入口。

运行方式（需要 Python 3.8 及以上，只用标准库，无需安装任何依赖）：

    python main.py

等价于：

    python src/ui/app.py
"""

import os
import sys

# 把项目根目录放进搜索路径，这样从任何目录运行都能找到 src 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ui.app import main  # noqa: E402

if __name__ == "__main__":
    main()
