# data branch

Written by GitHub Actions, not by hand. Holds live season state, append-only
trade and equity ledgers, and the JSON the dashboard reads. Kept apart from
`main` so frequent writes never clutter the code history. See
docs/ARCHITECTURE.md on main.
