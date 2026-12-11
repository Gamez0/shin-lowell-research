# US universe local data contract

Use the manual validation helper on source-authorized local inputs only. Keep the index snapshot and SPY equity subset dates aligned and document all excluded non-equity rows. SEC ticker mapping is a current identity reference; check historical ticker changes separately. Retain all share classes, group issuer by 10-digit CIK; conflicts go to review, not deletion. Store bytes under ignored data/; retain SHA256 hashes. The public repository does not distribute provider datasets. See docs/U01.md.

Use `python -m scripts.prepare_universe` to convert a local Wikipedia HTML snapshot
and official SPY holdings workbook. The extractor uses `lxml==6.1.1` and
`openpyxl==3.1.5` (versions verified for this run). Supply an optional local JSON
object mapping workbook identifiers to reviewed exclusion reasons. The extractor
records each removed row, workbook date, Wikipedia revision, and source hashes.
Pass its `sources.json` via `--sources` to the validator to verify extraction
hashes and the SPY date. Review source dates, equity exclusions, and any
differences before certifying the research stage. See [the runbook](../../docs/HANDOFF.md)
for the actual execution and output paths.
