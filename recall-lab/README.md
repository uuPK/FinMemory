# Personal Agent 召回实验

只做读取与评测。输入是已核对的合成事实和用户问题，输出是最多 5 条证据、检索路径及评分。独立的内存 SQLite 每次启动时重建，不连接宿主，不调用回答模型，不改动 v0.1。

## 第一步，验收 A 组

本机已经装好模型与依赖。在本目录运行以下命令。功能断言不会覆盖现有实验报告。

```sh
npm run check
npm run test:A
npm test
```

[验收用例](tests/group-a.test.ts) 验证 SQL 条件与双时间、BM25 公式、模型编码、关系传播、原文回查、编号隔离及融合。旧版 30 题报告保留在 results 中。只有运行对应实验后才会刷新该报告。旧报告没有模式标记。

## 第二步，选择实验模式

```sh
npm run A                          # 业务模式，生成 results/A.html 和 A.json
npm run A -- --independent          # 独立模式，生成 results/A-independent.html 和 A-independent.json
npm run bench -- A1 12              # 只打印一个问题的检索结果
npm run bench -- A3 04 --independent
npm run B                          # 论文机制的简化实验
npm run C                          # 自研路由与条件对照
npm run bench                      # 业务模式全部执行，同步更新各组及总报告
```

两种模式都执行租户、用户、项目、删除、获知时间上限、订单隔离与明确排除。传入 `allowMemory: false` 可强制不读，`excludeFields` 可按字段限制。中文指令只支持有限句式，正式接入时需要从可信宿主传入权限。

- **业务模式**先生成指定日期的有效快照，按受众、资金用途复核候选，按需开放上一版本或暂停事件。
- **独立模式**提供截至可知时间的已生效历史版本，不替各个算法选择当前版本、受众或资金用途。SQL 和事件检索仍然可以自行进行时间查询。旧版本可被检索，仅用于离线对照。

打开 [总报告](results/all.html)，或查看 [A](results/A.html)、[B](results/B.html)、[C](results/C.html)。点方法名跳到逐题记录，勾选“只看未完全匹配的题”可定位错误。同名 JSON 保留原始数据。指定题号时只输出到终端。单独跑某组或方法只更新对应文件。

## 第三步，读代码

1. [模拟事实](data/memory.ts) 记录证据 ID、生效日、获知日、适用对象、用户原话与显式关系。[开发题](data/cases.ts) 单独保存问题和答案标注，检索时只传 request。
2. [实验入口](src/run.ts) 选择组、方法和题号。[运行器](src/core/engine.ts) 统一提供只读快照、向量缓存、计时、去重与截断。[SQLite](src/core/store.ts) 按租户、用户、项目、遗忘标记和时间生成可读候选。事件与变更类问题允许取对应历史。BM25、向量与结构化方法都基于这个范围。
3. [接口](src/core/types.ts) 中每个 Method 有 id、name、run 和可选的 prepare。每组 index.ts 只做注册。新增方法时在相应组新建文件，导出 Method 并加入组内列表。
4. [评分](src/eval/score.ts) 核对证据 ID。[报告](src/eval/report.ts) 负责将相同数据写成可展开的结果页。

