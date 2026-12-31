# WindyHarness 0.3.0-beta.2 工作台实操

[先建一个练习项目](first-project.zh-CN.md) · [用量口径](watch.md) · [协议](../PROTOCOL.md)

## 在哪个目录执行

程序在哪儿和记录写到哪儿是两件事。**先进入要研究的项目，再运行程序**。例如你通过 `connect.py demo` 创建了 WH-Lab，可以打开另一个终端执行下列命令。

Windows PowerShell

```powershell
cd "$HOME/WH-Lab"
$wh = ".agents/skills/windy-research/bin/current.pyz"
py -3 -IB $wh doctor --deep
py -3 -IB $wh board --open --watch --samples usage.json
```

macOS 或 Linux

```bash
cd "$HOME/WH-Lab"
wh=".agents/skills/windy-research/bin/current.pyz"
python3 -IB "$wh" doctor --deep
python3 -IB "$wh" board --open --watch --samples usage.json
```

如果刚刚在压缩包里用了 `wh.py demo --board`，进入 `night-garden`，把前两行替换为进入该目录和设置程序路径。Windows 用 `$wh = "../wh.py"`，macOS 用 `wh="../wh.py"`。

下文只写子命令。Windows 在前面加 `py -3 -IB $wh`，macOS 加 `python3 -IB "$wh"`。把“编号”替换为 `overview` 列出的实际任务号。原协议命令需要完整编号，新版 `handoff`、`impact`、`note`、`permit` 和面板允许唯一的至少 8 位前缀。

## 读懂页面

工作台每 4 秒重写一份本地文件。浏览器从本地重新加载，电脑无需提供网页服务。终端按 **Ctrl+C** 停止，或在另一个终端进入同一目录运行 `board --stop`。突然关机后，重新打开旧页面可能显示“已停止更新”。重新运行前先检查仍在写入的终端。没有浏览器也可运行 `watch --once`。

| 页面 | 先看什么 |
|---|---|
| 项目总览 | 当前选中的任务、下一步、全项目已结数。右上方可换任务 |
| 任务进度 | 哪些任务还要封存、交换或核对。领取计算不能证明进程仍然在运行 |
| 模型协作 | 本地单席、回放和真实通道会分开标注。每次预检可能没有回执。工具查询与独立报告分开 |
| 用量趋势 | 先看来源，再看输入、缓存、输出和覆盖数。用“查看总量”切换显示 |
| 记忆与证据 | 选 `board --deep` 后可查上游、变化、冲突和失败例。大文件逐份复核，建议在阶段结束时运行 |
| 授权管理 | 最近 24 小时尝试和许可状态。工具的剩余次数不代表用户授权或账号余额。页面只读 |

开启 `--deep` 后，工作台会提醒全项目需复核的任务和计算登记。遇到证据变化时仍可查看页面，命令返回码为 3。图表的“查看总量”会保留到下一次刷新。尚未建题时也可先选模拟样本查看。

默认不查账号日志。`board --watch --open` 只看项目进展。`--samples usage.json` 是明确指定的演练样本，和真实消耗分开。选 `--receipts` 显示本项目各任务的第二席回执。另选 `--task 编号 --codex "单个本机日志路径"` 才读取指定会话。后两种可以同时指定，分栏核算。若不能确定时间范围或来源，请保留未知。

要在首页写一句容易看懂的话，在项目中另存 UTF-8 文件 `note.json`，再执行 `note 编号 note.json`，重新运行 `board --details --open`。只在虚构练习中使用下方示例。短评属于手工记录，不会改变判据或物证。

```json
{"title":"夜花园第一轮","finding":"常春藤区超标，苔藓区恰好达标。","next":"用新文件复测超标样地。","milestones":{"上限":"8 lx","超标":"1 块"}}
```

## 换对话和追踪原件

1. 上次结束前保存 `save 完整编号 checkpoint.json`。可参考[九项模板](../examples/checkpoint.json)，把真实的反例、未决、失效条件和下一步写进去。第二次对话打开同一项目，先 `overview`，再 `handoff 编号`。
2. 用 `memory garden --history` 搜已记录的目标、裁定、证据和旧检查点。旧版本会有 `historical` 标记。用 `impact --file garden.csv` 查直接和间接影响。换个版本做研究时保留旧文件和旧任务。
3. 用 `view reader garden.csv --lines 1 5` 精读原文，或 `view reader garden.csv --field lux --threshold 8` 复算一列。每个新读者换一个范围名。重复读取可仅返回引用，加 `--force` 查看原文。
4. 需要把上游结论纳入新的裁定时，在 `decision.json` 里加 `depends_on` 数组，写上游的完整任务号。可用 `jobs` 数组列出已完成计算的完整编号。已结且当前可核验的版本才能作为上游。用 `decide 完整编号 decision.json` 封存，再 `audit 完整编号`。

可选的结构化论断要同时写出命题、适用条件和方向。方向为 `supports` 或 `refutes`。只有同一命题、同一范围内相反的明确表态才会提示冲突。以下示例适用于演练文件中的测量结果。

```json
{"method":"experiment","finding":"第 4 行超过上限","evidence":["garden.csv","check.json"],"unresolved":[],"claim":{"topic":"每块都不超过 8 lx","scope":"夜花园第一轮四块样地","position":"refutes"}}
```

`closed` 表示做过裁定。`current` 表示本次复查引用内容一致，适用范围和结论仍需人判断。`stale` 表示原件变化，`upstream` 表示上游需要复核。新任务不会自动替换旧引用。恢复完全相同的内容可以恢复字节一致状态，不能证明期间从未变动。不要为了消除警告去覆盖记录。

