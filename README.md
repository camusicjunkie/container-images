# Docker Images

This repo stores a small set of local Docker image definitions used for day-to-day work.

It is not a general application repo or a published product. The goal is simply to keep a couple of image builds in one place so they can be rebuilt, tagged, and pushed when needed.

## What Is Here

- `buildah/` contains files related to the local `buildah` image.
- `packer-builder/` contains files for the local `packer-builder` image.

## Typical Use

Use this repo when you need to:

- update a Dockerfile or supporting files
- rebuild one of the local images
- tag and push an image to a registry such as Harbor

## Notes

- These images are mainly for local or internal use.
- Keep changes simple and focused on the image build inputs.
- `packer-builder/certs/` is empty in Git. Add your site's CA certificates there before building; see its README.
