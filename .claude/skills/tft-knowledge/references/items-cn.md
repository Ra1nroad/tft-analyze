# 装备国服译名 — 数据来源说明

**译名表的真实存储不在这里**，而是在两个 Python 模块里：

| 来源 | 文件 | 角色 |
|------|------|------|
| Riot 官方 | `src/tft_analyze/i18n.py` | 自动从 Data Dragon 抓取，约 178 件装备全名（如 `TFT_Item_GuinsoosRageblade` → 鬼索的狂暴之刃）。**不要手编**。 |
| 玩家圈简称 | `src/tft_analyze/i18n_overrides.py::ITEMS_OVERRIDE` | 手动维护的国服简称（如 → 羊刀）。优先级高于 i18n.py。 |

## 解析顺序

```
slug → ITEMS_OVERRIDE → ITEMS_OVERRIDE (case-insensitive)
     → i18n.ITEMS → i18n.ITEMS (case-insensitive)
     → 英文 slug humanize fallback
```

注意：MetaTFT 和 Data Dragon 偶尔在大小写上不一致（`TFT_Item_RedBuff` 大写 B vs
`TFT_Item_Redbuff` 小写 b）。lookup 是大小写不敏感的，override 用任一拼法都行。

代码：`src/tft_analyze/localize.py` 里的 `localize_item(slug)`。

## 怎么改

- **想加/改一个简称**：编辑 `i18n_overrides.py` 的 `ITEMS_OVERRIDE` dict
- **新装备/新版本**：跑 `uv run python scripts/refresh_i18n.py` 重新生成 `i18n.py`

## 当前已有的简称 override（30+ 件）

见 `i18n_overrides.py::ITEMS_OVERRIDE`。常用：
- 饮血 / 羊刀 / 血手 / 法爆 / 无尽 / 巨杀 / 大天使 / 蓝霸符 / 科技枪 / 大帽 /
  鬼书 / 救赎 / 飓风 / 青龙刀 / 电刀 / 反甲 / 圣盾 / 石像鬼 / 夜刃 / 头盔 /
  泰坦 / 日炎 / 狂徒 / 薄暮 / 杀人剑 / 破防 / 水银 / 冕卫 / 轻语 / 纳什 / 正义
