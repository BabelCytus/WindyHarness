# WindyHarness 0.3.0-beta.2 · 公开预发布版

[从这里开始](00-START.html) · [接入 Codex](docs/first-project.zh-CN.md) · [新功能实操](docs/workbench.zh-CN.md) · [English](README.md) · [反馈](FEEDBACK.md)

用同一个项目目录记住问题、证据、走过的弯路和下一步。另开对话时可以找回进度，原件变动后可以找到需要重做的推断。默认只在本机工作。

**第一次试用**　[下载中文体验包](https://github.com/BabelCytus/WindyHarness/releases/download/v0.3.0-beta.2/WindyHarness-0.3.0-beta.2-Trial.zip) · [单看 20 页教程](https://github.com/BabelCytus/WindyHarness/releases/download/v0.3.0-beta.2/WindyHarness-0.3.0-beta.2-zh-CN.pdf) · [全部文件和校验值](https://github.com/BabelCytus/WindyHarness/releases/tag/v0.3.0-beta.2)

解压体验包，打开 `WH-Trial/00-先读我.html`。即使没装 Python，也能用浏览器查看虚构的夜花园工作台和报告。想自己操作时，再解压里面的 **WindyHarness-0.3.0-beta.2.zip**，也可[直接下载这个程序包](https://github.com/BabelCytus/WindyHarness/releases/download/v0.3.0-beta.2/WindyHarness-0.3.0-beta.2.zip)。GitHub 自动生成的 Source code 压缩包不含 wheel。

## 0.3 能帮你做什么

- **对话换了，继续上次的任务。** 记录初判、反例、失败尝试和检查点，用 `handoff` 找回下一步。
- **原始文件改了，查哪些结论受影响。** 用 `impact` 追踪已登记的依赖，用 `audit` 核对证据。
- **查看进度和用量。** 在离线工作台切换任务、证据和用量，按需导出中文报告。默认不读会话日志。
- **按需分工。** 默认单人执行，可演练双席审查。真实第二模型需要另配兼容的 Linux 隔离环境、适配器和逐次许可。

请用本机短路径，避开共享盘、同步盘和链接。升级前保留旧版和项目备份。随附的 Python wheel 版本写作 `0.3.0b2`。基础功能只需 Python 3.11 或更高版本，无需登录、额外服务或管理员权限。

## 一分钟看结果

在含 `wh.py` 的文件夹打开终端。Windows 找不到 `py` 时，先用 `python --version` 检查版本，再用 `python` 替换 `py -3`。

| 目的 | Windows PowerShell | macOS、Linux 终端 |
|---|---|---|
| 检查环境 | `py -3 -IB wh.py doctor` | `python3 -IB wh.py doctor` |
| 试用图形工作台 | `py -3 -IB wh.py demo --board` | `python3 -IB wh.py demo --board` |
| 另建双席回放 | `py -3 -IB wh.py demo twin --duet --board` | `python3 -IB wh.py demo twin --duet --board` |

在夜花园的四块样地里，第 4 行 ivy 的 11 lx 超出上限 3 lx。moss 的 8 lx 恰好合格。第一次练习会创建 `night-garden` 并打开离线快照，应看到 1 个已结任务、1 个反例和模拟的 350 Token。如果浏览器没有弹出，打开终端打印的 HTML 路径。换一个新目录名可重试，例 `demo garden-2 --board`。

第二次练习在 `twin` 中多建一个模拟审查任务。切换到工程审查，检查 2 次回放、2 份回执、1 份模拟报告。没有真实 Token 读数，不使用账户。可以运行 `demo twin-2 --duet --json` 在无浏览器环境演练。

## 一句话启动 Codex 练习

在解压目录运行 Windows 的 `py -3 -IB connect.py demo` 或 macOS / Linux 的 `python3 -IB connect.py demo`。打开输出中的本地 **WH-Lab** 项目，在 Codex 输入框发送以下一句话。若使用桌面技能选择器，用 `@` 选中 windy-research，随后只需粘贴技能名之后的文字。

> $windy-research 用 solo 检查 garden.csv 是否每块都不超过 8 lx，先封存初判，记录反例后保存检查点，先不结题。

[逐步查看面板、换对话和卸载](docs/first-project.zh-CN.md)。技能与程序只安装在选定项目。Codex 需另外登录并使用你的账号额度。练习只用虚构数据。

## 回到项目看进展

打开终端进入刚才的 `night-garden`。Windows 把下列命令的 `python3` 换成 `py -3`。如果从 Codex 练习项目运行，把 `../wh.py` 换成 `.agents/skills/windy-research/bin/current.pyz`。

```bash
python3 -IB ../wh.py handoff
python3 -IB ../wh.py impact --file garden.csv
python3 -IB ../wh.py report --details --samples usage.json --format html
python3 -IB ../wh.py board --watch --open --details --samples usage.json
```

最后一条每 4 秒更新本地 HTML。**Ctrl+C** 停止刷新，也可在同一项目另一个终端运行 `board --stop`。仅关闭网页不会结束前台程序。导出物默认保存在项目私有目录。报告可以从浏览器打印为 PDF。另有终端 `watch` 和旧式 [JSON 快照查看器](panel.html)。

[操作手册](docs/workbench.zh-CN.md)介绍短评、证据依赖、周对照、pstack 分工、许可与异常恢复。[计量与隐私](docs/watch.md)说明选择数据来源的方法。

## 可选安装

**固定命令。** 在解压目录新建专用虚拟环境，无需激活。下列命令只安装包内 wheel。没有 venv 或 pip 时可继续直接用源码。

Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\wheels\windyharness-0.3.0b2-py3-none-any.whl
.\.venv\Scripts\windyharness.exe --version
.\.venv\Scripts\python.exe -IB -m windyharness overview
```

Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps wheels/windyharness-0.3.0b2-py3-none-any.whl
.venv/bin/windyharness --version
.venv/bin/python -IB -m windyharness overview
```

使用同一个虚拟环境的 Python 执行 `-m pip uninstall windyharness` 卸载。升级前保留旧 wheel，回退时用 `-m pip install --no-index --no-deps --force-reinstall 旧轮子完整路径`。源码树也支持 `-m pip install --no-index --no-deps .`。请在项目目录用安装后命令的完整路径运行。仅在该环境已加入 PATH 时直接用 `windyharness`。

**需要一条命令回滚时可选独立 zipapp。** 下面使用相对前缀。始终从相同目录运行，升级时从新版本调用安装器并指向同一前缀的绝对路径。Windows 将 `python3` 换成 `py -3`。

```bash
python3 -IB install.py install --prefix local-bin
python3 -IB local-bin/current.pyz --version
```

- 先存检查点并结束正在用该程序的工作。安装两个不同版本后，`python3 -IB install.py rollback --prefix local-bin` 交换当前与备用版本。只有一版时拒绝回滚。中断后重试同一操作，若提示 recovered，先核对当前版本。
- `python3 -IB install.py uninstall --prefix local-bin` 删除受管入口和安装记录，保留无关文件及项目。Windows 保留协调锁 `.lock`。旧 POSIX 受管链接在升级时验证摘要并转为普通文件，旧摘要归档保留。迁移后请用配套安装器管理。
- 直接运行源码无需卸载。删除解压目录前先移走其中想保留的演示、研究项目及检查点。回退程序不会回退项目数据。协议不同的旧任务请用创建它的工具核验。

## 用在自己的项目

从项目根运行。以下命令省略 `windyharness` 或 `python3 -IB /完整路径/wh.py` 前缀。

1. 先用 `overview` 查活动写锁、任务和异常，`recall` 查检查点与过期原件。用 `brief 完整任务号` 看下一步，`audit 完整任务号` 重验摘要。已领取的计算须核对进程。交付不明先查回执，禁止自动重发。
2. 新课题先写下假设、对照、通过条件及中止条件。参考夜花园的 plan.json，运行 `start plan.json`，把任务号用于 `seal 任务号 initial.json`。用 `view first garden.csv --field lux --threshold 8` 看读数，独立复核换一个读取范围名。文件引用用项目相对路径和正斜杠。
3. 耗时计算先 `claim owner job.json`，只有首次 claimed 才开始，完成后 `finish owner 作业号 result.json`，失败时加 `--failed`。用 `save 任务号 checkpoint.json` [保存接续点](examples/checkpoint.json)，`decide 任务号 decision.json` 登记结论和未决项。audit 只检查完整性，研究判断仍需复核原件。
4. `watch` 默认只读进度。用 `watch --samples usage.json` 看演示，`watch --codex 单个文件.jsonl` 看明确选择的本地累计读数变化。项目已导入账本和任务回执分别用 `--project-usage`、`--receipts`。快照用 `panel`，按需加 `--source project` 或 `--source receipts`。详见[计量口径](docs/watch.md)。

## Codex 和可选的第二席

可以告诉 Codex “请用本项目的 WindyHarness 按 solo 接续，先查 overview 和证据，保留失败，结束时 save 和 audit。” [可选技能](skills/windy-research/SKILL.md)不会自动安装。工具不调整推理档位或会话。

沿用 pstack 的分工。主线程负责执行与裁定，第二席可做盲审、工程核查或独立调查。两席分别封存后再交换，有新证据才质询。`plan` 只在本地建立分工，不启动新模型或子进程。现有 pstack 宿主不会自动切换版本。没有它也能完整使用单席和回放。

真实第二席需要已核对的独立 Linux 宿主、隔离能力、已有账户和明确许可。本包不附外部客户端、账户或登录材料。只有专门的 `permit send` 能交给受信适配器逐次发送。请先读[有界授权说明](docs/workbench.zh-CN.md)。模拟结果不能推算实际质量或节省。

只把逐份获准的材料放入 `share/`，不得放私密数据、答案或凭据。外部程序提案须单独审阅和批准。仅 Linux 具备系统 Python、Bubblewrap、libseccomp 且隔离成功时才有可选执行路径。其他情况拒绝，不降级到宿主直跑。

## 隐私和验证范围

账本在项目的 `private/pstack/windy-v1/` 下。程序不上传日志、不开网页服务，不写入用户级配置。保管好项目、快照及重定向输出。POSIX 检查账本属主和权限。Windows 使用本地个人目录继承权限，未验证完整 ACL。避免过深路径，未启用长路径时建议项目根少于 70 个字符。信任本机同一账户，文件摘要无法防止同权限整体重写。

[测试矩阵](.github/workflows/portable.yml)覆盖 Windows、macOS、Linux 三系统与 Python 3.11–3.15。[在 GitHub Actions 查看各次运行](https://github.com/BabelCytus/WindyHarness/actions/workflows/portable.yml)。托管环境验证命令行、安装和示例，个人电脑上的图形登录与真实模型接入需另行验证。用 `python3 -IB -m unittest discover -s tests -v` 运行测试。兼容的 Linux 可另设 `WH_TEST_SANDBOX=1`。用 `python3 -IB tools/check_kit.py` 在临时环境复建并验证安装，需 venv 和 pip。打包只取 [允许文件](RELEASE.txt) 并生成 wheel 与内部 SHA256SUMS。为方便跨平台复核，所有归档统一元数据并使用 ZIP 原样存储，检出源码时请保留 LF 换行。[MIT 许可及来源](NOTICE.md)。[反馈时只给脱敏复现步骤](FEEDBACK.md)。
