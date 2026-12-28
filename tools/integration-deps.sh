#!/bin/bash
# Read-only test jobs use stock distribution tools. Never run this in the archive or deploy job.
set -eu
if ! command -v ssh >/dev/null || ! command -v dbus-run-session >/dev/null ||
   ! command -v cc >/dev/null || ! pkg-config --atleast-version=2.72 gio-2.0; then
    sudo apt-get -q -o Acquire::Retries=3 update
    sudo apt-get -qy -o Acquire::Retries=3 install --no-install-recommends \
        gcc libc6-dev libglib2.0-dev pkg-config dbus-daemon openssh-client
fi
ssh -V
dbus-run-session --version
pkg-config --modversion gio-2.0
cc --version