| 组 | 文件 | 本实验具体实现 |
|---|---|---|
| A0 | [最近记录](src/A/A0-recent.ts) | 按获知日倒序 |
| A1 | [时态 SQL](src/A/A1-sql.ts) | 多字段、多受众、双时间与金额区间。先选版本，再比较金额 |
| A2 | [BM25](src/A/A2-bm25.ts) | 中文分词和倒排索引，按授权候选计算文档频率及平均长度 |
| A3 | [向量](src/A/A3-vector.ts) | Hugging Face 分词库与同版本配置，本地量化 BGE，归一化 CLS 余弦相似度 |
| A4 | [事件关系](src/A/A4-event.ts) | 按事件、订单、版本和字段依赖建边，按权重衰减传播，默认 2 跳 |
| A5 | [原话](src/A/A5-source.ts) | 索引原文，精确匹配回执或来源 ID，可回查相邻消息 |
| A6 | [双路融合](src/A/A6-fusion.ts) | A2 与 A3 按排名倒数融合，RRF 常数 60 |
| A7 | [全通道](src/A/A7-all.ts) | 融合 A1 至 A5。明确指定回执或消息 ID 时只保留精确命中 |
| B1 | [结构化拆问](src/B/B1-plan.ts) | 基于规则拆分多条件，参考 [KITE](https://arxiv.org/abs/2610.41521) 的查询规划思路 |
| B2 | [需求扩展](src/B/B2-prospection.ts) | B1 加任务所需字段模板，参考 [PGR](https://arxiv.org/abs/2605.14177) |
| B3 | [两跳联想](src/B/B3-ripple.ts) | 从 A6 的前五项做衰减传播，参考 [RippleMem](https://arxiv.org/abs/2608.13334) |
| B4 | [补查](src/B/B4-gap.ts) | B1 加一次依赖或同单回执查询，参考 [EviMem](https://arxiv.org/abs/2604.27695) |
| B5 | [互补选择](src/B/B5-pursuit.ts) | 复用 A6 候选做贪心凸组合与残差选择，参考 [MemPursuit](https://arxiv.org/abs/2610.15642) |
| C1 | [规则](src/C/C1-rule.ts) | 选择一条检索路径或跳过 |
| C2 | [模型](src/C/C2-model.ts) | 用 BGE 将问题与手写路由示例比较，选最近示例的路径 |
| C3 | [混合](src/C/C3-hybrid.ts) | 默认规则，部分不明确的问题由 C2 分类 |
| C4 | [条件对照](src/C/C4-contrast.ts) | 在 C1 上逐个核对日期、获知时间和受众，保留条件与证据的对应轨迹 |

B 组仅验证选定机制，没有完整复现论文。比较增益时用 B1 对比 B2、B4，用 A6 对比 B3、B5，用 C1 对比 C4。C2 和 C3 使用同一本地分类器，没有调用生成式模型。

## A 组的适用范围

- A1 支持 2026 年 12 月的日号、既有字段、受众和资金用途。金额使用 `amountYuan`，支持阿拉伯数字配元、万或万元，例如“存款低于 90 万元”“金额在 20 万到 40 万元之间”。范围不匹配返回空集。日期、金额与字段按规则绑定，不能解析任意自然语言。
- A4 在可读候选中按 `eventId`、同单号、同字段版本和已声明的依赖推导边。也接受显式 `relations` 和已有的 `links`。请求 `hops` 为 0 到 3。默认边权见 A4 源码，每跳衰减系数 0.8。不会自动从对话推断未标注的因果。
- A5 和 A7 支持 [合成原消息](data/sources.ts)。通过 `engine(rows, records)` 传入。事实按 `sourceId` 或默认的 `msg-证据编号` 关联。没有提供全文的样本使用单条引文，显式指定的来源缺失时不补造原文。查询示例为“来源 ID msg-p4 和上下文”。只有明确要求上下文或传入 `includeContext: true` 才取同会话相邻且仍可见的原文。回执按完整编号查询，不做前缀匹配。
- B、C 组仍复用部分 A 组方法与共享模块，历史成绩不宜直接与新结果混用。

## 读分数时需要注意

- 30 道合成开发题中，28 道需要证据，2 道要求空集。每路排序最多保留 12 条，最终最多 5 条。找齐只要求全部必需项出现。完全匹配还要求没有多余项，可选证据不扣分。评分比较集合，不评价顺序、子问对应关系或最终回答。C4 的对应关系另设断言。
- 召回率为有必需项各题的召回率均值。精确率为所有实际返回项中必需和可选项的比例。禁用命中包括题目指定的错误受众、用途或版本。旧版误召仅统计比必需证据更早且同字段同对象的禁用版本。两种模式的版本筛选不同。身份隔离、删除和禁止读取另由测试验收。
- P95 来自每题一次本地检索，包含 SQLite 快照与在线查询编码，排除初始化、建索引、分类器原型编码、计分及报告。词元是用 BGE 分词器对事实与来源正文的计数。向量调用按本题实际编码次数统计。分类调用与向量编码可能重合。
- 仅处理 2026 年 12 月的自然日及有限中文句式，依赖关系手工标注。第 16、18 题的隐含需求属于实验假设。开发题参与了规则设计，完全匹配不代表线上准确率。没有进行独立留测、宿主集成或真实资金操作。

## 换机复现

本机使用 Node.js 26.13.1，macOS arm64。向量模型来自 [Xenova/bge-small-zh-v1.5](https://huggingface.co/Xenova/bge-small-zh-v1.5)，固定版本和 SHA-256 见 scripts。当前运行器启动时统一建向量索引，单跑 SQL 也需准备模型。首次在新目录运行以下命令，之后可离线使用。

```sh
npm ci --ignore-scripts --no-audit --no-fund
sh scripts/model.sh
# 若默认下载源不可用，可改用 HF_ENDPOINT=https://hf-mirror.com sh scripts/model.sh
npm run check && npm test && npm run bench
```
