---
name: tft-knowledge
description: TFT (Teamfight Tactics / 云顶之弈) game knowledge for the tft-analyze project — concepts, data interpretation heuristics, common pitfalls when reading MetaTFT cluster data, and Chinese ⇄ English name lookups. Invoke this skill whenever working in F:\tft_analyze, generating comp reports, interpreting placement / pickrate / Top4 stats, naming a comp, or answering any question that involves TFT champions, traits, items, or augments — even if the question seems like a trivial naming or formatting issue. Do NOT try to interpret MetaTFT data without this context, or you will mislabel comps and miss real signal.
---

# TFT Knowledge for tft-analyze

This skill exists because raw MetaTFT data without TFT context produces
plausible-looking but wrong reports — e.g. labeling cluster 405000 as
"ShieldTank Leona" when it's actually "用增强符把 Leona 做 AD carry 的非主流流派",
or naming a cluster "DarkStar Karma" when the dominant carry pattern is Jhin.

When in doubt about TFT terminology, naming, or how to interpret a metric,
re-read this file before responding.

---

## 1. TFT 基础概念速记

| 概念 | 中文 | 含义 |
|------|------|------|
| `carry` | 主输出 | 出装吃满 3 件、用来打输出的核心英雄。一套阵容通常 1 个，偶尔 2 个（双 carry / 副 carry） |
| `frontline` / `tank` | 前排 | 站第一排扛伤害的英雄，通常吃肉装（春哥 / 复活甲 / 龙牙 / 石像鬼） |
| `backline` | 后排 | 站后排的输出/辅助 |
| `trait` / `synergy` | 羁绊 | 凑数量激活的特效。每个羁绊有 `breakpoint`（2/4/6 这种激活档位） |
| `breakpoint` | 羁绊档 | 同一羁绊的不同强度档位。`ShieldTank_2` 表示激活了 2 件套档 |
| `augment` | 增强符（强化符文） | 每局开局/2-1/3-2/4-2 选的强化效果，能彻底改变阵容路线 |
| `headliner` | 主轴英雄 | **Set 12 机制**，Set 17 已不存在。看到代码里 `top_headliner: []` 是预期的 |
| `fast 8` | 快 8 | 早早 5 费拉等级到 8 抢 4 费/5 费英雄的运营路线，对应大经济阵容 |
| `reroll` | D 牌 / D 阵 | 在 6 级（D 1 费）/ 7 级（D 2 费）/ 8 级（D 3 费）疯狂刷牌升星的路线 |
| `3-star` | 三星 | 9 张同名英雄合成的最强升星状态 |
| `econ` / `interest` | 经济 / 利息 | 留 10/20/30/40/50 金每回合多拿利息，TFT 标准节奏 |
| `loss streak` / `win streak` | 连败/连胜流 | 故意连败拿连败金，或连胜抢血量 |

## 2. 数据指标怎么读

我们的 `CompStat` 有 5 个核心数字。每个都有约定俗成的"分布感"，**没有这个分布感很容易把噪音当信号**。

### 平均名次 `avg_placement` (1.0 – 8.0，越低越强)

8 名制对局的期望平均是 **4.5**。所以：

| 区间 | 含义 |
|------|------|
| < 3.8 | 顶级 S 档，几乎不存在长期稳定在这区间的阵容（除非小样本作祟） |
| 3.8 – 4.1 | 真正的 OP / S 档 —— 当前补丁的强势之选 |
| 4.1 – 4.3 | 强势 A 档 —— 主流上分阵容 |
| 4.3 – 4.5 | 平均偏强 B+ 档 —— 还能玩但不亮眼 |
| 4.5 – 4.7 | 平均水平 B 档 —— 玩得来能 5/6 名 |
| > 4.7 | 偏弱，除非你是 1% 的精通玩家否则不该选 |

**用户给的阈值 `< 4.5` = "至少不差于平均"**。配合 `play_rate < 5%` = "没人玩"，
两个一起 = "没人玩但其实不差" —— 这就是冷门超模的统计学定义。

### Top4 率 vs 胜率（`win_rate` = 第 1 名率）

- **Top4 率** = (前 4 名局数) / 总局数 ≈ "稳吃 4 率"
- **胜率** = 第 1 名率 ≈ "吃鸡率"

两者表达不同打法风格：

| Top4 率 | 胜率 | 阵容性格 |
|---------|------|---------|
| 高 (>55%) | 中 (~13%) | **稳吃 4 型** —— 容易冲分但不容易吃鸡，适合上分时降低方差 |
| 中 (~50%) | 高 (>16%) | **吃鸡型** —— 吃鸡多但 5/6/7 名也多，方差大 |
| 高 + 高 | | **真 OP** —— 同时稳和强，赶紧学 |
| 低 + 低 | | 别选 |

