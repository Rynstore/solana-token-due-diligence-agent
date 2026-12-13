# Token Due-Diligence Memo — USD Coin (USDC)

- **Mint address:** `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`
- **Generated:** 2026-12-12T22:07:45.752665+00:00 (UTC)
- **Risk score:** 16/100 — **LOW RISK signals**

## Key numbers (each traceable to its source)

- Price: $1.00 — CoinGecko onchain data
- Price cross-check: $1.00 — DexScreener top pair
- Total liquidity reserve: $297,290,528.50 — CoinGecko
- FDV: $8,484,553,904.90 — CoinGecko
- Market cap: $69,819,613,155.96 — CoinGecko
- 24h volume: $312,892,939.55 — CoinGecko
- Solana pairs found: 30 — DexScreener
- Mint authority: BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG — Solana RPC
- Freeze authority: 7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar — Solana RPC
- Supply: 8,476,083,355 (decimals 6) — Solana RPC

## Top pools (CoinGecko onchain data)

| Pool | DEX | Reserve | 24h volume | 24h change | Created |
|---|---|---|---|---|---|
| MONERO / USDC | raydium-clmm | $883,038,251.51 | $4,243,778.85 | +0.1% | 2026-12-08T20:32:06Z |
| Stellar / USDC | raydium-clmm | $1,800,256,167.16 | $1,745,413.51 | -0.1% | 2026-12-11T09:02:44Z |
| MONERO / USDC | raydium-clmm | $5,934,398,462.21 | $331,859.43 | +0.0% | 2026-12-05T05:48:22Z |
| World / USDC | raydium-clmm | $1,997,914,697.41 | $858,763.97 | +0.0% | 2026-12-11T07:20:00Z |
| BTW / USDC | raydium-clmm | $2,253,941,563.02 | $613,094.56 | +0.2% | 2026-12-01T16:10:36Z |

## Red flags

- ⚠️ Mint authority is still live (BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG) — expected for a regulated issuer, but supply is issuer-controlled.
- ⚠️ Freeze authority is live (7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar) — expected for a regulated issuer (compliance freezes).
- ⚠️ Sell pressure: 887 sells vs 296 buys in 24h on the top DexScreener pair.

## Green flags

- ✅ Healthy liquidity: $297,290,529 total reserve (CoinGecko).
- ✅ Price agrees across CoinGecko and DexScreener (gap 0.06%).
- ✅ Listed on CoinGecko as 'usd-coin' — an established, tracked asset.

---
Data by CoinGecko (onchain data via GeckoTerminal API), DexScreener, and Solana mainnet RPC. Read-only research agent: it does not trade, sign, or custody funds. This memo is information, not financial advice.
