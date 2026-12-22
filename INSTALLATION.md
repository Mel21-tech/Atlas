# ATLAS AI V1 — research-only starter

This is a **working educational starter**, not a production trading system. It contains a mobile-friendly dashboard, CSV upload, SMA crossover backtest and optional OpenAI API assistant. No broker integrations or live order execution. The CSV in `data/example_SYNTHETIC.csv` is **synthetic**, not market data. The assistant does not retrieve the uploaded data or live prices. The initial price storage is a JSON file in a Docker volume, not PostgreSQL; PostgreSQL/vector search/market connectors are subsequent milestones.

## Requirements
- Linux VPS with Ubuntu 24.04, public IPv4, a domain pointing to its IP (A record), Docker Engine and Docker Compose plugin.
- 2 vCPU / 4 GB RAM recommended. Only ports 22 (SSH), 80 and 443 open. Restrict SSH to your IP, use SSH keys and keep the system patched.

## Setup
1. Upload this directory to your private VPS (e.g. using git or scp). Never commit `.env`.
2. Install Docker Engine and Docker Compose plugin using [official Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/). Enable the Docker service. Use a non-root account with appropriate permissions; membership in the Docker group grants root-equivalent privileges.
3. Point DNS A record for your chosen subdomain to the server's public IP; wait for DNS propagation.
4. In the project folder run:

```bash
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
nano .env
```

Set `ATLAS_DOMAIN` to the real subdomain, paste the generated token into `ATLAS_TOKEN`, and optionally configure both `OPENAI_API_KEY` and `OPENAI_MODEL`. Use a funded API account with spending alerts and limits. Set restrictive permissions:

```bash
chmod 600 .env
docker compose up -d --build
docker compose ps
docker compose logs --tail=80
```

5. Open `https://YOUR_SUBDOMAIN`, paste your ATLAS token, upload `data/example_SYNTHETIC.csv`, and run a backtest. The first HTTPS certificate issuance requires working DNS and reachable ports 80/443.

## Local smoke test (without public domain)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ATLAS_TOKEN=local-test-token
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then visit `http://127.0.0.1:8000`. Run tests with `pytest -q`.

## API
- `GET /health` (public)
- `POST /api/upload` CSV upload with `X-Atlas-Token` header
- `POST /api/backtest` with `{ "short": 10, "long": 30, "fee_bps": 10 }`
- `POST /api/ask` with `{ "question": "..." }` (requires OpenAI key)

## Limitations and security
- Single-admin shared secret in browser memory; not multi-user authentication. Use only as a private research tool. Prefer VPN or identity-aware proxy before public deployment; no rate limiting or audit logging yet.
- Backtest assumes fills at next bar **close**, ignores bid/ask spread, slippage, financing, corporate actions and liquidity, and does not provide walk-forward testing. Signal uses the previous bar's close, avoiding same-bar signal execution, but this is not execution-grade.
- No real market data included. Import legally obtained historical CSV with `date,close` headers, ISO date ascending, at least 35 rows.
- File uploads are limited to 5 MB; all data is replaced on each upload. Local curated retrieval is included. Daily RSS scheduler in separate service veille. No portfolio or real trading.
- Never put exchange API secrets in the browser or source control. No order placement code is included.
- Back up Docker volumes before upgrades. Do not expose Docker daemon or PostgreSQL to the internet.

## Next milestones
1. PostgreSQL + migrations + instrument metadata.
2. Licensed market-data adapters and data-quality validation.
3. Event-driven backtester with realistic fills, spread/slippage and walk-forward splits.
4. Document ingestion + pgvector retrieval with source citations.
5. Paper broker adapter, audit trail, risk engine and emergency kill switch.
6. Multi-user authentication and role-based permissions before any live trading.
