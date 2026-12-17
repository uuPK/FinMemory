# FinMemory

FinMemory 是一个面向金融对话的长期记忆项目，目标是让 AI 助手在多次对话中准确记录用户的资金计划与偏好，并在用户改变想法时及时更新。

例如，用户原计划每月定投 5,000 元，后来表示“只有四月改为 3,000 元”。助手应记住四月的临时调整，并在五月恢复原计划。

[写入阶段汇报](docs/writing-report.html) 可下载后用浏览器打开。页面展示币种追问、跨币种追加拦截和原话回溯的实测示例。

## 首期目标

- 准确识别金额、单位、时间和对应的资金目标。
- 区分临时调整、长期变更和历史事实，处理新旧信息冲突。
- 评测记忆更新的准确性、读写耗时、Token 消耗和接入成本。

## 记忆召回实验

[召回实验模块](recall-lab/README.md) 使用 30 道中文合成题，初测了 17 种方案，分为基础检索、论文方法的简化实现和组合路由三组。实验独立运行，检查能否找齐所需证据、排除不适用的记录。

在 A 组新版测试中，事件关系检索在 28 道需要记忆的题目中找齐了 26 道的全部证据。B、C 组保留早期结果，详见[初测报告](recall-lab/results/all.html)。

## 本地试用

首版实现了中文月度定投计划的候选提取和写入前校验。使用 Python 3.12+ 标准库即可在仓库根目录运行。示例使用虚构身份，无需设置 API 密钥。

```sh
python -X utf8 -m finmemory examples/plans.json --user demo
python -X utf8 -m finmemory examples/plans.json --user demo --jsonl
python -X utf8 -m unittest discover -v
```

[示例文件](examples/plans.json)中的 12 条消息分别使用相同的初始计划。第一条在 3 月 27 日说“养老这笔只有下个月改成三千”，预期为 4 月 1 日开始、5 月 1 日结束的单期变更。该示例只产生候选和校验结果，不会更新数据库、计算年度总额或执行交易。

## 调用两个模块

```python
from datetime import datetime
from finmemory import Message, Plan, extract, validate

plans = [Plan("ret", "demo", "养老", 500_000)]  # 人民币分
message = Message(
    "msg-01", "demo", "user", "养老这笔只有下个月改成三千。",
    datetime.fromisoformat("2026-03-27T15:00:00+08:00"),
)
candidate = extract(message, plans)
decision = validate(message, candidate, plans, user_id="demo")
assert decision.action == "allow"
assert decision.change.amount_fen == 300_000
print(decision.change.start, decision.change.end)
```

1. [提取器](finmemory/extraction.py) 定位目标、操作、数值和时间的原话。候选中的引用位置按原字符串字符计算，起点包含、终点不包含。缺失字段见 `missing`。已有计划可提供币种和周期，来源标记为 `plan`。
2. [校验器](finmemory/validation.py) 从原消息和可信计划重新核对证据与字段。调用者须独立提供可信身份、原消息角色、带本地时差的原消息时间和正确的计划快照。命令行的 `--user` 仅供离线演示，不提供身份认证。

| 结果 | 含义 | 下一步 |
|---|---|---|
| `allow` | 证据和计划一致 | 只有此时 `decision.change` 才带有可交接的变更 |
| `clarify` | 缺目标、周期、明确时间或币种等 | 查看 `detail`，确认后重新提取 |
| `skip` | 假设、他人信息、助手建议、否定或未识别的计划变更 | 跳过此次更新 |
| `error` | 身份、证据或候选字段不一致 | 拒绝提交，排查输入或提取逻辑 |

## 规则和边界

- 一次处理一条消息中的一笔计划。支持创建、设置金额、增加金额和单月暂停。`add` 携带增量，`pause` 的金额为空。一个计划只使用一种币种，不自动换汇或跨币种相加。
- “四月”按一整月处理，“从四月起”持续生效。没有年份且月份早于消息当月时追问。仅声明“每月”或“以后”时从消息当月开始。所有区间左闭右开，持续变更的结束日为空。
- 目标来自当前用户的计划名称或内置的养老、教育金、买房、应急金。多目标、缺少目标及不完整变更保守处理。暂不支持任意多轮指代、任意日级区间及通用金融画像。
- 两模块共享数字和时间解析规则。原话复核能发现候选篡改，仍可能受到同一解析错误影响。12 条样例是开发回归用例，无法代表真实对话准确率。
- `--jsonl` 包含原话证据，即使被拦截也会展示候选。仅在受控环境使用模拟数据，禁止将候选直接当作已生效记忆。

## 多币种