50% Top4 = 平均水平（8 名分布的期望）。看到 Top4 > 60% 配合低 pickrate 一定要警觉 —— **真宝藏**。

### 登场率 `play_rate`

| 区间 | 含义 |
|------|------|
| > 8% | 主流 / Hot pick |
| 3% – 8% | 标准强势阵容 |
| 1% – 3% | 二线 / 灵活选项 |
| 0.3% – 1% | 冷门，要么是非主流变体，要么需要特定增强符触发 |
| < 0.3% | 极度小众，常见原因：增强符依赖 / 反 meta / 高门槛操作 |

**关键认知**：MetaTFT 的 cluster 是聚类出来的"打法变体"，不是"阵容大类"。
同一个核心 carry 经常被拆成 3-5 个 cluster（不同补位 / 不同装备组合）。
所以单个 cluster 的 pickrate 远低于"那个 carry 的总 pickrate"。

## 3. 解读 MetaTFT cluster 数据时最容易踩的坑

> 这一节是 skill 存在的核心理由。每条都对应一个我（Claude）已经犯过的错或差点犯的错。

### 坑 1：display_name 不等于"实际主 carry"

**symptom**：cluster 405001 的 display_name 是 "DarkStar Karma"，但 `builds[0].unit = Jhin`，且 Jhin 的 build 出现 2235 局而 Karma 只有 654 局。

**why**：MetaTFT 的 `name` 字段是聚类特征（"什么定义了这个 cluster"），
不是"实际打这套的人在 carry 谁"。Karma 可能因为高频出现且关键稀有性导致它在
聚类向量里得分高，但实战 carry 是 Jhin。

**rule**：报告标题用 display_name 没问题，但**主 carry 永远以 `builds[0].unit` 为准**。
两个不一致时，在卡片里同时展示，让用户看到两层信息。

### 坑 2：cluster 名字里的 trait 常常是"前排羁绊"，不是 carry 羁绊

**symptom**："ShieldTank Leona" 让人以为是站街抗伤蕾欧娜。但其实 ShieldTank 只是
全场前排凑的 2 件套羁绊，真正定义这套阵容的是它使用了 `TFT17_Augment_LeonaCarry`
增强符把 Leona 改造成 AD carry。

**why**：TFT 阵容的"前排羁绊"几乎所有阵容都需要，所以会经常成为 `name` 字段第一名的 trait。
这不是 bug，是聚类向量的特征。

**rule**：当 `name_string` 含 `Augment` / `Carry` / `Reroll` / `Vertical` 等关键词时，
**优先用 `name_string`** 作 display_name —— 这些关键词信息量比"前排羁绊 + 关键英雄"高得多。
我们的 `_make_display_name` 已经按这个原则实现。

### 坑 3：同一 cluster 藏 2-3 套不同 carry 路线

**symptom**：cluster 405000 的 builds 里：Leona 5935 局/3.81 名 主流，Leblanc 293 局/3.05 名 副 carry，Nunu 40 局/2.62 名 灵活流。
后两个数字显著好于第一个，但局数太少。

**why**：聚类是按"前排+辅助+体系骨架"做的，留给 carry 的自由度高。
一些聪明玩家发现"反正前排框架对了，把 carry 换成 X 更强"。

**rule**：在卡片里展示 top 3 builds 的"unit + items + games + avg"，
让用户自己看出"主流 vs 隐藏银弹"。**不要只展示 top 1**。
小样本 build（< 100 局）的 avg_placement 不能直接信，要标注 "局数少，仅供参考"。

### 坑 4：增强符流派被埋没

**symptom**：`top_augments` 字段对很多 cluster 是空数组 `[]`。

**why**：MetaTFT 把增强符相关性放在另一个端点 / 字段里，目前我们没接。

**rule**：当 `name_string` 含 `Augment_XCarry` 类关键词时，display_name **必须包含 "Augment"**
来提示用户"这套要赌特定增强符才好玩"。否则用户照阵容选英雄运营会发现"为什么强不起来"。
未来若接 augments 数据要优先填这一块。

### 坑 5：traits_string 里的所有 _1 都是噪音

**symptom**：traits_string 里有 `TFT17_FlexTrait_1`、`TFT17_DarkStar_1` 等一大堆
"激活了 1 件"的羁绊。

**why**：每个英雄自带 1-3 个羁绊，凑出 1 件套很正常但**不算激活有意义的羁绊**。
TFT 的羁绊基本从 2 件套或 3 件套开始才有效果。

