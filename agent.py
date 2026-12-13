#!/usr/bin/env python3
"""Token Due-Diligence Agent for Solana (read-only).

Give it a Solana token mint address. The agent gathers live market and
onchain data, cross-checks the numbers across sources, and writes a short
risk memo in which every figure is traceable to the data behind it.

Data sources
------------
- CoinGecko onchain data (GeckoTerminal API, CoinGecko's onchain API):
  token info, price, FDV, total liquidity reserve, top pools.
  If COINGECKO_API_KEY is set (e.g. the hackathon Analyst key), the same
  onchain endpoints are called through CoinGecko's Pro API host instead.
- DexScreener public API: independent cross-check of price / liquidity /
  volume / buy-sell pressure.
- Solana mainnet RPC (public): mint account inspection — mint authority,
  freeze authority, decimals, supply. This is the Solana integration:
  the agent reads Solana onchain state directly. It never signs, never
  trades, and never asks for a private key.

Usage
-----
    python3 agent.py <TOKEN_MINT_ADDRESS>
    python3 agent.py <TOKEN_MINT_ADDRESS> --json
    python3 agent.py --watch <ADDR1> <ADDR2> ...   # brief for several tokens

Environment (all optional, see .env.example)
--------------------------------------------
    COINGECKO_API_KEY   CoinGecko API key (Analyst/Lite). Without it the
                        free GeckoTerminal host is used.
    SOLANA_RPC_URL      Solana RPC endpoint (default: public mainnet-beta).

Python 3.10+ standard library only. No dependencies to install.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import struct
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

GT_FREE = "https://api.geckoterminal.com/api/v2"
CG_PRO = "https://pro-api.coingecko.com/api/v3/onchain"
DEXSCREENER = "https://api.dexscreener.com/latest/dex/tokens"
DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
UA = {"User-Agent": "solana-token-dd-agent/1.0 (+https://superteam.fun/earn)"}
TIMEOUT = 20


# --------------------------------------------------------------------------
# HTTP helpers
# --------------------------------------------------------------------------

def http_json(url: str, headers: dict | None = None, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode())


def safe(fn, *args, **kwargs):
    """Run a fetch; return (value, error_string). Never raises."""
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:  # network, HTTP, JSON — all reported, not hidden
        return None, f"{type(exc).__name__}: {exc}"


# --------------------------------------------------------------------------
# CoinGecko onchain data (core data source)
# --------------------------------------------------------------------------

def coingecko_base() -> tuple[str, dict, str]:
    """Return (base_url, headers, label) for CoinGecko onchain endpoints."""
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if key:
        return CG_PRO, {"x-cg-pro-api-key": key}, "CoinGecko Pro API (onchain)"
    return GT_FREE, {}, "CoinGecko onchain data via GeckoTerminal API (free)"


def fetch_coingecko_token(address: str) -> dict:
    base, headers, label = coingecko_base()
    url = f"{base}/networks/solana/tokens/{address}"
    body = http_json(url, headers={**headers, "Accept": "application/json"})
    attrs = (body.get("data") or {}).get("attributes") or {}
    return {
        "source": label,
        "url": url,
        "name": attrs.get("name"),
        "symbol": attrs.get("symbol"),
        "decimals": attrs.get("decimals"),
        "coingecko_coin_id": attrs.get("coingecko_coin_id"),
        "price_usd": _f(attrs.get("price_usd")),
        "fdv_usd": _f(attrs.get("fdv_usd")),
        "market_cap_usd": _f(attrs.get("market_cap_usd")),
        "total_liquidity_usd": _f(attrs.get("total_reserve_in_usd")),
        "total_supply": _f(attrs.get("normalized_total_supply")),
        "volume_24h_usd": _f((attrs.get("volume_usd") or {}).get("h24")),
    }


def fetch_coingecko_pools(address: str, limit: int = 5) -> dict:
    base, headers, label = coingecko_base()
    url = f"{base}/networks/solana/tokens/{address}/pools?page=1"
    body = http_json(url, headers={**headers, "Accept": "application/json"})
    pools = []
    for item in (body.get("data") or [])[:limit]:
        a = item.get("attributes") or {}
        pools.append({
            "name": a.get("name"),
            "address": a.get("address"),
            "dex": ((item.get("relationships") or {}).get("dex") or {})
                   .get("data", {}).get("id"),
            "reserve_usd": _f(a.get("reserve_in_usd")),
            "volume_24h_usd": _f((a.get("volume_usd") or {}).get("h24")),
            "price_change_24h_pct": _f((a.get("price_change_percentage") or {}).get("h24")),
            "created_at": a.get("pool_created_at"),
            "txns_24h": (a.get("transactions") or {}).get("h24"),
        })
    return {"source": label, "url": url, "pools": pools}


# --------------------------------------------------------------------------
# DexScreener cross-check
# --------------------------------------------------------------------------

def fetch_dexscreener(address: str) -> dict:
    url = f"{DEXSCREENER}/{address}"
    body = http_json(url)
    pairs = [p for p in (body.get("pairs") or []) if p.get("chainId") == "solana"]
    pairs.sort(key=lambda p: (p.get("liquidity") or {}).get("usd") or 0, reverse=True)
    top = pairs[0] if pairs else None
    out = {"source": "DexScreener public API", "url": url, "pair_count": len(pairs)}
    if top:
        out.update({
            "top_pair": top.get("pairAddress"),
            "dex": top.get("dexId"),
            "price_usd": _f(top.get("priceUsd")),
            "liquidity_usd": _f((top.get("liquidity") or {}).get("usd")),
            "volume_24h_usd": _f((top.get("volume") or {}).get("h24")),
            "price_change_24h_pct": _f((top.get("priceChange") or {}).get("h24")),
            "fdv_usd": _f(top.get("fdv")),
            "market_cap_usd": _f(top.get("marketCap")),
            "pair_created_at": top.get("pairCreatedAt"),
            "txns_24h": (top.get("txns") or {}).get("h24"),
        })
    return out


# --------------------------------------------------------------------------
# Solana onchain state (mint account via public RPC, read-only)
# --------------------------------------------------------------------------

def fetch_solana_mint(address: str) -> dict:
    rpc = os.environ.get("SOLANA_RPC_URL", DEFAULT_RPC).strip() or DEFAULT_RPC
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
        "params": [address, {"encoding": "base64"}],
    }
    try:
        body = http_json(rpc, payload=payload)
    except Exception:
        body = http_json(rpc, payload=payload)  # public RPC is flaky: one retry
    value = (body.get("result") or {}).get("value")
    out = {"source": f"Solana RPC getAccountInfo ({rpc})", "rpc": rpc}
    if not value:
        out["exists"] = False
        return out
    raw = base64.b64decode(value["data"][0])
    out["exists"] = True
    out["owner_program"] = value.get("owner")
    # SPL Mint layout: mint_authority COption<Pubkey> (4 + 32 bytes),
    # supply u64, decimals u8, is_initialized bool,
    # freeze_authority COption<Pubkey> (4 + 32 bytes).
    if len(raw) >= 82:
        mint_auth = _coption_pubkey(raw, 0)
        supply = struct.unpack_from("<Q", raw, 36)[0]
        decimals = raw[44]
        freeze_auth = _coption_pubkey(raw, 46)
        out.update({
            "mint_authority": mint_auth,      # None = renounced (safer)
            "freeze_authority": freeze_auth,  # None = cannot freeze (safer)
            "decimals": decimals,
            "supply_raw": supply,
            "supply": supply / (10 ** decimals) if decimals is not None else None,
        })
    return out


def _coption_pubkey(raw: bytes, offset: int) -> str | None:
    tag = struct.unpack_from("<I", raw, offset)[0]
    if tag == 0:
        return None
    return _b58encode(raw[offset + 4: offset + 36])


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58encode(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    chars = ""
    while n > 0:
        n, r = divmod(n, 58)
        chars = _B58[r] + chars
    pad = len(data) - len(data.lstrip(b"\x00"))
    return "1" * pad + chars


# --------------------------------------------------------------------------
# Risk scoring — every flag cites the number that triggered it
# --------------------------------------------------------------------------

def assess(cg: dict | None, pools: dict | None, dex: dict | None,
           mint: dict | None) -> tuple[int, list[str], list[str]]:
    """Return (risk_score 0-100 higher=riskier, red_flags, green_flags)."""
    score, red, green = 0, [], []

    liquidity = (cg or {}).get("total_liquidity_usd") or (dex or {}).get("liquidity_usd")
    if liquidity is None:
        pool_reserves = [p.get("reserve_usd") for p in ((pools or {}).get("pools") or [])]
        pool_reserves = [v for v in pool_reserves if v]
        if pool_reserves:
            liquidity = sum(pool_reserves)
    if liquidity is None:
        score += 25
        red.append("No liquidity data found on CoinGecko/DexScreener — token may be illiquid or unlisted.")
    elif liquidity < 1_000:
        score += 35
        red.append(f"Liquidity is only ${liquidity:,.0f} — a single small sell can crash the price.")
    elif liquidity < 10_000:
        score += 25
        red.append(f"Thin liquidity: ${liquidity:,.0f} total reserve.")
    elif liquidity < 100_000:
        score += 12
        red.append(f"Modest liquidity: ${liquidity:,.0f} total reserve.")
    else:
        green.append(f"Healthy liquidity: ${liquidity:,.0f} total reserve (CoinGecko).")

    if mint:
        if not mint.get("exists"):
            score += 40
            red.append("Mint account not found on Solana mainnet — wrong address or not a token mint.")
        else:
            # For a CoinGecko-listed asset with deep liquidity (e.g. a
            # regulated stablecoin) live authorities are the issuer's normal
            # operating model, so they weigh far less than for a new token.
            established = bool((cg or {}).get("coingecko_coin_id")) and (liquidity or 0) > 10_000_000
            if mint.get("mint_authority"):
                score += 5 if established else 20
                note = (" — expected for a regulated issuer, but supply is issuer-controlled."
                        if established else " — supply can be inflated at any time.")
                red.append(f"Mint authority is still live ({mint['mint_authority']}){note}")
            else:
                green.append("Mint authority renounced — supply cannot be inflated.")
            if mint.get("freeze_authority"):
                score += 3 if established else 15
                note = (" — expected for a regulated issuer (compliance freezes)."
                        if established else " — holder accounts can be frozen.")
                red.append(f"Freeze authority is live ({mint['freeze_authority']}){note}")
            else:
                green.append("No freeze authority — accounts cannot be frozen.")

    pool_list = (pools or {}).get("pools") or []
    # Pool-age risk matters for small tokens; for deep-liquidity listed
    # assets a new pool is normal market making, not a rug signal.
    if pool_list and (liquidity is None or liquidity < 1_000_000):
        newest = max((p.get("created_at") or "" for p in pool_list), default="")
        age_days = _age_days(newest)
        if age_days is not None and age_days < 1:
            score += 15
            red.append(f"Newest top pool is under a day old (created {newest}) — very early, high rug risk window.")
        elif age_days is not None and age_days < 7:
            score += 8
            red.append(f"Newest top pool is {age_days:.0f} days old — still in the early high-risk window.")
        elif age_days is not None:
            green.append(f"Top pools have history (newest of top {len(pool_list)} is {age_days:.0f} days old).")

    change = None
    if pool_list:
        change = pool_list[0].get("price_change_24h_pct")
    if change is None:
        change = (dex or {}).get("price_change_24h_pct")
    if change is not None:
        if change <= -50:
            score += 15
            red.append(f"Price down {abs(change):.1f}% in 24h — sharp sell-off in progress.")
        elif change >= 200:
            score += 10
            red.append(f"Price up {change:.0f}% in 24h — parabolic move, late buyers often get dumped on.")

    txns = (dex or {}).get("txns_24h") or {}
    buys, sells = txns.get("buys"), txns.get("sells")
    if buys is not None and sells is not None and (buys + sells) > 0:
        sell_share = sells / (buys + sells)
        if sell_share > 0.65:
            score += 8
            red.append(f"Sell pressure: {sells} sells vs {buys} buys in 24h on the top DexScreener pair.")
        elif sell_share < 0.4:
            green.append(f"Buy pressure: {buys} buys vs {sells} sells in 24h on the top DexScreener pair.")

    # Cross-source price agreement = grounded data, disagreement = warning.
    p_cg, p_dex = (cg or {}).get("price_usd"), (dex or {}).get("price_usd")
    if p_cg and p_dex:
        gap = abs(p_cg - p_dex) / max(p_cg, p_dex) * 100
        if gap > 5:
            score += 10
            red.append(f"Price disagreement across sources: CoinGecko ${p_cg:.6g} vs DexScreener ${p_dex:.6g} ({gap:.1f}% gap).")
        else:
            green.append(f"Price agrees across CoinGecko and DexScreener (gap {gap:.2f}%).")

    if (cg or {}).get("coingecko_coin_id"):
        green.append(f"Listed on CoinGecko as '{cg['coingecko_coin_id']}' — an established, tracked asset.")
    else:
        score += 5
        red.append("Not a listed CoinGecko coin (onchain-only token) — less third-party scrutiny.")

    return min(score, 100), red, green


def verdict(score: int) -> str:
    if score < 20:
        return "LOW RISK signals"
    if score < 45:
        return "MEDIUM RISK signals"
    if score < 70:
        return "HIGH RISK signals"
    return "EXTREME RISK signals"


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def research(address: str) -> dict:
    cg, cg_err = safe(fetch_coingecko_token, address)
    pools, pools_err = safe(fetch_coingecko_pools, address)
    dex, dex_err = safe(fetch_dexscreener, address)
    mint, mint_err = safe(fetch_solana_mint, address)
    score, red, green = assess(cg, pools, dex, mint)
    return {
        "address": address,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "risk_score": score,
        "verdict": verdict(score),
        "red_flags": red,
        "green_flags": green,
        "coingecko": cg, "coingecko_error": cg_err,
        "coingecko_pools": pools, "coingecko_pools_error": pools_err,
        "dexscreener": dex, "dexscreener_error": dex_err,
        "solana_mint": mint, "solana_mint_error": mint_err,
    }


def render_memo(r: dict) -> str:
    cg, dex, mint = r["coingecko"] or {}, r["dexscreener"] or {}, r["solana_mint"] or {}
    name = cg.get("name") or "Unknown token"
    symbol = cg.get("symbol") or "?"
    lines = [
        f"# Token Due-Diligence Memo — {name} ({symbol})",
        "",
        f"- **Mint address:** `{r['address']}`",
        f"- **Generated:** {r['generated_at']} (UTC)",
        f"- **Risk score:** {r['risk_score']}/100 — **{r['verdict']}**",
        "",
        "## Key numbers (each traceable to its source)",
        "",
        f"- Price: {_usd(cg.get('price_usd'))} — CoinGecko onchain data",
        f"- Price cross-check: {_usd(dex.get('price_usd'))} — DexScreener top pair",
        f"- Total liquidity reserve: {_usd(cg.get('total_liquidity_usd'))} — CoinGecko",
        f"- FDV: {_usd(cg.get('fdv_usd'))} — CoinGecko",
        f"- Market cap: {_usd(cg.get('market_cap_usd'))} — CoinGecko",
        f"- 24h volume: {_usd(cg.get('volume_24h_usd'))} — CoinGecko",
        f"- Solana pairs found: {dex.get('pair_count', 'n/a')} — DexScreener",
        f"- Mint authority: {_authority(mint, 'mint_authority')} — Solana RPC",
        f"- Freeze authority: {_authority(mint, 'freeze_authority')} — Solana RPC",
        f"- Supply: {_num(mint.get('supply'))} (decimals {mint.get('decimals', 'n/a')}) — Solana RPC",
        "",
        "## Top pools (CoinGecko onchain data)",
        "",
    ]
    pool_list = (r["coingecko_pools"] or {}).get("pools") or []
    if pool_list:
        lines.append("| Pool | DEX | Reserve | 24h volume | 24h change | Created |")
        lines.append("|---|---|---|---|---|---|")
        for p in pool_list:
            chg = p.get("price_change_24h_pct")
            lines.append(
                f"| {p.get('name')} | {p.get('dex')} | {_usd(p.get('reserve_usd'))} "
                f"| {_usd(p.get('volume_24h_usd'))} "
                f"| {f'{chg:+.1f}%' if chg is not None else 'n/a'} "
                f"| {p.get('created_at') or 'n/a'} |"
            )
    else:
        lines.append("_No pools returned._")
    lines += ["", "## Red flags", ""]
    lines += [f"- ⚠️ {f}" for f in r["red_flags"]] or ["- None detected by the current rules."]
    lines += ["", "## Green flags", ""]
    lines += [f"- ✅ {f}" for f in r["green_flags"]] or ["- None detected by the current rules."]
    errors = [(k, r[k]) for k in
              ("coingecko_error", "coingecko_pools_error", "dexscreener_error", "solana_mint_error")
              if r.get(k)]
    if errors:
        lines += ["", "## Data gaps (fetch errors, reported honestly)", ""]
        lines += [f"- {k}: {v}" for k, v in errors]
    lines += [
        "",
        "---",
        "Data by CoinGecko (onchain data via GeckoTerminal API), DexScreener, "
        "and Solana mainnet RPC. Read-only research agent: it does not trade, "
        "sign, or custody funds. This memo is information, not financial advice.",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def _f(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _usd(v) -> str:
    if v is None:
        return "n/a"
    if v != 0 and abs(v) < 0.01:
        return "$" + f"{v:.10f}".rstrip("0")
    return f"${v:,.2f}"


def _authority(mint: dict, key: str) -> str:
    if not mint or "exists" not in mint:
        return "unknown (RPC fetch failed — see Data gaps)"
    if not mint.get("exists"):
        return "mint account not found"
    return mint.get(key) or "renounced / none"


def _num(v) -> str:
    return "n/a" if v is None else f"{v:,.0f}"


def _age_days(iso: str):
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).total_seconds() / 86400
    except ValueError:
        return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Solana token due-diligence agent (read-only).")
    ap.add_argument("addresses", nargs="+", help="Solana token mint address(es)")
    ap.add_argument("--json", action="store_true", help="output raw JSON instead of a memo")
    ap.add_argument("--out", help="also write the memo to this file")
    args = ap.parse_args(argv)

    reports = [research(a.strip()) for a in args.addresses]
    if args.json:
        print(json.dumps(reports, indent=2))
        return 0
    memo = "\n\n".join(render_memo(r) for r in reports)
    print(memo)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(memo + "\n")
        print(f"\n[wrote {args.out}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
