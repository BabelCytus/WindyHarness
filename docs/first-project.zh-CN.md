# 第一个 Codex 项目 · 0.3.0-beta.2

[首跑页](../00-START.html) · [工作台实操](workbench.zh-CN.md) · [命令行说明](../README.zh-CN.md)

**准备**　用自己的本地文件夹，安装 Python 3.11 或更高版本。完整解压，在能看到 `connect.py` 的文件夹里打开终端。点菜单里的“在终端中打开”，或在终端输入 `cd` 和空格，把文件夹拖进窗口后回车。每次只运行自己系统的一行。Windows 找不到 `py` 时，先检查 `python --version`，符合要求可用 `python` 替换 `py -3`。

## 1　创建练习项目

| 操作 | Windows PowerShell | macOS 终端 |
|---|---|---|
| 查 Python | `py -3 --version` | `python3 --version` |
| 查工具 | `py -3 -IB wh.py --version` | `python3 -IB wh.py --version` |
| 创建 | `py -3 -IB connect.py demo` | `python3 -IB connect.py demo` |
| 核对 | `py -3 -IB connect.py status "$HOME/WH-Lab"` | `python3 -IB connect.py status "$HOME/WH-Lab"` |

看到 `ready` 即可。首次没有备用版本，显示 `rollback unavailable` 正常。重跑不会覆盖已有目录，可在 `demo` 后加 `"$HOME/WH-Lab-2"` 并同步替换后续路径。保留解压目录以便卸载。只想离线看结果可单独运行 [wh.py demo --board](../README.zh-CN.md)，它生成已做完的 `night-garden`，与本页的空白练习项目分开。

## 2　在 Codex 里说一句话

按 [Codex 官方指南](https://developers.openai.com/codex/quickstart/) 安装并登录。在**本机**打开上一步打印的 `WH-Lab`，核对 `garden.csv` 所在目录。只信任自己检查过的项目。Codex 的请求遵循你的账号、额度和数据设置。练习只用虚构数据。

如果有多个文件夹，把 WH-Lab 设成主目录。桌面端可用 `@` 选择 [项目技能](../skills/windy-research/SKILL.md)，命令行或 IDE 可用 `/skills` 或 `$`。选好后粘贴技能名后面的文字，也可直接在 Codex 输入下方整句。

> $windy-research 用 solo 检查 garden.csv 是否每块都不超过 8 lx，先封存初判，记录反例后保存检查点，先不结题。

技能未出现时，先重开项目和新对话。仍未列出，可把开头的技能名换成“请先读并使用本项目的 .agents/skills/windy-research/SKILL.md”。只按实际看到的输出验收。应能找到完整任务号、`local_review`、检查点和第 4 行的 ivy 反例。若 Codex 只写建议，要求它在该目录运行实际命令并核对文件。

## 3　在另一个终端看进度

Windows PowerShell

```powershell
cd "$HOME/WH-Lab"
$wh = ".agents/skills/windy-research/bin/current.pyz"
py -3 -IB $wh board --watch --open
```

macOS 终端

```bash
cd "$HOME/WH-Lab"
wh=".agents/skills/windy-research/bin/current.pyz"
python3 -IB "$wh" board --watch --open
```

工作台每 4 秒更新本地网页，不开服务器。先在左侧选“任务进度”，若尚未建题会看到提示。默认没有真实用量。按 **Ctrl+C** 结束刷新，页面改为离线快照。关闭浏览器标签不会停止写入。新开终端要重做前两行。把最后一行的 `board --watch --open` 换成表中命令即可。

若要带着模拟数值看项目，停止上一个刷新进程后再运行 `board --watch --open --samples usage.json`。要看真实用量时请本人在本地选来源，不要把日志贴到对话里。

| 替换为 | 得到什么 |
|---|---|
| `board --stop` | 从同一项目另一个终端停止前台刷新 |
| `board --deep --open` | 重新核验依赖，生成静态页面 |
| `board --watch --open --task 任务号 --codex "单个日志的完整路径"` | 观察所选会话的任务时间窗口。累计量没有基线时可为未知 |
| `handoff` | 查看上次检查点、失败例、阻塞和下一步。多任务时加编号 |
| `report --day today --format html --details` | 输出含本地研究明细的日报。请勿直接转发 |
| `watch --once` | 只显示一次进度，默认不读用量日志 |
| `watch --samples usage.json` | 同一项目进度和模拟的 350 Token，缓存 90 已计入输入 300 |
| `watch --codex "session.jsonl"` | 用已获准的单个本地日志完整路径替换引号内示例。首个累计值作基线，缺项未知 |
| `panel --out progress.json` | 新建 UTF-8 快照。打开解压目录的 [panel.html](../panel.html)，手动选这个文件。下次换新文件名 |
| `overview` | 查看完整任务号和异常 |
| `recall` | 查看检查点，核对过期证据 |

[计量说明](watch.md)列出其他来源。缓存占比无法说明账单或真实降幅。不要把日志、绝对路径、完整任务号或检查点贴到公开渠道。

## 4　换一次对话

先用 `handoff` 核对任务编号，确认 `recall` 有记录。在同一台电脑、同一个本地项目里开启新对话，发送下一句。

> $windy-research 接续上次夜花园任务，先核原件和检查点，逐行复核 8 lx 边界，裁定后保存并审计。

期望同一个任务号，低于 8 的两块，等于 8 的 moss 达标，ivy 为 11 lx，超出 3 lx。最终 `closed` 且 `audit` 的 `changed` 为空。若出现 `changed` 或 `stale`，先比对原件，另立修订保留旧结果。检查点不恢复聊天全文。跨对话无需运行处理发送回执的 `resume`。

## 5　换项目、升级或卸载

回到有 `connect.py` 的解压目录。先保存检查点，备份整个项目（含隐藏目录和 `private/`），停止面板和相关写入。把下表中的路径换成真正的项目目录。已有项目用 `install`，不会放入练习文件。

| 目的 | Windows PowerShell | macOS 终端 |
|---|---|---|
| 安装或升级 | `py -3 -IB connect.py install "$HOME/WH-Lab"` | `python3 -IB connect.py install "$HOME/WH-Lab"` |
| 回滚 | `py -3 -IB connect.py rollback "$HOME/WH-Lab"` | `python3 -IB connect.py rollback "$HOME/WH-Lab"` |
| 卸载 | `py -3 -IB connect.py uninstall "$HOME/WH-Lab"` | `python3 -IB connect.py uninstall "$HOME/WH-Lab"` |

需要先安装两个不同的受管版本才有备用程序。此安装器识别未改动的原版 0.2.1，在升级时备份其技能正文，回退时一同恢复。自改的技能说明请先保留，遇版本不明时不要覆盖。回滚后用对应版本的工具读取老项目，0.2.1 无法核验新版依赖和授权。项目数据不会跟着程序回退。卸载后先用本页第 1 步的 status 核对，正常移除会显示 `not installed · 未安装`。再重开 Codex，项目里的技能和受管程序已移除，原件、检查点、忽略规则和可能的锁文件保留。备份时不要只复制 Git 跟踪文件。私有项目须自行排除账本、快照和敏感文件，避免提交或同步。

如果安装或回滚被打断，先用同一工具目录的 `connect.py status` 查看。若提示操作未完成，请用同一个安装包重试原来的 `install`、`rollback` 或 `uninstall`。看到 `recovered` 后先核版本，不要连续回滚。首次用 `demo` 创建了练习文件却没装完时，对已经创建的项目目录执行 `install`，避免覆盖已有内容。