**rule**：在 "key_traits" 字段里**优先展示 _2 / _3 / _4 / _5 等多档**，
落单的 _1 只在凑不齐时再展示。我们的 `_extract_top_traits` 用 score 排序，但还应该再加一层
"_1 的不要" 的过滤。**TODO**: 改进这块。

### 坑 6：跨补丁趋势会假阳性

**symptom**：补丁号从 17.1 切到 17.2，所有阵容的 7 日均值会被上一个补丁污染。

**why**：版本更迭会重新平衡英雄/物品/羁绊。

**rule**：`compute_trends` 已按 `patch == current` 切片，但提交报告时要在头部
显示当前补丁号 + 这个补丁开始几天了，让用户知道"趋势数据可能还不充分"。
新补丁 < 3 天时，把所有趋势 marker 改成 "🆕"（暂未实现，可选改进）。

## 4. Set 17 主要羁绊速查

来自我们抓到的实际数据。**每个羁绊的中文译名待用户确认**（见 `references/traits-cn.md`）。

主要"前排/防御"羁绊（提供生存）：
- `ShieldTank` —— 高频前排辅助羁绊
- `HPTank` —— 血量前排羁绊
- `ResistTank` —— 抗性前排羁绊

主要"组合/输出"羁绊（定义阵容方向）：
- `DarkStar` —— 强势 AD carry 体系（出现在很多冷门超模里）
- `Fateweaver` —— TwistedFate 主导的法师线
- `Primordian` —— Belveth 主导的转化体系
- `Stargazer` —— 跨多个 carry 的灵活体系
- `Mecha` —— 机械系
- `SpaceGroove` —— 太空舞会主题
- `Astronaut` —— 宇航员
- `Timebreaker` —— Lulu 主导的体系
- `PsyOps` —— Set 17 行动机械系（影响装备如 PsyOps_DroneMod）

辅助/连接性羁绊：
- `FlexTrait` / `MeleeTrait` / `ApTrait` / `ManaTrait` —— 通用功能性羁绊
- `Admin` —— Admin 行动羁绊
- `SummonTrait` —— 召唤物羁绊（如 IvernMinion）

英雄独占羁绊（带 `UniqueTrait` 后缀）：
- `BlitzcrankUniqueTrait`、`MorganaUniqueTrait`、`FioraUniqueTrait`、
  `TahmKenchUniqueTrait`、`RhaastUniqueTrait`、`JhinUniqueTrait` 等
- 这些是"持有该英雄即激活"的固定 1 件套，**永远是 _1**，分析时基本可以忽略。

## 5. 中文译名查询

译名映射**实际存储在代码里**，不在这个 skill 文件夹里：

- `src/tft_analyze/i18n.py` —— 自动从 Riot Data Dragon 抓取（约 178 件装备、66 个英雄、43 个羁绊）。每次 set/补丁更新跑 `uv run python scripts/refresh_i18n.py` 重新生成。**不要手编**。
- `src/tft_analyze/i18n_overrides.py` —— 用户维护的玩家圈简称（饮血、羊刀、血手、日女、龙王 等）。**优先级高于 i18n.py**。
- `src/tft_analyze/localize.py` —— 调用入口：`localize_unit(slug)` / `localize_item(slug)` / `localize_trait_with_breakpoint(slug)`。

解析顺序：override 精确 → override 大小写不敏感 → 官方表精确 → 官方表大小写不敏感 → 英文 humanize fallback。

`references/{champions,items,traits}-cn.md` 是这套机制的简短文档（指向上面 3 个 Python 文件）。

**当生成中文报告或回答中文 TFT 问题时**：
- 直接调 `localize.py` 的函数 —— 不要自己拼字符串
- 找不到对应条目时它会回退到英文 slug；如果用户说"应该叫 X 不叫这个英文"，就更新 `i18n_overrides.py`
- 永远不要凭印象在 fetcher / reporter 里硬编中文，用 i18n 系统

## 6. 跟用户协作的工作模式

- 用户是中国 TFT 玩家，使用国服客户端 + 国服圈子术语（如 "血手"、"春哥"、"法爆"、"羊刀"）
- 用户的代码命名/数据结构以英文 slug 为准（`TFT17_*` / `TFT_Item_*`）
- 报告输出 / 跟用户的对话用国服中文术语
- **当 references 文件里某个 slug 没译名时**，问用户："`TFT17_Briar` 国服叫什么？"
  并把答案存到对应 references 文件里 —— skill 是活的，每次补一点。
