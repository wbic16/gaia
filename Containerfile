# gaia — the world knowledge substrate, packaged as an Alpine audit container.
# The payload (payload/) is assembled by build.sh from pinned sources:
# musl-static Rust binaries built twice and hash-compared, the phcc C
# compiler built twice, plus the Python/script tooling and the source-form
# components (phst, psi). This image is an audit artifact, not a service.
FROM docker.io/library/alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
RUN apk add --no-cache python3 musl-dev
COPY payload/ /
LABEL org.opencontainers.image.title="gaia — world knowledge substrate (audit container)" \
      org.opencontainers.image.description="All Exocortex tooling (SQ, phext-edit, echolocate, phdoc, phcc, phextql, phst, psi, mailbox + fast-loop tooling) packaged for faithful audit" \
      org.opencontainers.image.vendor="Phext, Inc."
CMD ["/bin/sh"]
