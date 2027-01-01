# Third-party notices

Keep the following files with copies of the materials they describe. Publisher profiles set the license of each generated declaration separately. The generator’s license does not change these notices or set declaration terms.

## Bundled validator and schemas

[TRUST.md v0.4.0-rc.1](https://github.com/Neuronautix/TRUST.md/tree/354beab9732bc72e357507c3a3f4b2f67b3cfced) · Copyright 2026 Damien Huzard / Neuronautix · [Apache License 2.0](vendor/trust-md/LICENSE) · [Original citation](vendor/trust-md/CITATION.cff)

The [vendored directory](vendor/trust-md/) includes the reference validator, the default schema and schemas v0.1 through v0.4. All eight files, including the license and citation, match the upstream Git blobs at the linked revision. The [adapter](portal/trust.py) targets v0.4. The [validator’s Python dependencies](requirements-publish.txt) are installed separately.

## Icons

[Lucide 1.98.0](https://github.com/lucide-icons/lucide) · Copyright Lucide Icons and Contributors · [ISC License](licenses/lucide.txt). [portal/lucide.json](portal/lucide.json) holds the drawing paths of the icons the site uses, unchanged. Some Lucide icons derive from Feather under the MIT License, which the same file reproduces.

## Source excerpts

The [curated questions](data/records.json) and [archive](data/archive/) include source excerpts from the following releases. Each record identifies its upstream commit and source locations.

| Project | Upstream license at the referenced revision | Bundled text |
| --- | --- | --- |
| SSH Pilot | [v6.6.10 LICENSE](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/LICENSE) | [GNU GPL version 3](licenses/sshpilot.txt) |
| Flickterm | [v0.1.13 COPYING](https://github.com/mfat/flickterm/blob/0caea0ef1734c2a1b643c4f415d61abacfc8ec13/COPYING) and [v0.1.16 COPYING](https://github.com/mfat/flickterm/blob/c929f518856c4e64c796c62dd1f15f86a2a18e50/COPYING) | [GNU GPL version 3](licenses/flickterm.txt) |

Both bundled license texts differ from the three upstream files only in their final line ending (LF here, CRLF upstream). The combined site copies both texts to `licenses/` and includes their hashes in `SHA256SUMS`. The standalone repository reports link to upstream sources and contain no application source excerpts.

The [stored source readings](data/qa/product/) and the published [source reviews](QA.md#publish-reviews) quote lines from these releases. Each citation names its path and lines at the pinned commit.

| Project | Upstream license at the reviewed revisions | Bundled text |
| --- | --- | --- |
| SSH Pilot | [v6.6.10 LICENSE](https://github.com/mfat/sshpilot/blob/82532a45b280146a6ce8b776a6fdc1264e6a3da6/LICENSE) and [v6.6.11 LICENSE](https://github.com/mfat/sshpilot/blob/5a0032eff1f4b6aa613bfea07dfccbd342cb9328/LICENSE) | [GNU GPL version 3](licenses/sshpilot.txt) |
| datasette-publish-fly | [1.3.1 LICENSE](https://github.com/simonw/datasette-publish-fly/blob/00706375914175493b4ba136d78ae505c29852c3/LICENSE) and [1.4 LICENSE](https://github.com/simonw/datasette-publish-fly/blob/a14b34ade8965ffeb2afc25026ce77bd9b76f640/LICENSE) | [Apache License 2.0](licenses/datasette-publish-fly.txt) |
| n | [v12.0.0 LICENSE](https://github.com/tj/n/blob/443f75e6bb425f1a2d6e36c4b2032e6e9b6e1e99/LICENSE) | [MIT License](licenses/n.txt) |
| hey | [v0.1.5 LICENSE](https://github.com/rakyll/hey/blob/e64ec7a3ad1ef8bc828fe61e1fb324cc2e74c604/LICENSE) | [Apache License 2.0](licenses/hey.txt) |

The review section copies each license text from the reviewed commit to `reviews/licenses/` at build time. The statements beside the quotes were written by AI readers and are not endorsed by these projects.

Run `python3 -B -S -m unittest tests.test_distribution_notices -v` to check the bundled files and site copies offline. When updating an upstream revision, compare its notices again before changing the recorded digests.
