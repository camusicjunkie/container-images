# Site CA certificates

The packer-builder image trusts the CA certificates in this folder. They are not committed: each site drops its own PEM files here, named `*.crt` (roots and intermediates, in any subfolders), before building. With none, the image trusts only the base image's public CAs.
