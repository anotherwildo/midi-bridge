# Used by Fedora Copr's "make_srpm" build method:
#   make -f .copr/Makefile srpm outdir=<dir> spec=<spec>
# Builds a source RPM from the checked-out commit, taking the version from pyproject.toml.

TOP     := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
VERSION := $(shell sed -n 's/^version = "\(.*\)"/\1/p' $(TOP)/pyproject.toml)
outdir  ?= $(TOP)/dist

srpm:
	dnf -y install git-core rpm-build
	git config --global --add safe.directory '*'
	mkdir -p $(outdir)
	git -C $(TOP) archive --format=tar.gz --prefix=midi-bridge-$(VERSION)/ \
		-o $(outdir)/midi-bridge-$(VERSION).tar.gz HEAD
	# write the version into the spec itself, so rebuilding the source RPM
	# (as Copr's mock does) keeps it
	sed 's/^%global fallback_version .*/%global fallback_version $(VERSION)/' \
		$(TOP)/packaging/midi-bridge.spec > $(outdir)/midi-bridge.spec
	rpmbuild -bs $(outdir)/midi-bridge.spec \
		--define "pkg_version $(VERSION)" \
		--define "_sourcedir $(outdir)" \
		--define "_srcrpmdir $(outdir)"

.PHONY: srpm
