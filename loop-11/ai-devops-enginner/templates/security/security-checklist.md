# DevSecOps review checklist

- [ ] Run Trivy against built container images and review HIGH/CRITICAL findings.
- [ ] Run Gitleaks against the repository history; rotate any exposed credentials.
- [ ] Run Bandit for Python static security findings.
- [ ] Run Checkov for infrastructure-as-code findings where applicable.
- [ ] Confirm CI tokens use least privilege and protected branches require review.
- [ ] Confirm generated artifacts contain no secrets or private keys.
- [ ] Review Docker socket access and host bind mounts.
- [ ] Document accepted risks, owner, expiry and remediation plan.
