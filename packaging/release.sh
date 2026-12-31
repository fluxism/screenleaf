#!/usr/bin/env bash
# Called by build.sh on a freshly built set of packages. No network publishing.
set -euo pipefail
export LC_ALL=C
here=$(cd "$(dirname "$0")" && pwd)
fingerprint=387C701157D5EE727F00B3B6001DAD75BB8D61C6
mode=${1:?use sign or verify}
cd "${2:?provide the release directory}"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
key=screenleaf-release.asc
repo=repositories
apt=$repo/apt/dists/stable
metadata=$repo/rpm/repodata/repomd.xml
files=(*.deb *.rpm *.pkg.tar.zst *.tar.gz)
[[ ${#files[@]} == 4 ]]
for file in "${files[@]}"; do test -s "$file"; done
if [[ $mode == sign ]]; then
    cp "$here/$key" .
else
    [[ $mode == verify ]]
    cmp "$here/$key" "$key"
fi
# Only the pinned public key may participate in these checks.
[[ $(gpg --homedir "$scratch" --batch --with-colons --show-keys "$key" |
    awk -F: '$1 == "fpr" {print $10}') == "$fingerprint" ]]
gpg --batch --dearmor -o "$scratch/key.gpg" "$key"
verify() { gpgv --keyring "$scratch/key.gpg" "$@"; }
sign() { gpg --batch --local-user "$fingerprint" --digest-algo SHA256 "$@"; }

if [[ $mode == sign ]]; then
    rpmsign --define "_openpgp_sign gpg" --define "_openpgp_sign_id $fingerprint" --addsign ./*.rpm
    for file in "${files[@]}"; do sign --detach-sign "$file"; done
    sha256sum -- "${files[@]}" > SHA256SUMS
    sign --armor --detach-sign SHA256SUMS
fi

verify SHA256SUMS.asc SHA256SUMS
sha256sum --check --strict SHA256SUMS
for file in "${files[@]}"; do verify "$file.sig" "$file"; done
rpmkeys --dbpath "$scratch/rpmdb" --import "$key"
rpmkeys --dbpath "$scratch/rpmdb" --checksig --verbose ./*.rpm | tee "$scratch/rpm-check"
grep -Ei 'signature.*: OK' "$scratch/rpm-check"

if [[ $mode == sign ]]; then
    mkdir -p "$repo/apt/pool" "$repo/rpm"
    cp "$key" "$repo/"
    cp ./*.deb "$repo/apt/pool/"
    cp ./*.rpm "$repo/rpm/"
    if command -v apt-ftparchive >/dev/null && command -v createrepo_c >/dev/null; then
        (cd "$repo" && bash "$here/index.sh")
    else
        docker run --rm -i --network none --user "$(id -u):$(id -g)" \
            -v "$PWD/$repo:/repo" -w /repo screenleaf-index:local bash < "$here/index.sh"
    fi
    sign --clearsign -o "$apt/InRelease" "$apt/Release"
    sign --armor --detach-sign -o "$apt/Release.gpg" "$apt/Release"
    sign --armor --detach-sign "$metadata"
fi
cmp "$key" "$repo/$key"
cmp ./*.deb "$repo"/apt/pool/*.deb
cmp ./*.rpm "$repo"/rpm/*.rpm
verify "$apt/InRelease"
verify "$apt/Release.gpg" "$apt/Release"
verify "$metadata.asc" "$metadata"
