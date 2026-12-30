# WindyHarness 0.2.1 · 本地试用

[下载 ZIP](https://github.com/BabelCytus/WindyHarness/releases/tag/v0.2.1) · [Windows 与 Mac 中文教程 PDF](https://github.com/BabelCytus/WindyHarness/releases/download/v0.2.1/WindyHarness-0.2.1-zh-CN.pdf) · [接入 Codex](docs/first-project.zh-CN.md)

从发布页的 Assets 下载 **WindyHarness-0.2.1.zip**。GitHub 自动生成的 Source code 只含源码，不含预制 wheel。

[打开首跑页](00-START.html) · [English](README.md) · [用量与进度](docs/watch.md) · [协议](PROTOCOL.md) · [反馈](FEEDBACK.md)

用一个本地目录记录问题、初判、反例、证据版本和下一步。关掉终端之后，仍能核对哪份原件变过。自带示例和命令行只用 Python 3.11 以上标准库，不需要模型、账号或付费服务。

## 一分钟看结果

完整解压到自己拥有的本地短路径，避开同步盘、共享目录和链接。在有 `wh.py` 的目录打开终端，按系统选一条。Windows 找不到 `py` 时，先用 `python --version` 确认版本，再用 `python` 替换 `py -3`。

| 系统 | 首次运行 |
|---|---|
| Windows PowerShell | `py -3 -IB wh.py demo --watch` |
| Linux、macOS 终端 | `python3 -IB wh.py demo --watch` |

夜花园的四块样地要求照度不超过 8 lx。`night-garden/garden.csv` 第 4 行 ivy 为 11 lx，moss 为 8 lx。程序先封存初判，再统计和逐行复核。面板应显示已结 1/1、失败例 1、模拟 350 Token。按 **Ctrl+C** 停止，演示目录保留。选择 `demo garden-2 --watch` 可换一个新目录重试。`demo --json` 只创建样例并输出机器可读结果。

想看图表，打开 [panel.html](panel.html)，手动选演示目录的 `panel.json`。这是本地快照。实时刷新在终端进行。无需安装时到这里即可。

## 一句话启动 Codex 练习

在解压目录运行 Windows 的 `py -3 -IB connect.py demo` 或 macOS / Linux 的 `python3 -IB connect.py demo`。打开输出中的本地 **WH-Lab** 项目，在 Codex 输入框发送以下一句话。若使用桌面技能选择器，用 `@` 选中 windy-research，随后只需粘贴技能名之后的文字。

> $windy-research 用 solo 检查 garden.csv 是否每块都不超过 8 lx，先封存初判，记录反例后保存检查点，先不结题。

[逐步查看面板、换对话和卸载](docs/first-project.zh-CN.md)。技能与程序只安装在选定项目。Codex 需另外登录并使用你的账号额度。练习只用虚构数据。

## 可选安装

**固定命令。** 在解压目录新建专用虚拟环境，无需激活。下列命令只安装包内 wheel。没有 venv 或 pip 时可继续直接用源码。

Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\wheels\windyharness-0.2.1-py3-none-any.whl
.\.venv\Scripts\windyharness.exe --version
.\.venv\Scripts\python.exe -IB -m windyharness overview
```

Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps wheels/windyharness-0.2.1-py3-none-any.whl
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
- `python3 -IB install.py uninstall --prefix local-bin` 删除受管入口和安装记录，保留无关文件及项目。Windows 保留协调锁 `.lock`。旧 POSIX 受管链接在升级时验证摘要并转为普通文件，旧摘要归档保留。迁移后继续用 0.2 安装器管理。
- 直接运行源码无需卸载。删除解压目录前先移走其中想保留的演示、研究项目及检查点。回退程序不会回退项目数据。协议不同的旧任务请用创建它的工具核验。

## 用在自己的项目

从项目根运行。以下命令省略 `windyharness` 或 `python3 -IB /完整路径/wh.py` 前缀。

1. 先用 `overview` 查活动写锁、任务和异常，`recall` 查检查点与过期原件。用 `brief 完整任务号` 看下一步，`audit 完整任务号` 重验摘要。已领取的计算须核对进程。交付不明先查回执，禁止自动重发。
2. 新课题先写下假设、对照、通过条件及中止条件。参考夜花园的 plan.json，运行 `start plan.json`，把任务号用于 `seal 任务号 initial.json`。用 `view first garden.csv --field lux --threshold 8` 看读数，独立复核换一个读取范围名。文件引用用项目相对路径和正斜杠。
3. 耗时计算先 `claim owner job.json`，只有首次 claimed 才开始，完成后 `finish owner 作业号 result.json`，失败时加 `--failed`。用 `save 任务号 checkpoint.json` [保存接续点](examples/checkpoint.json)，`decide 任务号 decision.json` 登记结论和未决项。audit 只检查完整性，研究判断仍需复核原件。
4. `watch` 默认只读进度。用 `watch --samples usage.json` 看演示，`watch --codex 单个文件.jsonl` 看明确选择的本地累计读数变化。项目已导入账本和任务回执分别用 `--project-usage`、`--receipts`。快照用 `panel`，按需加 `--source project` 或 `--source receipts`。详见[计量口径](docs/watch.md)。

## Codex 和可选的第二席

可以告诉 Codex “请用本项目的 WindyHarness 按 solo 接续，先查 overview 和证据，保留失败，结束时 save 和 audit。” [可选技能](skills/windy-research/SKILL.md)不会自动安装。工具不调整推理档位或会话。

沿用 pstack 的分工。solo 由主线程完成，blind 只给题面，engineering 独立查实现，research 允许选读获准的虚构或公开证据。两席分别封存后再交换，有新证据才质询。独立版没有真实发送适配器。`python3 -IB examples/demo.py parcel-demo` 可模拟双席，`benchmark` 比较四组脚本，结果不能推算模型质量或费用。实际第二席需单独的可信宿主、账号、权限核对和当次许可。宿主若有 `dispatch.py duet`，先核版本和项目路径，独立版不需要安装 pstack。

只把逐份获准的材料放入 `share/`，不得放私密数据、答案或凭据。外部程序提案须单独审阅和批准。仅 Linux 具备系统 Python、Bubblewrap、libseccomp 且隔离成功时才有可选执行路径。其他情况拒绝，不降级到宿主直跑。

## 隐私和验证范围

账本在项目的 `private/pstack/windy-v1/` 下。程序不上传日志、不开网页服务，不写入用户级配置。保管好项目、快照及重定向输出。POSIX 检查账本属主和权限。Windows 使用本地个人目录继承权限，未验证完整 ACL。避免过深路径，未启用长路径时建议项目根少于 70 个字符。信任本机同一账户，文件摘要无法防止同权限整体重写。

各版本实测状态见 [GitHub Actions](https://github.com/BabelCytus/WindyHarness/actions)。[手动矩阵](.github/workflows/portable.yml)覆盖三系统与 3.11–3.15。用 `python3 -IB -m unittest discover -s tests -v` 运行测试。兼容的 Linux 可另设 `WH_TEST_SANDBOX=1`。用 `python3 -IB tools/check_kit.py` 在临时环境复建并验证安装，需 venv 和 pip。打包只取 [允许文件](RELEASE.txt) 并生成 wheel 与内部 SHA256SUMS。为方便跨平台复核，所有归档统一元数据并使用 ZIP 原样存储，检出源码时请保留 LF 换行。[MIT 许可及来源](NOTICE.md)。[反馈时只给脱敏复现步骤](FEEDBACK.md)。
