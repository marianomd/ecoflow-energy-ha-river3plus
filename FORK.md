# RIVER 3 Plus fork

This repository maintains the R631 RIVER 3 Plus controls independently from
[EcoFlow Energy](https://github.com/shuette42/ecoflow-energy-ha), starting from
upstream v1.33.0. The original MIT copyright and license are retained in
[LICENSE](LICENSE). This project is unofficial and is not affiliated with EcoFlow.

The fork adds 15 controls confirmed by changed-value device reports on one R631.
It keeps the existing integration domain, account entry and sensor identities.
The unavailable DC idle-shutdown selector is omitted. Other RIVER models do not
inherit these writes. See [the control matrix](documentation/river3plus-controls.md)
for the tested values and limits.

## Installation and update source

Releases in this repository provide `ecoflow_energy.zip`. Its root contains
`manifest.json`, the component files and the MIT license. For a manual install,
extract it into `config/custom_components/ecoflow_energy`, then restart Home
Assistant. Back up the current component first. Existing account entries are
reused; replacing the code does not require deleting the configured account.

Use this repository as the Marketplace/HACS update source:

`marianomd/ecoflow-energy-ha-river3plus`

Only one repository should own the `ecoflow_energy` installation. Keeping the
original repository registered as its installed provider allows an upstream
update to replace the fork. Changing the update provider is separate from
deleting the configured EcoFlow account.

Updates are made in this fork and released explicitly. No automatic upstream
merge workflow is used. The original project's issue and project-board
automation is not used for this fork.

## Release package

Run `python .github/tools/package_release.py --output dist/ecoflow_energy.zip`.
The package includes only integration code and the required license, without
Home Assistant configuration, diagnostic captures, local environments or
deployment logs.

Report issues about this fork in
[this repository](https://github.com/marianomd/ecoflow-energy-ha-river3plus/issues).