新计划须明确币种。调整已有计划时，未提币种可沿用该计划的币种。币种不一致或不支持时追问，保留原版本。单独的 `$` 和 `¥` 可能对应多种货币，支持补全的句式会签发追问编号。例如“养老每月定投$500”可回复“加元”。“元”和“块”按人民币处理。币种表及别名见 [values.py](finmemory/values.py)。

| 每主单位对应的最小单位数 | 币种 |
|---|---|
| 1 | JPY、KRW |
| 100 | CNY、USD、HKD、EUR、GBP、AUD、CAD、SGD、NZD、CHF |
| 1000 | KWD |

兼容旧接口，`amount_fen`、`before_fen`、`after_fen` 仍为整数字段。读取时按 `currency` 对应的 `UNITS_PER_MAJOR` 换算。例如 500 美元存 50000，500 日元存 500。金额超出该币种精度会追问，不四舍五入。旧版仅支持人民币的 Ledger 库首次打开时自动在事务中迁移，原人民币历史金额不变。

```sh
python -X utf8 -m finmemory.ingest examples/currencies.json --user demo --db currencies.sqlite
```

## 顺序写入与 DeepSeek

原有 `python -m finmemory` 保留独立回放。新增入口按消息到达顺序更新本地 SQLite，每个会话可查询同一用户的既有版本。请使用新的数据库文件。演示库保存明文原话，仅用于模拟数据。

```sh
python -X utf8 -m finmemory.ingest examples/sequence.json --user demo --db rules.sqlite
python -X utf8 -m finmemory.ingest examples/sequence.json --user demo --db hybrid.sqlite --mode deepseek
```

第二条命令需要环境变量 `DEEPSEEK_API_KEY` 或 `MEM0_EVAL_DEEPSEEK_KEY`，会向 DeepSeek 发送用户原话和该用户已有的计划名称，产生 API 费用。命令行的身份只用于演示。重复提交同一用户的同一消息 ID 会返回原结果，切换实验组时请分库。

1. [模型接口](finmemory/deepseek.py) 请求动作、意图和逐字证据。传输错误不会自动切换规则写入。
2. [混合校验](finmemory/hybrid.py) 在本地定位原话、换算最小货币单位、计算生效月份，检查计划归属。沿用已有计划币种时，暂定小于 100 个该币种主单位的裸数字先追问，此阈值未经业务确认。
3. [版本库](finmemory/ledger.py) 的 `submit` 同时记录消息、证据和判定，放行才追加版本。`lookup(plan_id, day, known_at=...)` 在系统当时已知的版本中返回覆盖该业务日的最后一次修订。`history(plan_id)` 看版本链，`audit(message_id)` 看原话和字符位置。库中系统时间为实际 UTC 入库时间，模拟消息日期只用于解释业务月份。

仅支持一次修改一笔月度计划。跨多段不同基数的追加会要求澄清。尚未支持任意多轮指代、乱序消息合并、回滚和生产级权限管理。不执行金融交易。

## 主循环如何处理追问

主循环决定是否展示参考问句。插件只返回结构化数据，不主动发消息。示例含补目标、补时间、连续追问、补金额单位和取消。

```sh
python -X utf8 -m finmemory.ingest examples/clarifications.json --db questions.sqlite --user demo
```

```python
first = ledger.submit(instruction, conversation_id="chat-A")
if first["needs_clarification"] and first["pending_id"]:
    # 主循环确认该条新消息在回复这次追问后，再调用一次
    result = ledger.submit(answer, conversation_id="chat-A", pending_id=first["pending_id"])
```

- `submit` 返回 `written`、`clarify`、`skip` 或 `error`。原有校验层和 `audit` 仍使用 `allow`。仅写入成功时才有 `memory_id` 和 `version`。
- `missing_fields` 是仍需确认的字段，`suggested_question` 是可选问句，`candidate` 只供参考。只有支持局部补全的指令才签发 `pending_id`。没有编号时请用户重新说明完整变更。示例文件的 `reply_to` 由命令行转换成实际编号。
- 编号绑定用户和会话，默认从首次追问起有效 30 分钟，可通过 `Ledger(..., pending_ttl=timedelta(...))` 修改。首条指令到回复之间若该用户计划有新版本，须重新提交。取消、完成或超时后不能用新消息继续补全。过期草稿在下次提交时清理，审查记录仍保留。
- 补充回答由本地程序处理，可填目标、月份、明确币种的金额或澄清货币符号，不会再次请求大模型。补齐前不创建正式版本。用 `source_message_ids` 和证据中的 `message_id` 逐条回查。重复同一条消息返回原处理结果。
- 示例仅记录资金计划的月额。产品、渠道、具体扣款日和立即买入均不执行。永久停止及恢复定投尚不能自动写入，目标重名或信息冲突时需要新的明确指令。

## 开源协议

[MIT License](LICENSE)
