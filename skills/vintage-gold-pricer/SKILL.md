---
name: vintage-gold-pricer
description: 古董金币估价专家（Vintage Gold Pricer — by Sawyer）。面向世界近代机制金币（英国索维林、法国20法郎公鸡/拿破仑、瑞士少女、美国Pre-1933双鹰/鹰洋/印第安人、德国20马克、沙俄5/10卢布、奥匈杜卡特/克朗、日本明治金币、墨西哥50比索等）的系统性搜索、验真与估价引擎。内置实时与历史金价/多币种汇率抓取、业内三层分段混合估价模型（T1近金价流通/T2半收藏绝对溢价+溢价压缩/T3稀缺脱钩）、多拍行正向落地成本与拍前反向出价精算（支持自定义海外渠道费率 profile.json），并可联动 Numista、PCGS 与 eBay 数据接口及个人估价台账。触发词：古董金币估价、金币估价、这枚币什么价、值不值得买、最高出价、索维林、20法郎、公鸡金币、圣高登斯、双鹰、20马克、卢布金币、杜卡特、明治金币、机制金币、vintage gold coin valuation、gold coin pricer。
author: "Sawyer"
version: "1.0.0"
license: "MIT"
repository: "https://github.com/atomiccn/vintage-gold-pricer"
---

# 古董金币估价专家（Vintage Gold Pricer）— by Sawyer

本 Skill 用于对**世界近代机制金币**进行证据驱动、数学确定性的搜索、估价、跨渠道比价与拍前出价测算。

## 硬性铁律（必须遵守）

1. **严禁心算金额、汇率与溢价**：所有熔金底价、多币种折算、海外落地总成本、拍前反向最高安全落槌价、历史成交三层分段修正，**必须调用 `scripts/coin_calc.py` 执行**。
2. **严禁把挂牌价当成交价**：MA-Shops / VCoins / 币商报价 / eBay 一口价只能作为“零售天花板参考”，估值核心锚点必须是**真实已成交记录**（并区分是否已含拍行买家佣金 BP）。
3. **强制区分金价底价与收藏溢价**：任何超过 90 天或期间金价波动 >5% 的历史成交，必须调用 `coin_calc.py adjust-comp` 做金价+汇率双修正，不得直接照搬老价格。
4. **双标尺输出**：同时给出**绝对值**（CNY 到手总价、每克纯金单价、绝对溢价 `+¥XXX`）和**比率**（相对熔金溢价率 `+XX%`）。

---

## 配套脚本、配置与参考资料

> 下文中 `<SKILL_DIR>` 指本 `SKILL.md` 所在目录（例如 `~/.agents/skills/vintage-gold-pricer` 或 `~/.claude/skills/vintage-gold-pricer`）。

- **实时/历史金价与汇率**：`<SKILL_DIR>/scripts/market_data.py`（支持 `--pretty`、`--fx-spread`、`--historical-date YYYY-MM-DD`）
- **核心确定性算账引擎**：`<SKILL_DIR>/scripts/coin_calc.py`（子命令：`melt` / `landed` / `max-bid` / `adjust-comp` / `houses` / `show-profile`）
- **外部数据积木连接器**：`<SKILL_DIR>/scripts/connectors.py`（自动优先路由 `pcgs-pp-cli` / `numista-pp-cli` / `ebay-pp-cli`，未装 Go 时自动降级原生 REST API 或提示网页兜底）
- **个人估价/收藏台账**：`<SKILL_DIR>/scripts/ledger.py`（子命令：`add` / `list` / `search`，数据保存在 `~/.local/share/vintage-gold-pricer/ledger.json`）
- **用户自定义渠道费率（可选）**：`~/.config/vintage-gold-pricer/profile.json`（默认无额外渠道费 `0% + ¥0`、购汇点差 `+0.5%`；用户可按需配置自己的代拍/转运/清关费率，脚本自动加载）
- **参考文档（按需读取）**：
  - 高频世界近代金币精确规格与重铸版避坑：[references/coin_specs.md](references/coin_specs.md)
  - 国内外拍行默认 BP 费率与定向搜索语法：[references/auction_houses.md](references/auction_houses.md)
  - 评级跳级断点、PCGS/NGC/裸币价差、Details 折价与真伪红旗：[references/grading_and_adjustments.md](references/grading_and_adjustments.md)

---

## 标准 6 步估价工作流（SOP）

### Step 1：全形态输入解析与身份锁定
无论用户给文字、链接还是照片，首先锁定 6 个身份要素：**发行国、面值/品种、年份、铸造厂标（Mint Mark）、评级状态（PCGS/NGC/CAC/Details/裸币与分数）、渠道与当前报价/出价**。

- **照片/评级盒输入**：先视觉读取标签文字、年份、厂标、分数、证书编号；裸币评估磨损与原光，对照 [references/grading_and_adjustments.md](references/grading_and_adjustments.md) 扫描洗币/划痕/焊痕/重铸版红旗。
- **链接输入**：提取拍行名称、币种、当前价/落槌价、买家佣金条款（BP%）、运费与品相描述。
- **若有 PCGS 证书号**：优先调用外部积木验真并拉取 Pop 与官方成交记录：
  ```bash
  python3 <SKILL_DIR>/scripts/connectors.py pcgs-cert <CERT_NO>
  python3 <SKILL_DIR>/scripts/connectors.py pcgs-apr <CERT_NO>
  ```
  *(若未配置 PCGS CLI/Token，自动通过网页搜索查 `site:pcgs.com/cert/<CERT_NO>` 或 `ngccoin.com/certlookup` 兜底。)*

