# 0.2.4

- Add the Fedora Linux 44/45 installer for regular mutable editions, with official, architecture-matched DNF5 candidates and native transaction confirmation.
- Add the official Fedora GUI dependency path for the audited public profiles; retain the Arch installer and private-recipe protection.
- Refuse package operations on Atomic / rpm-ostree / bootc; keep the explicit per-user `--no-deps` installation path.

# 0.2.3

- Add an unprivileged Arch Linux installer with explicit official-repository dependency handling and optional example packages.
- Add safe --dry-run, --no-deps, --with-samples, application --version, and scoped per-user uninstallation.
- Protect upgrades from local private builds and leave all desktop configuration untouched.

# 0.2.2

- First public GPL-2.0-only source release. Original, reproducible North and Signal live profiles.
- Keep optional validated local recipes outside the repository; never trust names or archive-supplied package instructions.
- Confirm layers on each live output; refuse ambiguous compositor/process identities, and attempt rollback after a failed switch.
