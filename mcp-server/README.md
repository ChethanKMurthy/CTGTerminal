# ctg-mcp — CTGTerminal MCP Server

Read-only MCP server exposing CTGTerminal's quant engines to any Claude client.
Every response carries a research-only disclaimer — no tool places orders or
modifies the paper book.

## Tools

| Tool | Description |
|------|-------------|
| `get_signals(symbol?, top_n?)` | CIO-ranked trading signals with conviction, expected return, tail risk, scenarios |
| `factor_ic(horizon_days?)` | Alpha engine evaluation: per-factor IC, composite IC, hit rate, adaptive weights |
| `option_metrics(symbol)` | Options positioning: PCR, max pain, dealer GEX, IV skew, OI walls |
| `portfolio_risk()` | Full risk report: VaR, expected shortfall, sector concentration, gross exposure |
| `stress_test(scenario?)` | Macro stress scenarios (oil, rupee, rates, FII, selloff) against current book |
| `market_regime()` | Regime detection: Risk-On/Neutral/Cautious/Stress with 0-100 score |

## Setup

### Prerequisites

```bash
cd CTGTerminal
pip install mcp
```

The server imports from the `ctg` package, so CTGTerminal's dependencies
(`numpy`, `pandas`, `scipy`, `duckdb`, `pyyaml`, `python-dotenv`, etc.) must
be installed. The existing `requirements.txt` covers them.

### Claude Desktop configuration

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "ctg-research": {
      "command": "python",
      "args": ["mcp-server/server.py"],
      "cwd": "/path/to/CTGTerminal"
    }
  }
}
```

### Claude Code configuration

Add to `.claude/settings.json` in the CTGTerminal project:

```json
{
  "mcpServers": {
    "ctg-research": {
      "command": "python",
      "args": ["mcp-server/server.py"]
    }
  }
}
```

## Examples

> "What are the top signals right now?"
→ Calls `get_signals(top_n=5)`

> "Show me NIFTY options positioning"
→ Calls `option_metrics(symbol="NIFTY")`

> "What happens to our portfolio if crude spikes 15%?"
→ Calls `stress_test(scenario="Crude +15%")`

> "What regime are we in?"
→ Calls `market_regime()`
