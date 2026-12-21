# 补码加减法运算模拟器

> 计算机导论综合实验 · 选题：**补码加减法运算模拟器**（重点展示「求补过程」与「溢出判断」）

输入两个十进制整数，选择位宽和加减法，程序会逐步展示求补、竖式进位、溢出判断和结果还原。

[需求与设计文档](Project_Requirements_and_Design.md) · [验收用例](Project_Requirements_and_Design.md#验收用例) · [团队分工](#团队分工)

## 快速开始

准备 Python 3.8 或更高版本和带图形桌面的运行环境。程序使用标准库 Tkinter，无需通过 pip 安装第三方包。运行 `python -m tkinter`，如果弹出测试窗口，关闭它后即可继续。macOS 或 Linux 上若使用 `python3`，请相应替换下文的 `python`。

使用 Git 下载项目时，在终端依次执行以下命令。

```bash
git clone https://github.com/Yoryn0109/Homework.git
cd Homework
python main.py
```

也可以[下载主分支 ZIP](https://github.com/Yoryn0109/Homework/archive/refs/heads/main.zip) 并解压。已有项目文件时，在包含 `main.py` 的目录执行 `python main.py` 即可。Windows 用户也可以双击 `run.bat`。

### 第一次演示

1. 点击窗口右上角的「正溢出」示例，程序会载入 8 位加法 100 + 60。点击「开始演示」或直接选择步骤。
2. 在第 4 步观察竖式。两个正数相加得到 `1010 0000`，符号位变成了 1。
3. 在第 5 步核对三种方法是否都判定溢出。第 6 步对照数学结果 **160** 和 8 位有符号读数 **−96**。
4. 切换到 **16 位**，用相同输入再演示一次。此时结果为 160，未溢出。

## 界面预览

![求补过程](docs/screenshot-1-complement.png)

![竖式相加](docs/screenshot-2-vertical.png)

![溢出判断](docs/screenshot-3-overflow.png)

![结果与溢出提示](docs/screenshot-4-result.png)

## 六个演示步骤

| 步骤 | 内容 | 想讲清楚的点 |
| --- | --- | --- |
| 1 | 把操作数写成定长补码 | 位数、表示范围、符号位也是数位 |
| 2 | 求 `[A]补` | 原码 → 反码（数值位取反）→ 补码（末位加一），并给出「找第一个 1」的捷径 |
| 3 | 求 `[B]补` / 求 `[−B]补` | 减法如何变成加法：整位取反再加一 |
| 4 | 列竖式相加 | 符号位一起算、逢二进一、最高位进位自动丢弃（对 2^n 取模） |
| 5 | 判断溢出 | 符号位法 / 双符号位法 / 进位异或法，三种方法互相印证 |
| 6 | 读出结果 | 按权展开（最高位是负权）、补码还原成原码、十六进制 |

## 三种溢出判断

| 方法 | 判据 | 界面上的表现 |
| --- | --- | --- |
| 符号位法 | 两个加数同号，而和的符号位与它们不同 | 高亮三个符号位 |
| 双符号位法 | 符号位复制成 2 位再相加：`00`/`11` 正常，`01` 正溢出，`10` 负溢出 | 单独一屏画出变形补码 |
| 进位异或法 | 最高位进位 `C_n` 与次高位进位 `C_(n-1)` 不同 | 进位行上圈出这两个进位 |

## 功能

- **逐位可视化**：蓝色标出符号位，橙色突出需要观察的位和进位，绿色表示结果行。底栏用文字区分正常结果和溢出
- **一键演示**：点「开始演示」重新计算并自动从第 1 步播到第 6 步（每步停 1.8 秒，可随时暂停）
- **分步讲解**：点击步骤名称可直接跳转，也支持 `←` `→` 方向键和空格
- **高分屏清晰**：已声明 DPI 感知并按系统缩放比例重算尺寸，150% 缩放下也不会被系统拉伸发虚
- **位宽与运算**：位宽 4 / 8 / 16 / 32 位，加法或减法，操作数须在所选位宽的表示范围内，减数限制见下文
- **边界情况有说法**：最小负数 `-2^(n-1)` 为什么只能用补码表示；`B = -2^(n-1)` 时 `[−B]补` 不存在

## 项目结构

```
.
├── main.py                      # 程序入口
├── run.bat                      # Windows 双击启动（自动找 Python）
├── src/
│   ├── core/
│   │   └── complement.py        # 核心算法：转换、求补、竖式、溢出判断（纯计算，无界面）
│   └── ui/
│       └── app.py               # Tkinter 界面：输入区、讲解区、位串画布、结果条
├── tests/
│   └── test_complement.py       # 单元测试：4 位穷举 + 1500 组随机 8 位验证
├── docs/                        # README 用的截图
├── Project_Requirements_and_Design.md  # 需求、设计与验收用例
├── README.md                    # 本文件（仓库首页）
├── LICENSE                      # MIT 协议
└── .gitignore / .gitattributes
```

界面层只负责「画」，所有算术都在 `src/core/complement.py` 里，
因此算法可以脱离界面单独测试，也方便换成 Pygame / Web 另一种界面。

## 运行测试

```bash
python -m unittest discover -s tests -v
```

测试覆盖：位串与整数互转、原码/反码/补码的定义一致性、竖式进位链、
以及「三种溢出判断法」与「真实结果是否越界」在整个 4 位空间上的完全一致。

## 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| 启动时提示缺少 tkinter | Windows 可在 Python 安装程序中启用 Tcl/Tk，Linux 可安装发行版提供的 Python Tk 包，再用 `python -m tkinter` 验证 |
| 输入 `python` 后弹出 Microsoft Store | 先尝试 `py -3 main.py`。若未安装 Python，请从 [Python 官网](https://www.python.org/downloads/) 安装，并启用 PATH 选项后重新打开终端。 |
| 双击 `run.bat` 后窗口关闭 | 在项目目录打开终端，执行 `python main.py` 查看错误信息。 |
| 高分辨率屏幕上文字发虚 | 程序已声明 DPI 感知，会按系统缩放比例绘制；若仍发虚，检查是否为显卡缩放或远程桌面 |
| 4 位/8 位下输入的数值被自动改掉 | 缩小位宽时，超出范围的数会调整到最近的边界。换回较大位宽后需重新输入原值 |

## 已知边界

- 减法模式下 `B` 取最小负数时（如 8 位的 `-128`），`−B = 128` 超出范围，
  `[−B]补` 不存在，程序会提示换一个 B 或加宽位数——这是补码表示范围的真实限制。
- 32 位时格子会自动缩小，行尾注释会隐藏，以保证不超出窗口。

## 团队分工

各阶段的交付内容见[分工与计划](Project_Requirements_and_Design.md#六分工与计划)。[Git 冲突处理记录](Project_Requirements_and_Design.md#git-冲突处理记录)包含窗口标题的 [VS Code 冲突截图](docs/git-title-conflict.jpg)、[PR #18](https://github.com/Yoryn0109/Homework/pull/18) 的合并与复测结果，以及四张界面截图的恢复过程。

| 成员 | 工作分支 | 负责内容 |
| --- | --- | --- |
| 袁一 | `feature/core`、`main` | 主持算法与界面开发，复核边界测试，核对第 6 章并准备课堂演示、Git 协作讲解与 AI 调试心得。核实教师意见，审查 PR，整理冲突解决记录，复测并提交作业。 |
| 范奥松 | `feature/ui-polish`、`feature/ui` | 检查不同位宽下的界面布局和截图，整理演示素材。 |
| 马炜程 | `docs/requirements` | 汇总需求与设计文档，维护 README 的运行指南、常见问题和图片链接。 |
| 董珏宏 | `feature/qa` | 对照设计文档第 4 章验收功能与边界行为，记录问题及修复过程，整理 `AI_Prompts_Log.md`。 |
| 刘德昭 | `feature/test-core` | 核心算法注释修订，涵盖逐位取反和加一操作。 |
| 周志韬 | `docs/demo` | README 快速开始指南中的仓库克隆与程序启动命令。 |

各成员沿用已有工作分支，新分支从最新的 `main` 创建。修改后向 `main` 发起 PR，由袁一审查合并。

### 历史贡献与提交记录

| 成员 | 分支 | 贡献内容 |
| --- | --- | --- |
| 袁一 | `main` | 实现补码算法与桌面界面，修复[开始演示按钮](https://github.com/Yoryn0109/Homework/commit/f5f81f9)，更新[界面配色、截图和启动脚本](https://github.com/Yoryn0109/Homework/commit/8d5a37a)。 |
| 刘德昭 | `feature/test-core` | 修订核心模块中逐位取反和加一操作的中文注释，见 [PR #7](https://github.com/Yoryn0109/Homework/pull/7)。 |
| 周志韬 | `docs/demo` | 补充 README 中克隆仓库、进入项目目录和启动程序的命令，见 [PR #6](https://github.com/Yoryn0109/Homework/pull/6)。 |
| 范奥松 | `feature/ui` | 补充界面分块与绘制坐标说明，见 [PR #9](https://github.com/Yoryn0109/Homework/pull/9)。 |
| 马炜程 | `docs/requirements` | 汇总需求与设计文档，补充安装、运行和常见问题说明，见 [PR #10](https://github.com/Yoryn0109/Homework/pull/10)。 |
| 范奥松 | `feature/ui-polish` | 优化界面并补充界面测试与截图，见 [PR #16](https://github.com/Yoryn0109/Homework/pull/16)。 |
| 董珏宏 | `feature/qa` | 提交 [AI 编程日志](AI_Prompts_Log.md)、[验收报告](docs/QA_Report.md)、实拍截图和验收测试，见 [PR #17](https://github.com/Yoryn0109/Homework/pull/17)。 |
| 袁一、范奥松 | `main`、`feature/ui-polish` | 分别修改窗口标题，范奥松在功能分支解决冲突，袁一通过 [PR #18](https://github.com/Yoryn0109/Homework/pull/18) 合并到主分支。 |

[查看分支](https://github.com/Yoryn0109/Homework/branches) · [查看全部 PR](https://github.com/Yoryn0109/Homework/pulls?q=is%3Apr) · [查看主分支提交历史](https://github.com/Yoryn0109/Homework/commits/main/)

## 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎参考与改进。
