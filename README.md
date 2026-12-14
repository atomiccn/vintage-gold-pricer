# Vintage Gold Pricer

> **by Sawyer** · An evidence-driven AI Agent Skill for systematic research, verification, and deterministic valuation of classic world milled gold coins (19th–20th century Europe, US Pre-1933, Japan Meiji/Taisho, Latin America, and British Commonwealth).

<p align="center">
  <strong>English</strong> | <a href="./README.zh-CN.md">简体中文</a>
</p>

---

## Why This Skill?

General-purpose LLMs routinely make four expensive mistakes when pricing vintage milled gold coins:
1. **Confusing Asking Prices with Realized Prices**: Treating MA-Shops or dealer retail listings as fair market value, systematically overpaying by 15%–25%.
2. **Missing Auction Fees & Multi-Currency FX**: Mixing up European hammer prices vs. US prices realized (which already include 20%–24% Buyer's Premium), and ignoring FX spreads, shipping, or cross-border intermediary costs.
3. **Ignoring Gold Spot Shifts & Premium Compression**: Copy-pasting 1–2 year old auction results directly, or naively scaling old prices by a flat percentage over today's spot gold—which severely overvalues semi-numismatic coins during gold bull runs.
4. **Mental Math Errors**: Miscalculating actual gold weight (AGW), troy ounce conversions (`31.1034768 g/oz`), and reverse maximum hammer bids before an auction.

**Vintage Gold Pricer** combines a **standardized 6-step numismatic workflow**, **zero-dependency Python deterministic calculators**, an **industry-standard 3-tier hybrid valuation model**, and **optional live API connectors (PCGS / Numista / eBay)** into one clean, portable Agent Skill.

---

## Key Features

- **Live & Historical Gold Spot + Multi-Currency FX Engine** (zero API keys, Python stdlib only)
  - Fetches live XAU/USD spot gold and 9 major currency pairs (`USD / EUR / GBP / CHF / JPY / AUD / CAD / HKD / SGD` against `CNY`) with configurable FX spread and 15-minute local caching.
  - **Historical Spot & FX Alignment**: Pass any historical auction date (e.g., `2024-06-15`) to automatically retrieve the exact historical gold price and exchange rate on that date.
- **3-Tier Hybrid Valuation Model (Industry Best Practice)**
  - Computes the historical percentage premium $r_0 = \frac{P_0 - M_0}{M_0}$ in the **original sale currency** to separate metal moves from currency noise, then automatically routes the coin into one of three tiers:
    - **Tier 1 — Bullion-Driven** ($r_0 \le 15\%$): Common-date Sovereigns, Roosters, 1915 Austrian Restrikes → Percentage-based adjustment with mild elasticity compression during spot rallies.
    - **Tier 2 — Semi-Numismatic Core** ($15\% < r_0 \le 100\%$): Certified MS62–MS64 classic world gold → **Live Melt Floor + Damped Absolute Premium** ($\lambda \in [0.70, 1.0]$), accurately reflecting real-world *Premium Compression* when gold surges.
    - **Tier 3 — Numismatic / Rare** ($r_0 > 100\%$): Key dates, MS65+, Proof, major rarities → Decoupled from daily spot gold; anchored on recent realized comps with live melt as a downside floor.
- **Forward Landed Cost & Reverse Max-Bid Calculator**
  - Built-in presets for 16 major auction houses & marketplaces (`Heritage`, `Stack's Bowers`, `Künker`, `SINCONA`, `NAC`, `Leu`, `Spink`, `Noonans`, `Baldwin's`, `Biddr`, `Sixbid`, `Taisei`, `MA-Shops`, `VCoins`, `eBay`, and domestic retail).
  - **Forward (`landed`)**: Hammer/asking price + Buyer's Premium + shipping → FX conversion → optional custom forwarding/intermediary fees → final landed cost, cost per fine gram, and premium over melt.
  - **Reverse (`max-bid`)**: Enter your maximum target landed budget and instantly compute your **exact safe maximum hammer bid** in the auction's native currency, plus a 90%–110% bid ladder.
- **Built-In Curated Numismatic Reference Library**
  - Exact gross weight, fineness, and AGW specifications for ~30 high-frequency classic world gold series—plus **Official Restrike alerts** (1915 Austrian Ducats/Coronas, 1907–1914 French Rooster Pinay restrikes, 1935 LB Swiss Vreneli, 1947 Mexican 50 Pesos).
  - Condition jump thresholds (AU58 sweet spot, MS63–MS65+ cliffs), PCGS vs. NGC vs. Raw spreads, CAC premiums, **Details-grade premium retention ratios**, and high-counterfeit red flags (US Incuse Indians, German Hausmann counterfeits, etc.).
- **Pluggable External Connectors with Graceful Fallback**
  - Seamlessly integrates with `pp-pcgs` (cert lookup, Pop reports, official APR), `pp-numista` (catalog specs & mintages), and `pp-ebay` (90-day IQR-trimmed sold comps).
  - Works 100% out of the box with **zero API keys and no Go toolchain required**.
- **Personal Valuation & Collection Ledger (`ledger.py`)**: Local JSON tracking for researched coins, watchlists, and purchase costs.

---

## Installation

### Option 1: One-Line Install via `skills` CLI (Recommended)

Works across Antigravity, Claude Code, Codex, Cursor, and other Agent Skills-compatible tools:

```bash
npx skills add atomiccn/vintage-gold-pricer
```

### Option 2: Manual Git Clone

```bash
git clone https://github.com/atomiccn/vintage-gold-pricer.git
ln -s "$(pwd)/vintage-gold-pricer/skills/vintage-gold-pricer" ~/.agents/skills/vintage-gold-pricer
# Optional for Claude Code:
# ln -s "$(pwd)/vintage-gold-pricer/skills/vintage-gold-pricer" ~/.claude/skills/vintage-gold-pricer
```

Once installed, ask your agent naturally using **text, auction URLs, or coin/slab photos**:
- *"What's a fair price for a 1911 France 20 Francs Rooster in PCGS MS64?"*
- *"If my target landed budget is ¥7,200, what is my max hammer bid in EUR at Künker?"*
- Drop a slab photo or a Heritage / Sixbid / MA-Shops lot URL directly into the chat.

---

## Customizing Your Own Channel Fees (`profile.json`)

Out of the box, `vintage-gold-pricer` applies **zero extra intermediary fees (`0% + ¥0`)** and a default `+0.5%` FX conversion spread.

If you use a cross-border bidding agent, freight forwarder, or customs channel with fixed percentage/per-coin fees, keep those settings private on your own machine by copying `profile.example.json`:

```bash
mkdir -p ~/.config/vintage-gold-pricer
cp profile.example.json ~/.config/vintage-gold-pricer/profile.json
```

Edit `~/.config/vintage-gold-pricer/profile.json`:

```json
{
  "fx_spread": 0.005,
  "channel_fee_rate": 0.0,
  "channel_fixed_cny": 0.0
}
```

- `fx_spread`: Bank/payment FX markup over mid-market rate (e.g., `0.005` = +0.5%).
- `channel_fee_rate`: Percentage intermediary/customs fee on the overseas invoice total (e.g., `0.03` = 3%).
- `channel_fixed_cny`: Flat per-coin handling/shipping surcharge in CNY.

`coin_calc.py` automatically loads this file when present, and you can override any field per command with `--channel-fee-rate`, `--channel-fixed-cny`, or `--no-profile`.

---

## Optional: Connecting PCGS, Numista & eBay APIs

No API keys are required to start. To unlock direct PCGS cert verification / Pop data and Numista catalog lookups (without needing Go), create `~/.config/vintage-gold-pricer/credentials.env` (`chmod 600`):

```bash
# Free tier (2,000 calls/month): https://en.numista.com/api/index.php
NUMISTA_API_KEY="your_numista_api_key"

# Free tier (1,000 calls/day): https://www.pcgs.com/publicapi
PCGS_API_TOKEN="your_pcgs_access_token"
```

If you also want the full [Printing Press](https://printingpress.dev) Go CLIs (including `ebay-pp-cli` 90-day IQR-trimmed sold comps):

```bash
npx -y @mvanhorn/printing-press-library install pcgs numista ebay --cli-only
```

---

## Standalone CLI Examples

Every script under `scripts/` works directly from the terminal using Python 3.9+ standard library only:

```bash
# 1. Live spot gold & 9-currency FX snapshot
python3 skills/vintage-gold-pricer/scripts/market_data.py --pretty

# 2. Live melt floor (e.g. France 20 Francs Rooster: 6.4516g @ 90% fine)
python3 skills/vintage-gold-pricer/scripts/coin_calc.py melt --gross-weight 6.4516 --fineness 0.900

# 3. Forward landed cost: Künker €700 hammer + €30 shipping
python3 skills/vintage-gold-pricer/scripts/coin_calc.py landed --house kunker --price 700 --shipping 30 --agw-grams 5.8064

# 4. Reverse max hammer bid at Heritage Auctions for a ¥6,500 target budget
python3 skills/vintage-gold-pricer/scripts/coin_calc.py max-bid --house ha --target-cny 6500 --shipping 25

# 5. 3-tier historical comp adjustment (auto-fetches historical gold & FX for 2024-06-15)
python3 skills/vintage-gold-pricer/scripts/coin_calc.py adjust-comp \
  --comp-price 660 --comp-currency USD --comp-date 2024-06-15 --agw-grams 5.8064
```

---

## Repository Layout

```text
vintage-gold-pricer/
├── README.md                               # English documentation (default)
├── README.zh-CN.md                         # 简体中文说明
├── LICENSE                                 # MIT License
├── profile.example.json                    # Template for personal channel fee profile
└── skills/
    └── vintage-gold-pricer/
        ├── SKILL.md                        # Core 6-step valuation SOP & output template
        ├── scripts/
        │   ├── market_data.py              # Live & historical gold spot + multi-FX fetcher
        │   ├── coin_calc.py                # Melt, landed cost, reverse max-bid, 3-tier model
        │   ├── connectors.py               # Unified PCGS / Numista / eBay connector
        │   └── ledger.py                   # Local personal valuation & collection ledger
        └── references/
            ├── coin_specs.md               # Classic world gold specs & restrike alerts
            ├── auction_houses.md           # Auction house BP presets & search templates
            └── grading_and_adjustments.md  # Grade cliffs, Details discounts & red flags
```

---

## Disclaimer & License

- Valuations and bid ceilings generated by this skill are based on public historical data and quantitative models for **informational purposes only**. They do not constitute financial advice or authenticity guarantees. Always verify high-value coins through established third-party grading services (PCGS / NGC) and reputable auction houses.
- Licensed under the [MIT License](./LICENSE) — Copyright (c) 2026 **Sawyer**.