## 生成日报、项目报告和用量对照

| 子命令 | 得到什么 |
|---|---|
| `report --day today --format html` | 本地日历日内的活动，当前证据单独列示 |
| `report --day 2026-12-01 --format md` | 指定日期的 Markdown。按当地相邻两个午夜分日 |
| `report --task 编号 --details --receipts --format html` | 一项任务的本地结论、失败例、上游、证据摘要与回执用量 |
| `report --format json --out first.json` | 新文件，已存在时拒绝覆盖。`report --json` 只向终端输出 |
| `compare --demo trial-weeks` | 在新目录生成一组成对模拟周，演算 A 为 50、D 为 30 个百分点 |
| `report --compare trial-weeks/pairs.json --format html` | 把演练结果附到报告，真实降幅仍为未知 |

报告保存在 `private/pstack/windy-v1/reports/`。HTML 打开后，按 **Ctrl+P** 或 **⌘P**，选择另存为 PDF。已在对应解释器中安装 ReportLab 时可选 `report --format pdf`。默认中文使用阅读器的 STSong 字体支持，若中文缺失，请改用 HTML 打印。也可用 `--font "本机可嵌入的中文字体.ttf"` 提供本机受信、可嵌入的字库。

周额度对照只接受同标准工作量、相同模型和推理档位、质量达标、独立复核、无额外付费、无混用的成对完整周。未采样的窗口两端要有无活动依据。实测与模拟分别核算，缺任何一项就保留未知。端点误差范围只反映读数误差。既不能外推到其他人，也不能把缓存占比、减少的文本字节或第二席总量当成节省。详见[配对字段](../PROTOCOL.md)。

## 有 pstack 或第二个模型时

普通用户可以停在上一节。只有在受信主机上自行配置了兼容适配器，才考虑真实通道。不要把项目安装到别人的环境来取得权限。

`plan spec.json --route engineering` 建立回放任务，使用下面格式的 `spec.json`。先把已核准的虚构文件单独放进项目的 `share/`，文件名相对于这个目录。单席或盲审把 `files` 改成空数组。

```json
{"goal":"核对虚构花园的照度上限","revision":"v1","classification":"synthetic","files":["plots.csv"]}
```

| 分工 | 角色 |
|---|---|
| `solo`、`poteto`、`swarm` | 主线程独立处理、按检查点持续推进、按责任拆分。拆分后由宿主安排人员和领取计算 |
| `arena`、`interrogate` | 只给题面的独立盲审或前提追问 |
| `engineering`、`research` | 分别针对实现反查和独立调查 |

这些选项写入角色分工，不会自动启动子代理。即使装有 pstack 也不会自动读取账号或切换设置。双席流程先由主线程独立完成 `seal`。回放用 `reply` 导入本地脚本回复。双方封存后才 `exchange`，分歧由原件、实验或推导裁定。未解问题保留到 `unresolved`。

**真实通道默认关闭。** 只有 Linux 本地、隔离能力完备且另行配好的 pstack 适配器和账户均核验通过才可使用。只接受指定版本的两个桥接脚本，校验值见 [bridge.py](../windyharness/bridge.py)。本包不附带它们。`doctor --pstack 绝对路径/dispatch.py` 仅检查文件及基础环境。真实请求由宿主再次检查依赖、账户和隔离，遇阻停止。

1. 用 `plan spec.json --route engineering --external --limit 3` 表达意向。封存初判后，执行 `permit preview 编号 --limit 3 --day-limit 6 --hours 1`，逐字核对题面、接收方、共享材料、可返回的查询、次数和期限。默认一次，有界许可每题最多 4 次，项目滚动 24 小时最多 8 次。可指定更小值。
2. 仅在本人明确批准本次完整预览后，保持所有选项一致，将 `preview` 换成 `grant`，追加 `--approve 本次approval值`。摘要只是材料核对工具，不能代替人的许可。授权本身不会发送。盲审、质询逐次核准。
3. 每次 `permit send 编号 --pstack 绝对路径/dispatch.py` 只提交一次。程序先在项目登记预留，再记入任务尝试。正常只读调查可以在范围内继续，遇报告、提案、异常或预算用完即停。未确认交付时不重发。超额批次和重复读行只有符合受限条件才可 `recover 完整编号` 本地复查，之后须重新核准才能续发。
4. `permit status` 看项目信息。`permit pause` 暂停新预留，无法撤回进行中的请求。`permit resume` 恢复项目，独立暂停的单题仍暂停。`permit revoke` 撤销许可，旧许可不可复活。三条命令也可追加任务号只操作一题。复制工作区或改变程序版本后，先重新预览并核准。
5. `public` 材料须另附 `--archive 原版发布包路径 --origins 出处文件路径`，预览、核准和提交须相同。当前只核验 WindyHarness 0.2.1 的已知 ZIP。出处为逐文件的包内相对路径和从 1 开始、两端包含的行号，例如 `{"plots.csv":{"path":"examples/share/scans.csv","first":1,"last":5}}`。本机文件必须和指定片段逐字节一致。公开片段示例是另一套虚构数据，不能冒充照度记录。

程序提案只能另行查看、另行审批。缺少隔离能力时拒绝运行。任何模型答复都无法更改许可。遇交付不明请停止请求，核对本机回执，继续能独立完成的工作。切勿把账本、报告、授权票、日志或整个项目发给朋友。
