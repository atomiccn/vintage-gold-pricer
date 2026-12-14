# Vintage Gold Pricer — 古董金币估价专家

> **by Sawyer** · 面向世界近代机制金币（19–20 世纪欧美日俄澳等）的系统性搜索、验真与确定性估价 AI Agent Skill。

<p align="center">
  <a href="./README.md">English</a> | <strong>简体中文</strong>
</p>

---

## 为什么做这个 Skill？

通用大模型给古董金币（近代机制币）估价时，最容易踩 4 个坑：
1. **把挂牌价当成交价**：把 MA-Shops / 币商零售挂价当公允价值，系统性买贵 15%–25%。
2. **忽略拍行佣金与多币种汇兑**：混淆欧美拍行的落槌价（Hammer）与含佣成交价（Price Realized），漏算 18%–24% Buyer's Premium、购汇点差和代拍/转运成本。
3. **直接照搬老成交，忽视金价巨幅波动**：直接拿 1–2 年前的拍卖成交价做参考，或者粗暴地按“纯比率法”等比放大，导致金价大涨期严重高估（忽视业内公认的**溢价压缩 Premium Compression**）。
4. **心算算错克重、含金量与出价上限**：总重、成色（90% / 91.67% / 98.6%）、金衡盎司（31.1035g）与拍前最高落槌价反推全靠模型心算，极易出错。

**Vintage Gold Pricer** 用 **“标准 6 步钱币学 SOP + 零依赖 Python 确定性算账引擎 + 三层分段混合模型 + 外部权威接口联动”** 一次解决上述痛点。

---

## 核心特性

- **实时与历史金价 / 多币种汇率引擎**（免 API Key，零第三方 Python 依赖）
  - 实时抓取国际现货金价（XAU/USD）与 9 种主流货币对 CNY 汇率（USD / EUR / GBP / CHF / JPY / AUD / CAD / HKD / SGD），支持自定义购汇点差。
  - **历史成交自动对齐**：输入任意历史成交日期（如 `2024-06-15`），自动拉取成交当日的历史金价与历史汇率，剥离历史行情噪音。
- **业内三层分段混合估价模型（Tiered Valuation Model）**
  - 自动在历史成交原币下计算历史溢价率 $r_0 = \frac{P_0 - M_0}{M_0}$，并按层级精准修正：
    - **T1 近金价流通档**（$r_0 \le 15\%$）：普品索维林、公鸡、重铸杜卡特等 → 比率法 + 金价波动弹性修正。
    - **T2 半收藏/评级主力档**（$15\% < r_0 \le 100\%$）：MS62–MS64 评级机制金币 → **今日熔值 + 衰减型绝对溢价**（模拟金价大涨时的溢价压缩，避免纯比率法虚高）。
    - **T3 纯收藏/稀缺档**（$r_0 > 100\%$）：稀缺年份/高分 MS65+/Proof → 脱钩金价，近端实拍主导，熔值仅作下限安全垫。
- **正向落地成本 & 拍前反向定红线**
  - 内置 16 家海内外主流拍行/平台默认佣金预设（HA、SBP、Künker、SINCONA、NAC、Leu、Spink、Noonans、Baldwin's、Biddr、Sixbid、Taisei、MA-Shops、VCoins、eBay、国内现货）。
  - **正向算账（`landed`）**：落槌价/标价 + BP + 运费 → 汇率折算 → 可选自定义渠道附加费 → 最终到手总价、每克纯金单价与溢价率。
  - **反向出价（`max-bid`）**：输入你的心里最高到手价，直接反推出海外拍行的**最高安全落槌出价**与 90%–110% 阶梯出价表。
- **内置高密度钱币学知识库**
  - 近 30 种高频世界近代机制金币精确参数（总重、成色、AGW）与重铸版（Restrike）避坑清单（1915 奥匈杜卡特/克朗、1907–1914 法国公鸡、1935 LB 瑞士少女、1947 墨西哥 50 比索等）。
  - 评级跳级断点、PCGS/NGC/CAC/裸币横向价差、Details 瑕疵留存折价法则与高仿高危红旗清单。
- **外部数据积木无缝集成 + 优雅降级**
  - 支持接入 `pp-pcgs`（PCGS 证书验真 + Pop + 官方 APR）、`pp-numista`（全球目录规格与各年份发行量）、`pp-ebay`（90 天 IQR 去极值成交统计）。
  - 即使不安装 Go 或不配任何 API Key，核心估价流程依然 100% 开箱即用。
- **个人估价与收藏台账（`ledger.py`）**：一键记录看过的币、公允区间与买入成本，纯本地存储。

---

## 快速安装

### 方式一：通过 `skills` CLI 一键安装（推荐，支持 Antigravity / Claude Code / Codex / Cursor 等）

```bash
npx skills add atomiccn/vintage-gold-pricer
```

### 方式二：手动克隆安装

```bash
git clone https://github.com/atomiccn/vintage-gold-pricer.git
ln -s "$(pwd)/vintage-gold-pricer/skills/vintage-gold-pricer" ~/.agents/skills/vintage-gold-pricer
# 如果使用 Claude Code，也可同步软链到 ~/.claude/skills/vintage-gold-pricer
```

