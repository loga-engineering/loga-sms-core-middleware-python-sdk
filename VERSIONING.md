# Versioning and support policy

This document explains how the Loga SMS Python SDK is versioned, which branch carries which version,
how long each version is supported and how releases are made.

## Semantic versioning

Releases follow [Semantic Versioning 2.0.0](https://semver.org/): `MAJOR.MINOR.PATCH`.

| Change | Version bump |
|---|---|
| Incompatible change to a public method, model, default or configuration key | MAJOR |
| New feature, new method, new optional parameter, deprecation | MINOR |
| Bug fix, security fix, documentation, internal change | PATCH |

Pre-releases use `-rc.N` (release candidate) or `-beta.N`. Tags are always `vMAJOR.MINOR.PATCH`
(for example `v2.0.0`, `v1.0.4`, `v2.1.0-rc.1`).

## SDK lines and Loga SMS API versions

| SDK line | API V1 | API V2 | Default token endpoint | Branch | Status |
|---|---|---|---|---|---|
| **2.x** | Yes, unchanged | Yes | `/oauth/v2/token` (HTTP Basic) | `main`, `2.x` | Active |
| **1.x** | Yes | No | `/oauth/v1/token` | `1.x` | Maintenance |

- API V1 methods: `send()`, `check_status()`.
- API V2 methods: `send_message`, `send_batch`, `get_message`, `search_messages`, `get_account` (models in `loga_sms_sdk.models.v2`).
- V1 and V2 never share methods or models: a V1 call can never send or return a V2 payload, and the
  reverse. Both can be used from the same 2.x client.
- 2.x calls V1 exactly like 1.x. The only change visible to a V1 user is the default token endpoint; a
  token URL ending with `/oauth/v1/token` keeps the 1.x behaviour (see *Migrating from 1.x* in the README).

## Branches

| Branch | Content | Receives |
|---|---|---|
| `main` | Current major line (2.x) | Features, fixes, security fixes |
| `2.x` | Release branch of the 2.x line, equal to `main` until 3.0 work starts | Fast-forwarded from `main` before each 2.x release |
| `1.x` | Previous major line | Bug fixes and security fixes only, no new feature |
| `feature/*`, `fix/*` | Work in progress | Merged into `main` (or `1.x`) by pull request |

Rules:

- `main` and `1.x` are never merged into each other.
- A fix that concerns both lines lands on `main` first, then is backported to `1.x` with
  `git cherry-pick -x <commit>` in a pull request titled `[1.x] <original title>`.
- A fix that only concerns 1.x (code that no longer exists on `main`) targets `1.x` directly.
- Tags are created on the branch of their line: `v2.*` on `main`, `v1.*` on `1.x`.
- When 3.0 work starts, `main` moves to 3.x and `2.x` keeps the 2.x line (fixes are then backported to it like `1.x`).

## Support

| Line | Support level |
|---|---|
| 2.x (active) | Features, bug fixes, security fixes |
| 1.x (maintenance) | Critical bug fixes and security fixes |

The end-of-support date of a line is announced in the CHANGELOG and the README at least **6 months** in
advance. After that date the line receives no more releases; its branch and published versions stay
available.

## Deprecations

- Deprecations are introduced in a MINOR release only, never in a PATCH.
- A deprecated element is marked with a `warnings.warn(..., DeprecationWarning, stacklevel=2)` and a docstring note naming the replacement, and listed under **Deprecated** in the CHANGELOG.
- It is removed in the next MAJOR version at the earliest.
- API V1 methods are **not** deprecated in 2.x: they stay supported for as long as the Loga SMS API
  serves V1.

## Releasing

1. On the branch of the line, move the `Unreleased` entries of `CHANGELOG.md` under the new version with
   its date ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format, sections Added, Changed,
   Deprecated, Removed, Fixed, Security). Breaking changes start with **BREAKING**.
2. Make sure CI is green on that branch.
3. Create and push an annotated tag from that branch:

   ```bash
   git tag -a v2.0.1 -m "v2.0.1"
   git push origin v2.0.1
   ```

4. PyPI: Push the tag; the release workflow builds with `SDK_VERSION` taken from the tag and uploads to PyPI.
5. Create the GitHub release from the tag with the CHANGELOG section as notes.

## Choosing a version (for integrators)

Stay on 1.x:

```bash
pip install "loga-sms-sdk>=1,<2"
```

`pip install "loga-sms-sdk>=2,<3"` to get API V2.
