# Solana Token Due-Diligence Agent

A read-only research agent for Solana tokens, built for the
**Long Tail: AI Agents with CoinGecko Data** hackathon track
(Superteam Earn × CoinGecko).

Give it a token mint address. It gathers live market and onchain data,
cross-checks the numbers across independent sources, inspects the token's
mint account directly on Solana, and writes a short risk memo in which
**every figure is traceable to the data behind it** — no invented numbers.

It does not trade, sign transactions, custody funds, or ask for a private
key. Research, monitoring, and reporting only.

## What it checks

- Price, FDV, market cap, total liquidity reserve, 24h volume (CoinGecko)
- Top DEX pools: reserve, volume, 24h price change, pool age (CoinGecko)
- Independent price / liquidity / buy-sell pressure cross-check (DexScreener)
- Mint authority and freeze authority, read from the mint account itself
  (Solana RPC) — the two classic rug vectors
- Cross-source price agreement (a disagreement is itself a red flag)
- A 0–100 risk score where every flag cites the exact number that
  triggered it

Sample contrast from real runs (see `examples/`):

| Token | Risk score | Verdict |
|---|---|---|
| USDC (`EPjFWdd5…Dt1v`) | 16/100 | LOW RISK signals |
| A minutes-old pump.fun token | 45/100 | HIGH RISK signals |

## Setup

Requirements: Python 3.10+. **No dependencies to install** — standard
library only.

```bash
git clone <this-repo>
cd agent-riset-token
python3 agent.py EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
```

That works with zero configuration: the agent uses CoinGecko's free
onchain data host (GeckoTerminal API), the DexScreener public API, and
Solana's public mainnet RPC.

Optional configuration (copy `.env.example` to `.env` and export the
variables, or set them in your shell):

```bash
export COINGECKO_API_KEY="..."   # CoinGecko Analyst/Lite key (hackathon key works)
export SOLANA_RPC_URL="https://api.mainnet-beta.solana.com"
python3 agent.py <MINT_ADDRESS> --out memo.md
python3 agent.py <ADDR1> <ADDR2>          # brief for several tokens
python3 agent.py <MINT_ADDRESS> --json    # raw structured output
```

Never commit a real API key. `.env.example` contains placeholders only.

## How CoinGecko API is used

CoinGecko data is the core of the product, not decoration:

- **Token info** — `GET /networks/solana/tokens/{address}`: name, symbol,
  decimals, CoinGecko coin id (listed vs onchain-only), price, FDV,
  market cap, total liquidity reserve, total supply, 24h volume.
- **Top pools** — `GET /networks/solana/tokens/{address}/pools`: pool
  reserve, 24h volume, 24h price change, pool creation time, transactions.
  Pool age and reserve drive the liquidity/early-risk rules.
- With `COINGECKO_API_KEY` set, the same onchain endpoints are called
  through CoinGecko's Pro API host (`pro-api.coingecko.com/api/v3/onchain`)
  with the `x-cg-pro-api-key` header — this is where the complimentary
  hackathon Analyst key plugs in for higher limits. Without a key, the
  free GeckoTerminal host serves the same CoinGecko onchain data.

Every number in the memo is labelled with its source, and CoinGecko data
is attributed in the memo footer, per the CoinGecko attribution guide.

## How Solana is used

The agent reads Solana onchain state directly via JSON-RPC
`getAccountInfo` on the token's mint account (public mainnet RPC by
default, configurable via `SOLANA_RPC_URL`), then parses the SPL Mint
layout itself to extract:

- **Mint authority** — live authority means supply can be inflated.
- **Freeze authority** — live authority means holder accounts can be frozen.
- Decimals and total supply, verified against the market-data sources.

This is meaningful Solana integration (onchain data), while staying
strictly read-only: no wallet connection, no signing, no transactions.

## Risk scoring

Rules are deliberately simple and auditable — each flag prints the number
behind it. Signals include liquidity depth, live mint/freeze authority
(weighted less for CoinGecko-listed, deep-liquidity assets such as
regulated stablecoins, where issuer authorities are the normal operating
model), pool age for small tokens, sharp 24h moves, buy/sell pressure,
cross-source price disagreement, and listed-vs-onchain-only status.
Fetch failures are reported in a "Data gaps" section instead of being
silently treated as safe.

## Screenshots

![One command](screenshots/3-one-command.png)

![USDC memo — 16/100, LOW RISK signals](screenshots/1-usdc-low-risk.png)

![Minutes-old token memo — 45/100, HIGH RISK signals](screenshots/2-new-token-high-risk.png)

## Built during the hackathon

Built from scratch during the Long Tail hackathon window (1–15 Dec 2026).
No pre-existing project is being re-entered.

## Disclaimer

Information only, not financial advice. Risk signals are heuristics over
public data; always do your own research.

Data by CoinGecko, DexScreener, and Solana mainnet RPC.
