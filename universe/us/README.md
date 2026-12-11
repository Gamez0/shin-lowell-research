# US universe local data contract

Use the manual validation helper (once available) on source-authorized local inputs only. Keep the index snapshot and SPY equity subset dates aligned and document all excluded non-equity rows. SEC ticker mapping is a current identity reference; check historical ticker changes separately. Retain all share classes, group issuer by 10-digit CIK; conflicts go to review, not deletion. Store bytes under ignored data/; retain SHA256 hashes. The public repository does not distribute provider datasets. See docs/U01.md.
