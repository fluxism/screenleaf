#!/usr/bin/env bash
# Run from the repository root, with no access to the signing key required.
set -euo pipefail
(
    cd apt
    suite=dists/stable
    index=$suite/main/binary-amd64/Packages
    mkdir -p "$(dirname "$index")"
    apt-ftparchive packages pool > "$index"
    gzip -n -9 -c "$index" > "$index.gz"
    apt-ftparchive -o APT::FTPArchive::Release::Origin=Screenleaf \
        -o APT::FTPArchive::Release::Label=Screenleaf \
        -o APT::FTPArchive::Release::Suite=stable \
        -o APT::FTPArchive::Release::Codename=stable \
        -o APT::FTPArchive::Release::Architectures=amd64 \
        -o APT::FTPArchive::Release::Components=main \
        release "$suite" > Release
    mv Release "$suite/"
)
createrepo_c rpm
