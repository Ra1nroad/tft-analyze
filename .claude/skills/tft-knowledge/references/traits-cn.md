# 羁绊国服译名 — 数据来源说明

**译名表的真实存储不在这里**，而是在两个 Python 模块里：

| 来源 | 文件 | 角色 |
|------|------|------|
| Riot 官方 | `src/tft_analyze/i18n.py::TRAITS` | 自动从 Data Dragon 抓取，约 43 个羁绊全名 |
| 玩家圈简称 | `src/tft_analyze/i18n_overrides.py::TRAITS_OVERRIDE` | 手动维护的简称（如 → 暗星 / 重装 / 织命）。优先级高于 i18n.py。 |

## 解析顺序

```
slug → TRAITS_OVERRIDE → TRAITS_OVERRIDE (case-insensitive)
     → i18n.TRAITS → i18n.TRAITS (case-insensitive)
     → 英文 slug humanize fallback
```

代码：`src/tft_analyze/localize.py` 里的：
- `localize_trait(slug)` —— 例如 `TFT17_DarkStar` → 暗星
- `localize_trait_with_breakpoint(slug)` —— 例如 `TFT17_DarkStar_3` → 暗星 3

## 怎么改

- **想加/改一个简称**：编辑 `i18n_overrides.py` 的 `TRAITS_OVERRIDE` dict
- **新羁绊/新版本**：跑 `uv run python scripts/refresh_i18n.py` 重新生成 `i18n.py`

## 羁绊档位约定

国服圈惯用法：把 breakpoint 跟羁绊连写，比如：
- `TFT17_DarkStar_3` → "暗星 3"
- `TFT17_ShieldTank_2` → "重装 2"
- `TFT17_Fateweaver_2` → "织命 2"

## 英雄独占羁绊（不需要中文名）

每个英雄自带一个 `<ChampionName>UniqueTrait`，激活档只有 _1。
`fetcher._extract_top_traits` 会自动跳过含 `UniqueTrait` 的羁绊，
不会出现在报告里。

## 当前已有的简称 override

见 `i18n_overrides.py::TRAITS_OVERRIDE`：
- 重装（官方"重装战士"）/ 织命（官方"织命人"）/ 海魔（官方"海魔人"）
- 观星（官方"观星者"）/ 未来（官方"未来战士"）/ 机甲（官方"霸天机甲"）
