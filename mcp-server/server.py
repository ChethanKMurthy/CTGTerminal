"""CTGTerminal MCP Server — read-only research tools over the quant engine.

Exposes the signal pipeline, options analytics, risk engine and regime detection
as MCP tools so any Claude client can query live market research without touching
the paper book or placing orders.

Transport: stdio (Claude Desktop / Claude Code compatible).
"""
from __future__ import annotations

import json
import sys
import os

# Add the project root so `ctg.*` imports resolve
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    TextContent,
    Tool,
)

DISCLAIMER = (
    "\n\n---\n⚠️ **Research only, not investment advice.** "
    "All figures are computed from CTGTerminal's quant engines and market data warehouse. "
    "They do not constitute a recommendation to buy, sell, or hold any security."
)

app = Server("ctg-mcp")


def _json_result(data: dict | list | None, label: str = "result") -> list[TextContent]:
    if data is None:
        return [TextContent(type="text", text=f"No data available for {label}.{DISCLAIMER}")]
    text = json.dumps(data, indent=2, default=str)
    return [TextContent(type="text", text=f"{text}{DISCLAIMER}")]


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="get_signals",
            description=(
                "Run the CIO aggregation pipeline and return ranked trading signals "
                "with conviction scores, expected returns, tail risk, and scenario trees. "
                "Optionally filter by symbol."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "symbol": {
                        "type": "string",
                        "description": "Optional: filter signals to this NSE symbol (e.g. RELIANCE). "
                                       "Omit to get all top signals.",
                    },
                    "top_n": {
                        "type": "integer",
                        "description": "Max signals to return (default 12).",
                        "default": 12,
                    },
                },
            },
        ),
        Tool(
            name="factor_ic",
            description=(
                "Evaluate the alpha engine's predictive accuracy: Information Coefficient "
                "(IC) per factor, composite IC, hit rate, and learned adaptive weights. "
                "Requires historical snapshots and forward prices."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "horizon_days": {
                        "type": "integer",
                        "description": "Forward-return horizon in trading days (default 5).",
                        "default": 5,
                    },
                },
            },
        ),
        Tool(
            name="option_metrics",
            description=(
                "Options positioning analytics for an underlying: put-call ratio, max pain, "
                "dealer gamma exposure (GEX), IV skew, OI walls (support/resistance strikes), "
                "and ATM implied volatility."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "symbol": {
                        "type": "string",
                        "description": "Underlying symbol (e.g. NIFTY, BANKNIFTY, FINNIFTY).",
                    },
                },
                "required": ["symbol"],
            },
        ),
        Tool(
            name="portfolio_risk",
            description=(
                "Full risk report on the paper portfolio: equity, gross exposure, "
                "historical VaR (95%), expected shortfall, sector concentration, "
                "and macro stress tests."
            ),
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="stress_test",
            description=(
                "Run macro stress scenarios (oil shock, rupee weakness, rate hike, "
                "FII exodus, broad selloff) against current paper holdings and return "
                "estimated P&L impact per scenario."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "scenario": {
                        "type": "string",
                        "description": (
                            "Optional: run only this named scenario. Available: "
                            "'Crude +15% (oil shock)', 'USDINR +3% (rupee weakness)', "
                            "'Rates +50bps (RBI hawkish)', 'FII exodus / risk-off', "
                            "'Broad selloff -7%'. Omit for all."
                        ),
                    },
                },
            },
        ),
        Tool(
            name="market_regime",
            description=(
                "Detect the current market regime from breadth, trend, volatility "
                "(India VIX or realised), and institutional flow. Returns a label "
                "(Risk-On/Neutral/Cautious/Stress), a 0-100 risk score, and components."
            ),
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "get_signals":
            return _handle_get_signals(arguments)
        elif name == "factor_ic":
            return _handle_factor_ic(arguments)
        elif name == "option_metrics":
            return _handle_option_metrics(arguments)
        elif name == "portfolio_risk":
            return _handle_portfolio_risk()
        elif name == "stress_test":
            return _handle_stress_test(arguments)
        elif name == "market_regime":
            return _handle_market_regime()
        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as exc:
        return [TextContent(type="text", text=f"Error in {name}: {exc}{DISCLAIMER}")]


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def _handle_get_signals(args: dict) -> list[TextContent]:
    from ctg.engine.signals import run_cio, open_signals

    top_n = args.get("top_n", 12)
    symbol = args.get("symbol")

    # Try stored signals first; run pipeline if none exist
    signals = open_signals()
    if not signals:
        result = run_cio(top_n=top_n)
        signals = result.get("signals", [])

    if symbol:
        signals = [s for s in signals if s.get("symbol", "").upper() == symbol.upper()]

    if not signals:
        return _json_result(None, f"signals for {symbol}" if symbol else "signals")

    return _json_result(signals[:top_n], "signals")


def _handle_factor_ic(args: dict) -> list[TextContent]:
    from ctg.engine.evals import evaluate, performance_summary

    horizon = args.get("horizon_days", 5)
    result = evaluate(horizon_days=horizon, learn=False)
    summary = performance_summary()
    result["performance_summary"] = summary
    return _json_result(result, "factor IC evaluation")


def _handle_option_metrics(args: dict) -> list[TextContent]:
    from ctg.engine.quant import options_metrics

    symbol = args["symbol"].upper()
    result = options_metrics(symbol)
    return _json_result(result, f"option metrics for {symbol}")


def _handle_portfolio_risk() -> list[TextContent]:
    from ctg.engine.risk import risk_report

    result = risk_report()
    return _json_result(result, "portfolio risk report")


def _handle_stress_test(args: dict) -> list[TextContent]:
    from ctg.engine.risk import stress_test, STRESS_SCENARIOS
    from ctg.portfolio.paper import mark_to_market

    book = mark_to_market()
    holdings = book.get("holdings", [])

    scenario_filter = args.get("scenario")
    if scenario_filter:
        filtered = {k: v for k, v in STRESS_SCENARIOS.items()
                    if scenario_filter.lower() in k.lower()}
        if not filtered:
            return _json_result(
                {"error": f"Unknown scenario '{scenario_filter}'",
                 "available": list(STRESS_SCENARIOS.keys())},
                "stress test",
            )
    results = stress_test(holdings)

    if scenario_filter:
        results = [r for r in results if scenario_filter.lower() in r["scenario"].lower()]

    return _json_result(
        {"equity": book.get("equity"), "n_positions": len(holdings), "stress_tests": results},
        "stress test",
    )


def _handle_market_regime() -> list[TextContent]:
    from ctg.engine.regime import detect_regime

    result = detect_regime()
    return _json_result(result, "market regime")


# ---------------------------------------------------------------------------
# Entry
# ---------------------------------------------------------------------------

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
