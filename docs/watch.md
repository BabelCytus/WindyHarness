# 本机进度与用量 · Local monitor

在项目目录打开终端。使用安装后的 `windyharness`，或把它替换为 `python -IB /path/to/wh.py`。在夜花园演示目录可直接试前三条。

```text
windyharness watch --once
windyharness watch --samples usage.json
windyharness watch --project-usage --interval 5
windyharness watch --receipts --once
windyharness watch --codex "session.jsonl"
```

每 3 秒刷新，`--interval` 可选 0.5 至 3600 秒。按 **Ctrl+C** 停止。支持 ANSI 的终端原位重绘，重定向或传统控制台逐帧输出。用 `--once` 只看一帧。工具不联网、不写入用量、不启动后台服务。请在受信的本地目录运行，避免同步盘或网络挂载。重定向保存的摘要也可能敏感。

面板在本机核对项目账本和回执，显示任务、计算和检查点。优先显示交付待核、受阻和未结任务的前 10 位编号，最多三条。用 `overview` 找完整编号，`audit` 复查证据。已结任务可有未决项，已领取的计算也可能未在运行。面板隐藏路径、会话名和正文。

| 选项 | 数据范围 |
|---|---|
| 默认 | 只显示进度，无自动发现或导入 |
| `--samples FILE` | [协议](../PROTOCOL.md)中的单步 JSON 列表，逐条标明 `kind`。相同事件去重，读数冲突则停止。夜花园两条模拟值合计输入 300、缓存 90、输出 50，缓存占比 30% |
| `--project-usage` | 本项目已导入的计量账本。若导入了含历史首读的会话，合计也包括这部分 |
| `--receipts` | 本项目已核对的任务回执。回放记模拟，已计量不等于报告被采纳 |
| `--codex FILE` | 明确指定一个有会话头的本机 JSONL。按文件顺序对每个累计计数器相邻读数做差，首读只作基线。跳过无换行的尾行。文件变化后重扫，较大文件可调长刷新间隔 |

每次只选一种来源。实录、估计、模拟按来源声明或日志类型分开，工具无法核实文件的真实性。缓存计入输入，推理计入输出。缺项显示未知，部分可见的合计标明覆盖数。缓存占比只使用输入大于零且缓存已知的配对记录。额度是账户最近报告的已用百分比，非实时余额。仅在同一会话、同一未重置窗口有至少两次非递减读数时显示百分点变化。不能推断计费、服务端缓存保留或真实降幅。

单次读取正常返回 0，源不可读、累计值倒退或参数无效返回 2，账本异常返回 3。持续模式遇用量错误停止，遇账本异常标出缺失并等待下次刷新。遇重置请先隔离不同会话或计数段。分享反馈前只摘取必要的脱敏数字。

## English

Run the commands above from the project directory. The terminal refreshes every three seconds. Set `--interval` to 0.5–3600 seconds or choose `--once`. **Ctrl+C** stops the monitor. Redirection and consoles without ANSI support receive plain frames. Keep any saved output private. The monitor uses trusted local files, starts no service and writes no ledger or network traffic.

The default view checks project journals and receipts. It shows progress, jobs, checkpoints and up to three task prefixes with next steps. Pending deliveries take priority. Use `overview` for full IDs and `audit` to recheck evidence. A claimed job may no longer be running.

Select a single usage source. Choose `--samples` for [JSON step records](../PROTOCOL.md) with explicit `kind`, `--project-usage` for the local import ledger including any inherited first reading, or `--receipts` for verified project receipts. The garden demo uses simulated counters. Choose `--codex` for a single local session JSONL with a session header. The first reading of each cumulative field is a baseline. Only adjacent differences count. Incomplete trailing lines wait for a newline. Changed files are rescanned.

Observed, estimated and simulated counts follow their source labels. Inputs include cached tokens and outputs include reasoning. Cache share uses matched inputs only. A missing counter is unknown. Partial totals show coverage. Quota figures show the latest account readings. Changes require comparable observations in the same session and reset window. Attribution, savings and billing remain unknown.

Exit codes are 0 for success or Ctrl+C, 2 for invalid usage input or counter reversal and 3 for journal issues in a single snapshot. Continuous mode retries journal checks. Separate reset segments before retrying a rejected log.

## 网页工作台和日报 · 0.3

终端 `watch` 有自己的首读基线。网页 `board --watch --open` 在本机写一份 HTML，每 4 秒更新，按 Ctrl+C 或运行 `board --stop` 停止。文件路径在终端显示。停止后保留最后一帧。只想看一次，可运行 `board --open`。默认不读取账号日志，页面没有发请求或批准的按钮。

- 用 `board --task 编号 --codex FILE --receipts` 可以同时查看选定会话的窗口读数和本题回执，两组分别显示。切换到其他任务时不会沿用原任务的会话增量。`--samples`、`--project-usage` 各自独占来源，只显示来源合计。
- 任务窗口从建立任务之后开始，包含裁定时刻。累计计数按事件终点差分，建题时或此前需要有基线。额度重置和 Token 计数器回退要分开处理。并行工作可能落在同一会话窗口内，不能当作精确的单题消耗。
- `report --day today` 把来源限制到本地当天开始至次日开始之前。查询过去的日期时，当前证据核对和历史活动会分开列示。`--details` 会包含原件名称和本地文字，请单独保管。

The live board refreshes a local HTML file every four seconds. Use Ctrl+C or `board --stop`. No service or browser-based approval is involved. `--task ID --codex FILE` selects a single session window, excluding creation and including the decision endpoint. This requires a per-field baseline at or before task creation. Task receipts can be selected alongside this source. Samples and imports are separate source-wide totals. A report can intersect the window with a local day. A session may include unrelated work. Keep details, paths and local reports private.
