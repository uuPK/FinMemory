# FinMemory

FinMemory 是一个面向金融对话的长期记忆项目，目标是让 AI 助手在多次对话中准确记录用户的资金计划与偏好，并在用户改变想法时及时更新。

例如，用户原计划每月定投 5,000 元，后来表示“只有四月改为 3,000 元”。助手应记住四月的临时调整，并在五月恢复原计划。

## 首期目标

- 准确识别金额、单位、时间和对应的资金目标。
- 区分临时调整、长期变更和历史事实，处理新旧信息冲突。
- 评测记忆更新的准确性、读写耗时、Token 消耗和接入成本。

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

- 一次处理一条消息中的一笔计划。支持创建、设置金额、增加金额和单月暂停。`add` 携带增量，`pause` 的金额为空。金额使用整数分。只放行人民币月度计划，不自动换汇。
- “四月”按一整月处理，“从四月起”持续生效。没有年份且月份早于消息当月时追问。仅声明“每月”或“以后”时从消息当月开始。所有区间左闭右开，持续变更的结束日为空。
- 目标来自当前用户的计划名称或内置的养老、教育金、买房、应急金。多目标、缺少目标及不完整变更保守处理。暂不支持任意多轮指代、任意日级区间及通用金融画像。
- 两模块共享数字和时间解析规则。原话复核能发现候选篡改，仍可能受到同一解析错误影响。12 条样例是开发回归用例，无法代表真实对话准确率。
- `--jsonl` 包含原话证据，即使被拦截也会展示候选。仅在受控环境使用模拟数据，禁止将候选直接当作已生效记忆。

## 开源协议

[MIT License](LICENSE)
