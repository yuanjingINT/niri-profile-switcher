# 0.2.3

- Add an unprivileged Arch Linux installer with explicit official-repository dependency handling and optional example packages.
- Add safe --dry-run, --no-deps, --with-samples, application --version, and scoped per-user uninstallation.
- Protect upgrades from local private builds and leave all desktop configuration untouched.

# 0.2.2

- First public GPL-2.0-only source release. Original, reproducible North and Signal live profiles.
- Keep optional validated local recipes outside the repository; never trust names or archive-supplied package instructions.
- Confirm layers on each live output; refuse ambiguous compositor/process identities, and attempt rollback after a failed switch.
