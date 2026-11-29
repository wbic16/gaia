#!/bin/sh
# Runs INSIDE the pinned Alpine base: install the one runtime package the
# stack adds (python3, for the Python tooling) and print the full resulting
# package set (name-version, sorted) from the apk database. build.sh treats
# this output as a manifest INPUT: the shipped image's package set is
# diffed against it.
apk add --no-cache python3 musl-dev >/dev/null 2>&1
awk -F: '/^P:/{p=$2} /^V:/{print p"-"$2}' /lib/apk/db/installed | sort