### Step 2：锁定精确规格（总重、成色、AGW）并计算实时熔金底价
1. **查规格**：
   - 高频主流品种先读 [references/coin_specs.md](references/coin_specs.md)（同时核查是否为 1915 杜卡特 / 1907–1914 法国公鸡 / 1935 LB 瑞士少女等**重铸版**）。
   - 冷门国家/冷门年份或需要精确发行量（Mintage）时，调用 Numista 接口：
     ```bash
     python3 <SKILL_DIR>/scripts/connectors.py numista-search "<Country Year Denomination gold>"
     ```
     *(未配 Key 时回退网页搜 `site:en.numista.com`。)*
2. **算实时熔值与汇率快照**：
   ```bash
   python3 <SKILL_DIR>/scripts/coin_calc.py melt --gross-weight <G> --fineness <FINENESS>
   ```

### Step 3：多源检索可比成交证据链（Comps）
阅读 [references/auction_houses.md](references/auction_houses.md) 中的搜索语法，并行发起检索（目标收集 **3–6 条**最贴近同年份/同厂标/同评级分数的真实成交记录，兼顾海外与本地市场）：
1. **外部积木优先**（欧美常见币种）：
   ```bash
   python3 <SKILL_DIR>/scripts/connectors.py ebay-comp "<Year Country Denomination Grade>"
   ```
2. **海外权威拍行归档**：
   - 美国：Heritage (`coins.ha.com`)、Stack's Bowers (`auctions.stacksbowers.com`) —— 归档多已含 BP
   - 欧洲：acsearch / CoinArchives / Sixbid / Biddr —— 归档多为 Hammer，未含 BP
3. **全球零售天花板**：MA-Shops / VCoins（明确标为“挂牌上限”，不混入成交锚点）
4. **本地/中文行情**：首席收藏、麦稀奇、华夏古泉、公开实拍记录与币商参考价
5. **个人历史台账核对**：
   ```bash
   python3 <SKILL_DIR>/scripts/ledger.py search "<关键词>"
   ```

### Step 4：三层分段修正与跨渠道落地精算
对每条核心历史成交记录，调用 `adjust-comp` 做金价+汇率双修正与落地折算（脚本自动按历史溢价率 $r_0$ 划入 **T1 近金价 / T2 半收藏绝对溢价+压缩 / T3 稀缺脱钩**，并自动应用用户 `~/.config/vintage-gold-pricer/profile.json` 中的渠道费率）：

```bash
python3 <SKILL_DIR>/scripts/coin_calc.py adjust-comp \
  --comp-price <REALIZED_PRICE> --comp-currency <USD|EUR|CHF|GBP|JPY> \
  --comp-date <YYYY-MM-DD> --agw-grams <AGW> --channel-origin overseas
# 若历史记录为欧洲拍行未含BP的落槌价，追加 --comp-is-hammer --bp <0.22>
```

> 若可比成交与目标币存在评级机构差异（PCGS vs NGC vs 裸币）或 Details 瑕疵，按 [references/grading_and_adjustments.md](references/grading_and_adjustments.md) 做合理修正并在报告中明示。

### Step 5：目标报价精算 & 拍前最高安全出价反算
- **如果用户给了具体报价或当前拍价**（算真实到手成本 & 溢价率）：
  ```bash
  python3 <SKILL_DIR>/scripts/coin_calc.py landed \
    --house <ha|sbp|kunker|sincona|spink|biddr|mashops|ebay|domestic> \
    --price <PRICE> --shipping <SHIPPING> --agw-grams <AGW>
  ```
- **如果涉及海外竞拍，或为了给出拍前红线**（按综合公允到手价反推最高安全落槌出价）：
  ```bash
  python3 <SKILL_DIR>/scripts/coin_calc.py max-bid \
    --house <ha|sbp|kunker|sincona|biddr|...> --target-cny <FAIR_HIGH_CNY> --shipping <EST_SHIPPING>
  ```

### Step 6：输出标准 5 块决策报告（并询问是否入台账）

按以下紧凑结构输出，语言跟随用户（中英文均可）：

1. **🎯 一句话决策卡**
   - 定性结论：**值得入手 / 合理可谈 / 偏贵建议放弃 / 高风险慎拍**
   - **公允到手区间（CNY）**：`¥X,XXX – ¥X,XXX`（同步标出绝对溢价 `+¥XXX` 与溢价率 `+XX%`）
   - 若涉及海外拍行：标出 **最高安全落槌出价（原币）** 及阶梯参考表
   - 若用户给了报价：直接对比“你的到手成本 vs 公允区间”
2. **🪙 钱币档案与熔金安全垫**
   - 国家/年份/厂标/目录号、评级/Pop（若有）、总重、成色、**纯金 AGW（g / oz）**
   - 当日金价（USD/oz & CNY/g）与对应币种购汇汇率
   - **今日熔金底价（CNY & 原币）**、本币折合**每克纯金单价（¥/g）**
3. **📊 可比成交证据链（表格）**
   - 列字段：`日期 | 渠道/拍行 | 评级/品相 | 原始价(标明含BP/落槌/挂牌) | 模型层级 | 今日等价到手(CNY) | 来源`
4. **🧮 费用拆解与正/反向算账表**
   - 明细拆解：落槌/标价 + 拍行 BP + 运费 → 汇率折算 → 附加渠道费（若已配置 `profile.json`）= **最终到手总成本**
5. **⚠️ 风险与避坑提示**
   - 重铸版提醒、Details/洗币隐患、高仿高危提示、流动性差异

最后简洁询问是否记入个人本地台账（`scripts/ledger.py add`）。
