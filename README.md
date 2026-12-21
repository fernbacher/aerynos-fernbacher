# aerynos-fernbacher

My unofficial x86_64 moss repository for AerynOS.

| Package | Source |
| --- | --- |
| `helium-bin` | [Helium](https://github.com/imputnet/helium-linux), signed stable Linux builds |
| `discord-phoenix-bin` | Discord Phoenix development build modified with [Vendicated's DiscordPhoenixPatcher](https://github.com/Vendicated/DiscordPhoenixPatcher) |
| `nuvio-bin` | [Nuvio Desktop](https://github.com/NuvioMedia/NuvioDesktop), latest Linux release including beta builds |
| `opencode-bin` | [OpenCode Desktop](https://opencode.ai/desktop), official Linux x86_64 desktop app |

## Install

Add the repository once:

```sh
sudo moss repo add fernbacher \
  https://github.com/fernbacher/aerynos-fernbacher/releases/download/repository/stone.index \
  -p 50 -c "Fernbacher"
```

Install the packages you want:

```sh
sudo moss pkg add helium-bin
sudo moss pkg add discord-phoenix-bin
sudo moss pkg add nuvio-bin
sudo moss pkg add opencode-bin
```

Run `sudo moss sync --update` for updates. If Phoenix plays videos without
AAC audio, install `gstreamer-plugin-libav` and quit Phoenix from the tray
before reopening it.

## Moving from the individual repos

Add the new repository first. Run `moss repo list` and disable only the
old repositories you have, using the names shown on your machine. For example:

```sh
sudo moss repo disable helium
sudo moss repo disable phoenix
sudo moss sync --update --dry-run
```

Check the proposed changes before syncing. If a package would be removed
or downgraded, stop and re-enable its old repo with `sudo moss repo enable NAME`.
The package names and profile paths are the same. No uninstall is needed.

## How it works

If the `repository` release is absent, the workflow builds each package
directly from its upstream distribution. `seed.json` stores baseline versions
and checksums for the initial checks. Later runs use the published state.
GitHub Actions checks every six hours and builds only changed packages.
Helium tarballs are checked against the pinned signing key. Nuvio and
OpenCode Desktop use GitHub's release digests. Phoenix comes directly from
Discord and is checked against the SHA-256 in Discord's update manifest.
The build runs the pinned patcher offline with Node.js 24 to remove the
account access check and enable Experiments when supported. The installed
client is unofficial and modified. Phoenix builds expire.

To update the patcher, review the new upstream commit and change its archive
URL and SHA-256 in `packages/discord-phoenix-bin/stone.yaml`. A changed
patcher checksum triggers a rebuild even if Discord's version stays the same.

Each index has a matching `state-<index SHA-256>.json` with source versions
and package checksums. Packages and state are uploaded before `stone.index`.
A failed check or build keeps the previous package in the index while other
updates can still ship. The run reports the failure for investigation.

After verifying GitHub's SHA-256 digests for the published index, state and
current packages, the workflow removes superseded state files and keeps the
latest two builds of each package. With four apps that normally means up
to eleven assets, including the index, checksums and state. If your cached
index points to an old package, refresh it with `sudo moss repo update fernbacher`.
[GitHub limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)
each release to 1,000 files, each under 2 GiB. Updates need room for the
incoming builds and one new state file before cleanup.

## Adding a package

Create `packages/<package-name>/` with:

- `stone.yaml`: the Boulder recipe.
- `prepare_recipe.py`: accept the previous source identifier as one argument
  (empty on first build), update the recipe in place, and print the new
  identifier. Include the release number and checksum. Reject downgrades and
  unexpected replacements. An unchanged identifier skips the build.
- `check.json`: required `files` and optional `exclude` strings for unwanted
  dependencies. See `packages/nuvio-bin/` for an example.
- Optional `verify.sh`: runs before the build with the new identifier.

New packages do not need a seed entry. Keep the existing package folders
when uploading changes. Run `python3 -m unittest discover -s tests` from
the repository root to test publication logic.
