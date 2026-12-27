# Built on Fedora Copr. The version comes from pyproject.toml (see .copr/Makefile);
# the fallback below is only used for a manual rpmbuild.
%global fallback_version 0.4.0

Name:           midi-bridge
Version:        %{?pkg_version}%{!?pkg_version:%{fallback_version}}
Release:        1%{?dist}
Summary:        Connect MIDI controllers to synths, with filtering, remap and transpose

License:        MIT
URL:            https://github.com/anotherwildo/midi-bridge
Source0:        %{name}-%{version}.tar.gz

# The routing core is Rust (core/, shared with Ouroboros Studio), built by
# maturin into midibridge._core; crates download during the build, as for
# Ouroboros, so the Copr project needs networking on.
%global debug_package %{nil}
BuildRequires:  python3-devel
BuildRequires:  cargo
BuildRequires:  rust
BuildRequires:  desktop-file-utils
BuildRequires:  python3dist(pytest)

%description
MIDI Bridge connects MIDI controllers to synths on Linux (ALSA and PipeWire),
with optional message filtering, channel remapping and transposition.

%prep
%autosetup -n %{name}-%{version}

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -L midibridge
desktop-file-install --dir=%{buildroot}%{_datadir}/applications \
    data/midi-bridge.desktop
install -Dpm 0644 midibridge/icons/midi-bridge.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/midi-bridge.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/midi-bridge.desktop
%pyproject_check_import -e 'midibridge.gui'
export QT_QPA_PLATFORM=offscreen
%pytest -v tests

%files -f %{pyproject_files}
%license LICENSE
%doc README.md
%{_bindir}/midi-bridge
%{_datadir}/applications/midi-bridge.desktop
%{_datadir}/icons/hicolor/scalable/apps/midi-bridge.svg

%changelog
* Sun Dec 27 2026 anotherwildo - 0.4.0-1
- Now called Ouroboros MIDI Bridge
- macOS and Windows versions

* Sun Dec 20 2026 anotherwildo - 0.3.0-1
- Help › Ask the Tutor: learn MIDI Bridge with a local AI tutor through Ollama, answering
  from this app's manual (optional: it appears only while Ollama is running)

* Fri Dec 18 2026 anotherwildo - 0.2.0-1
- Route processing moves to midi-bridge-core (Rust), shared with Ouroboros Studio

* Wed Dec 09 2026 anotherwildo - 0.1.0-1
- First RPM package, built on Fedora Copr
