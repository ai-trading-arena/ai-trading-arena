# Security

This is a simulation. It holds no money, places no orders and has no user accounts.
The only secrets are read-only market-data keys and private settings, stored in GitHub's encrypted secrets.

**Found a problem?** Please use GitHub's private vulnerability reporting (Security tab, Report a vulnerability)
rather than a public issue. Don't include personal information in a report.

## How it is protected
- Simulation only: brokerage order and account addresses are blocked in code (`arena/safety.py`) and by tests.
- Least-privilege GitHub Actions: each job gets only the permissions it needs; fork pull requests need approval
  and never see secrets; no `pull_request_target` workflows.
- `scripts/security_check.sh` runs before every push: dependency CVEs, a Python security linter (bandit), the
  simulation-only safety tests, a secret-pattern scan and the private-words guard.
- Dependencies pinned to exact versions, kept current by Dependabot, and scanned for known vulnerabilities
  (`pip-audit`) on every change. CodeQL scans the code weekly and on every change.
- The dashboard is static, renders all data as text (never as HTML), and sets a strict Content Security Policy.
- A private-words guard blocks real names, schools and towns from anything published.
