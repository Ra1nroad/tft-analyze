# 英雄国服译名 — 数据来源说明

**译名表的真实存储不在这里**，而是在两个 Python 模块里：

| 来源 | 文件 | 角色 |
|------|------|------|
| Riot 官方 | `src/tft_analyze/i18n.py` | 自动从 Data Dragon 抓取，约 66 个英雄全名（如 `TFT17_Leona` → 蕾欧娜）。**不要手编**。 |
| 玩家圈简称 | `src/tft_analyze/i18n_overrides.py` | 手动维护的国服昵称（如 `TFT17_Leona` → 日女）。优先级高于 i18n.py。 |

## 解析顺序

```
slug → CHAMPIONS_OVERRIDE → CHAMPIONS_OVERRIDE (case-insensitive)
     → i18n.CHAMPIONS → i18n.CHAMPIONS (case-insensitive)
     → 英文 slug humanize fallback
```

代码：`src/tft_analyze/localize.py` 里的 `localize_unit(slug)`。

## 怎么改

- **想加/改一个昵称**：编辑 `i18n_overrides.py` 的 `CHAMPIONS_OVERRIDE` dict
- **官方更新了译名 / 新版本上线**：跑 `uv run python scripts/refresh_i18n.py` 重新生成 `i18n.py`

## 当前已有的玩家圈昵称 override

见 `i18n_overrides.py::CHAMPIONS_OVERRIDE`。截至首次设置：
- `TFT17_Leona` → 日女（官方蕾欧娜）
- `TFT17_AurelionSol` → 龙王（官方奥瑞利安·索尔）
- `TFT17_TwistedFate` → 卡牌（官方崔斯特）
