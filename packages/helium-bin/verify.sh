#!/bin/bash
set -euo pipefail
read -r version release checksum <<< "$1"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
export GNUPGHOME="$tmp/gnupg"
mkdir -m 700 "$GNUPGHOME"
base=https://github.com/imputnet/helium-linux/releases/download/$version
file=helium-$version-x86_64_linux.tar.xz
curl -fsSL --retry 3 "$base/$file" -o "$file"
echo "$checksum  $file" | sha256sum -c -
curl -fsSL --retry 3 "$base/$file.asc" -o signature
curl -fsSL --retry 3 https://raw.githubusercontent.com/imputnet/helium-linux/main/pubkey.asc -o key
gpg --batch --import key
gpg --batch --status-fd 1 --verify signature "$file" > status
grep -Eq '^\[GNUPG:\] VALIDSIG .* BE677C1989D35EAB2C5F26C9351601AD01D6378E$' status