安装完成后，在支持 Agent Skill 的对话中直接提问即可自动触发，支持**文字、拍卖链接、裸币或评级盒照片**全形态输入：
- “帮我估一下 1911 法国 20 法郎公鸡 PCGS MS64 值多少钱？”
- “这枚 1898 英国索维林在 Künker 拍行我想控制在 ¥7,200 到手，最高能出多少欧元落槌？”
- 直接发送一张评级盒照片或 Heritage / Sixbid / MA-Shops 链接。

---

## 自定义你的个人渠道费率（`profile.json`）

为了保护隐私并适配不同藏家的代拍/转运/清关渠道，公开版默认**不加任何私人渠道费（`0% + ¥0`）**，仅含 `+0.5%` 购汇点差。

如果你有固定的海外代拍/清关费率，只需复制模板到你本机的私有配置目录（绝不影响仓库）：

```bash
mkdir -p ~/.config/vintage-gold-pricer
cp profile.example.json ~/.config/vintage-gold-pricer/profile.json
```

编辑 `~/.config/vintage-gold-pricer/profile.json`：

```json
{
  "fx_spread": 0.005,
  "channel_fee_rate": 0.0,
  "channel_fixed_cny": 0.0
}
```

- `fx_spread`：购汇点差比例（如 `0.005` 表示在实时中间价基础上 `+0.5%`）
- `channel_fee_rate`：海外结算账单总额的比例附加费（如代拍/保险/清关按总价收 3%，则填 `0.03`）
- `channel_fixed_cny`：按枚收取的固定附加费（人民币，如单枚运费/杂费填相应金额）

`coin_calc.py` 每次运行会自动加载该文件；也可以随时在命令行用 `--channel-fee-rate`、`--channel-fixed-cny` 或 `--no-profile` 临时覆盖。

---

## 可选：接入 PCGS / Numista / eBay 外部数据源

本 Skill 零 API Key 即可完整运行；若希望启用一键 PCGS 验真查 Pop 和 Numista 全年份发行量查询，可创建本地凭证文件 `~/.config/vintage-gold-pricer/credentials.env`（`chmod 600`）：

```bash
# 免费申请（2,000 次/月）：https://en.numista.com/api/index.php
NUMISTA_API_KEY="your_numista_api_key"

# 免费申请（1,000 次/天）：https://www.pcgs.com/publicapi
PCGS_API_TOKEN="your_pcgs_access_token"
```

如需进一步启用 [Printing Press](https://printingpress.dev) 原生 Go CLI（含 `ebay-pp-cli` 90 天已成交统计）：

```bash
npx -y @mvanhorn/printing-press-library install pcgs numista ebay --cli-only
```

---

## 命令行独立用法示例

`scripts/` 下的所有脚本均可脱离 Agent 独立在终端调用（仅需 Python 3.9+ 标准库）：

```bash
# 1. 查看实时国际金价与 9 大币种汇率
python3 skills/vintage-gold-pricer/scripts/market_data.py --pretty

# 2. 计算实时熔金底价（例：法国 20 法郎公鸡 6.4516g × 90%）
python3 skills/vintage-gold-pricer/scripts/coin_calc.py melt --gross-weight 6.4516 --fineness 0.900

# 3. 正向算账：德国 Künker 拍行 €700 落槌 + €30 运费 → 最终到手成本与溢价率
python3 skills/vintage-gold-pricer/scripts/coin_calc.py landed --house kunker --price 700 --shipping 30 --agw-grams 5.8064

# 4. 反向拍前定红线：目标到手 ¥6,500，倒推 Heritage Auctions 最高安全落槌出价
python3 skills/vintage-gold-pricer/scripts/coin_calc.py max-bid --house ha --target-cny 6500 --shipping 25

# 5. 三层分段模型历史成交双修正（自动查成交当日金价与汇率）
python3 skills/vintage-gold-pricer/scripts/coin_calc.py adjust-comp \
  --comp-price 660 --comp-currency USD --comp-date 2024-06-15 --agw-grams 5.8064
```

---

## 目录结构

```text
vintage-gold-pricer/
├── README.md                          # English documentation（默认）
├── README.zh-CN.md                    # 简体中文说明
├── LICENSE                            # MIT License
├── profile.example.json               # 个人渠道费率配置模板
└── skills/
    └── vintage-gold-pricer/
        ├── SKILL.md                   # 主控工作流（6步SOP + 决策报告模板）
        ├── scripts/
        │   ├── market_data.py         # 实时/历史金价与多币种汇率抓取
        │   ├── coin_calc.py           # 熔值/正向落地/反向出价/三层分段修正引擎
        │   ├── connectors.py          # PCGS / Numista / eBay 统一连接器
        │   └── ledger.py              # 本地个人估价与收藏台账
        └── references/
            ├── coin_specs.md          # 世界近代机制金币规格与重铸版避坑库
            ├── auction_houses.md      # 国内外拍行默认BP费率与多语种搜索模板
            └── grading_and_adjustments.md  # 评级断点、Details折价与高仿红旗清单
```

---

## 免责声明与协议

- 本工具输出的估价区间与出价建议仅基于公开历史成交数据与数学模型测算，**不构成投资建议或真伪担保**。高价值稀缺品种建议以权威评级机构（PCGS / NGC）及正规公开拍卖行核验为准。
- 开源协议：[MIT License](./LICENSE) — Copyright (c) 2026 **Sawyer**
