#!/usr/bin/env bash
# Build all four distributions from one clean Git tree.
set -euo pipefail
cd "$(dirname "$0")/.."
tree=$(git rev-parse --verify "${1:-HEAD}^{tree}")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work"/{src,payload,out,rpm}
git archive "$tree" | tar xf - -C "$work/src"
version=$(sed -n 's/^pkgver=//p' "$work/src/packaging/PKGBUILD")
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
name="screenleaf-$version"
out="$work/out"
payload="$work/payload"

# PKGBUILD only copies files. Target dependencies are resolved at install time.
(cd "$work/src/packaging" && PKGDEST="$out" makepkg --nodeps --nosign --clean)
bsdtar xf "$out/$name-1-x86_64.pkg.tar.zst" -C "$payload" opt usr
git archive --format=tar.gz --prefix="$name/" "$tree" > "$out/$name.tar.gz"

rpmdb --dbpath "$work/rpm/db" --initdb
rpmbuild -bb --define "_dbpath $work/rpm/db" --define "_topdir $work/rpm" --define "_rpmdir $out" \
    --define '_rpmfilename %{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm' \
    --define "screenleaf_version $version" --define "screenleaf_payload $payload" \
    "$work/src/packaging/screenleaf.spec"

mkdir "$payload/DEBIAN"
sed "s/@VERSION@/$version-1/" "$work/src/packaging/debian.control" > "$payload/DEBIAN/control"
deb="$out/screenleaf_${version}-1_amd64.deb"
if command -v dpkg-deb >/dev/null; then
    dpkg-deb --root-owner-group --build "$payload" "$deb"
else
    tar -C "$payload" -cf - . | docker run --rm -i --network none debian:trixie-slim \
        sh -ec 'mkdir /pkg; tar xf - -C /pkg; dpkg-deb --root-owner-group --build /pkg /out.deb >&2; dpkg-deb --info /out.deb >&2; cat /out.deb' > "$deb"
fi
if [[ ${2:-} == --unsigned ]]; then
    destination="dist/$version-unsigned"
    (cd "$out" && sha256sum -- *.deb *.rpm *.tar.gz *.pkg.tar.zst > SHA256SUMS)
else
    destination="dist/$version"
    "$work/src/packaging/release.sh" sign "$out"
fi
mkdir -p dist
mkdir "$destination"
cp -R "$out"/. "$destination/"
echo "Built $tree in $destination/"
