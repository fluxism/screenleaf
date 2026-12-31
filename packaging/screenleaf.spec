Name: screenleaf
Version: %{screenleaf_version}
Release: 1
Summary: Searchable encrypted desktop history for KDE Plasma on Wayland
License: GPL-3.0-or-later
URL: https://github.com/fluxism/screenleaf
ExclusiveArch: x86_64
Requires: bash ca-certificates curl unzip python3 >= 3.13
Requires: uv gobject-introspection python3-dbus python3-gobject python3-gstreamer1 at-spi2-core
Requires: python3-numpy python3-pillow python3-pynacl python3-rapidfuzz
Requires: python3-onnxruntime python3-qrcode python3-secretstorage
Requires: python3-pyside6 qt6-qtwebengine qt6-qtwayland libglvnd-gles kwin pipewire xdg-desktop-portal xdg-desktop-portal-kde >= 6
Requires: pipewire-gstreamer gstreamer1-plugins-base tesseract tesseract-langpack-eng dejavu-sans-fonts
Suggests: ffmpeg-free espeak-ng

%description
Run screenleaf-setup --desktop as your login user after installing.
Setup downloads the pinned Python dependencies.

%install
cp -a "%{screenleaf_payload}/opt" "%{screenleaf_payload}/usr" "%{buildroot}/"

%files
/opt/screenleaf
/usr/bin/screenleaf
/usr/bin/screenleaf-setup
