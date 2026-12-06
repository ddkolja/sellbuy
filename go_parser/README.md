# SellBuy Go price parser: parallel stage

This stage receives the same approved Telegram price posts as the Python
parser. `shadow_feed.py` writes only active `new`/`updated` parser sources
already present in the source registry. It never adds sources. The Go process
extracts price candidates and compares its price multiset with the Python
result. Output is private JSONL under `/var/lib/sellbuy-go-shadow`.

The Go parser writes `catalog.shadow_parses` and exact-name matches to
`catalog.shadow_quotes` in PostgreSQL. Every quote remains in quarantine. Its database
role cannot read or change customer-visible offers. It does not update the
Google Sheet, WordPress, or customer-visible prices. It does not infer missing model, colour, memory,
SIM, or plug. A price candidate is not a verified product variant. Text posts
and XLSX documents from active approved price sources are compared. Active
`case_excel` sources use a separate Go XLSX parser that requires an article,
supported brand, device model, colour, case type and price. No source is
created or enabled by this feed.

The Python parser remains the customer-facing price path until comparisons on
original live Telegram posts, including XLSX, establish price and exact-variant
parity. The synthetic corpus from `offline_parity.py` is a regression check,
not evidence sufficient for that switch. Ambiguous lines with multiple prices
are skipped instead of choosing a quote.

Run `go test ./...` before building. `patch_live_feed.py` applies a narrow hook
to copies of the current `parser_module.py` and `main.py`, requiring exact
anchors so live code drift fails safely. The service reads the append-only
feed with a byte checkpoint and resumes after restart.

Use `python3 report.py /var/lib/sellbuy-go-shadow/results.jsonl` to see
counts of matching prices and exact names, plus message IDs needing review.
The report intentionally omits raw supplier text and never sends alerts.
