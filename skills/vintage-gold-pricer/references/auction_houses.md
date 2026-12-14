# 国内外渠道特征、佣金表与多源定向搜索模板（auction_houses.md）

## 1. 信息可信度分级（黄金铁律：严禁把挂牌价当成交价）

搜索可比行情（Comps）时，严格按以下优先级采信与标注：

1. **一级锚点（强证据：真实已成交拍卖记录）**
   - **美国顶级钱币拍行**：Heritage Auctions (`coins.ha.com`)、Stack's Bowers (`auctions.stacksbowers.com`) —— **注意页面显示价格通常已含 Buyer's Premium（Price Realized）**，务必核对页面是否标注 `Includes BP`。
   - **欧洲权威钱币拍行与聚合库**：CoinArchives (`coinarchives.com`)、acsearch (`acsearch.info`)、Sixbid Archive (`sixbid-coin-archive.com`)、NumisBids (`numisbids.com`)、Biddr (`biddr.com`) —— **注意欧洲拍行归档页多数显示的是落槌价（Hammer Price），未含 18%–24% 买家佣金**！算账前必须确认是否含 BP。
   - **PCGS 官方 APR**：通过 `connectors.py pcgs-apr <cert>` 或 `pcgs-pp-cli` 拉取。
   - **亚洲/中文公开实拍**：首席收藏 (`shouxi.com`) 拍卖成交库、中国嘉德、北京诚轩、SBP 香港专场、麦稀奇/华夏古泉已结拍成交记录。
2. **二级锚点（中证据：活跃二级市场已成交）**
   - **eBay Sold Listings**：优先用 `connectors.py ebay-comp "<query>"`（自动 90 天 IQR 去极值）；若手工搜，只认绿色已成交（Sold），警惕 Best Offer Accepted（真实成交低于划线价）。
   - **线上竞买结拍价**：扣除明显刷单/极端异常值后的历史结拍记录。
3. **三级参考（弱证据：仅作零售上限天花板，绝不可直接当公允估价！）**
   - **MA-Shops (`ma-shops.com`) / VCoins (`vcoins.com`)**：全球币商现货一口价挂牌，通常比拍卖实拍含佣价高 **10%–25%**（可视为“立刻能买到的零售天花板”）。
   - **币商零售/闲鱼/二手平台挂价**：通常含 10%–20% 议价空间或库存溢价，只作对照不作锚点。

---

## 2. 主流拍行默认费率与海外落地成本口径

> 通用海外落地成本公式：
> `最终到手总成本(CNY) = (海外账单总额 × 购汇汇率) × (1 + 个人渠道比例费率) + 单枚固定附加费(CNY)`
>
> 公开默认不加私人渠道费（`0% + ¥0`），购汇汇率默认按 `实时中间价 × 1.005`（+0.5% 换汇点差）。用户可在 `~/.config/vintage-gold-pricer/profile.json` 中自定义自己的代拍/转运/清关费率，或在命令行传 `--channel-fee-rate` 与 `--channel-fixed-cny`。

| 拍行 / 平台 | 脚本 `--house` 参数 | 默认币种 | 常见买家佣金 (BP) | 最低 BP | 备注与实操提示 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Heritage Auctions | `ha` | USD | 20% | $29 | 归档 Price Realized 已含 BP；注意国际运费/保险 |
| Stack's Bowers | `sbp` | USD | 20% | $20 | 部分世界币/香港专场 20%–22.5%；归档含 BP |
| Künker (德国) | `kunker` | EUR | ~23% | 0 | 欧盟外出口通常免 VAT，不同场次 BP 在 20%–23% 浮动，归档多为 Hammer |
| SINCONA / NAC / Leu (瑞士) | `sincona` / `nac` / `leu` | CHF | 20%–22.5% | 0 | 在线竞拍常加收 2%–2.5% 平台费；归档多为 Hammer |
| Spink / Baldwin's (英国) | `spink` / `baldwins` | GBP | 20% | 0 | 伦敦老牌拍行，英国索维林/英联邦币主战场 |
| Noonans Mayfair (英国) | `noonans` | GBP | 24% | 0 | 佣金偏高，反算最高落槌价时务必注意 |
| Biddr / Sixbid 中小拍行 | `biddr` / `sixbid` | EUR | 18%–22% | 0 | 逐场核对 Terms & Conditions，部分含在线加价 2%–3% |
| 日本泰星 Taisei | `taisei` | JPY | 16.5% | 0 | 日本明治/大正金币与亚洲机制币重要源头 |
| MA-Shops / VCoins / eBay | `mashops` / `vcoins` / `ebay` | EUR/USD | 0% | 0 | 一口价无 BP，需计入运费与潜在税费 |
| 国内现货/平台 | `domestic` | CNY | 0% | 0 | 人民币直购，无海外渠道费（国内大拍另算 10%–15% 佣金） |

---

## 3. 高效多源定向搜索语法模板

使用网页检索查可比成交时，按下面组合并行发出 3–4 条精准查询（务必带**年份 + 国家/币种 + 评级公司与分数**）：

1. **美国大拍（HA + SBP）**：
   `site:coins.ha.com OR site:auctions.stacksbowers.com "<Year> <Country> <Denomination>" "<PCGS/NGC Grade>"`
2. **欧洲拍行归档（acsearch + CoinArchives + Sixbid + Biddr）**：
   `site:acsearch.info OR site:coinarchives.com OR site:sixbid-coin-archive.com OR site:biddr.com "<Year> <Country/Keyword>" "<Denomination>" gold`
3. **全球币商现货天花板（MA-Shops + VCoins + Numista 参考）**：
   `site:ma-shops.com OR site:vcoins.com "<Year> <Country> <Denomination>" gold`
4. **国内行情（首席收藏 + 华夏/麦稀奇/中文成交）**：
   `"<中文币名/年份>" "<PCGS/NGC/分数>" 成交 OR 落槌 OR 首席收藏 OR 麦稀奇`

### 常见多语种搜索关键词对照（欧洲拍行必用）
- 法国 20 法郎公鸡：`20 Francs` / `Coq` / `Rooster` / `Marianne`
- 英国索维林：`Sovereign` / `Victoria` / `Edward VII` / `George V` + 厂标 `S`/`M`/`P`/`C`
- 德国 20 马克：`20 Mark` / `Preussen` / `Bayern` / `Sachsen` / `Hamburg` / `Württemberg` / `Kaiserreich`
- 沙俄 5/10 卢布：`5 Rubel` / `10 Rubel` / `5 Roubles` / `10 Roubles` / `Nikolaus II` / `Nicholas II`
- 奥匈：`Dukat` / `Ducat` / `20 Kronen` / `100 Kronen` / `Corona` / `Franz Joseph`
- 瑞士少女：`20 Franken` / `Vreneli` / `Helvetia`
- 日本明治：`Japan` / `Meiji` + `Yen` (`5 Yen`, `10 Yen`, `20 Yen`) + `M3`/`M30` 等年号（明治 N 年 = `1867 + N`）
