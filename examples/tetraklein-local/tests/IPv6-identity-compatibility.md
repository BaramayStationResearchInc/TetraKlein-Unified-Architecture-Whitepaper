# IPv6 identity compatibility

The formatter accepts a 32-byte SHA-256 digest. In network byte order the address is
`fd 00` followed by digest bytes 18 through 31 (zero-based). The audit serializes
it as eight lowercase, four-digit hextets with `IPv6Address.exploded`.
New identity audit results expose `node_hash_lower112` and log `NODE_HASH_LOWER112`.
The source of the port is [TKTEST commit 369d83e](https://github.com/Abraxas618/TKTEST/commit/369d83e3e93f876dfaddb50c08bc6b8bf343ebaa).
The reporter's witness and the maintainer's confirmation are in [issue #1](https://github.com/BaramayStationResearchInc/TetraKlein-Unified-Architecture-Whitepaper/issues/1#issuecomment-8016974944).

## Source inventory

Each directory below contains four standalone formatters and four embedded desktop
formatters in `fulltestsuite.txt`. The standalone scripts cover the identity audit,
full pipeline, unified stress and mega coupled stress. The Pi full-pipeline path
supports a deterministic key surrogate and the Pi mega path derives its digest
from a node index. The correction operates after those derivations.

| Example test directory, relative to the repository root | Standalone | Embedded |
| --- | ---: | ---: |
| `examples/tetraklein-local/tests` | 4 | 4 |
| `examples/RaspberryPi5HailoNPUZKtest/BranchATest/TetraKlein/examples/tetraklein-local/tests` | 4 | 4 |
| `examples/RaspberryPi5HailoNPUZKtest/BranchATest/tetraklein-local/tests` | 4 | 4 |
| `examples/RaspberryPi5HailoNPUZKtest/BranchBTest/examples/tetraklein-local/tests` | 4 | 4 |

The four affected members of `examples/tetraklein-local/tests/tklocal_test.zip`
match the original desktop scripts line for line. The archive is a historical
distribution. Use the loose scripts for corrected runs. The December 3 proof ZIP
contains no affected formatter.

## Verifying historical records

Use the whitepaper commit `ce5a7a5e8775b4bcc0d2b92aa121b411e921dfc7` for historical
replay and for checking the five original source entries in Branch B's
`SHA256_PI.txt`. That manifest fingerprints the hardware capture. Run new audits
with `TK_LOG_DIR` pointing outside the repository to keep their output separate.

The old address text contains 15 digest bytes after the prefix, grouped as seven
four-digit chunks and one two-digit chunk. It has nine fields and fails IPv6
parsing. To correlate a record, prefer the full identity digest or rederive it
from the original inputs and domain. If only the exact legacy text survives,
concatenate its 30 suffix digits, drop the first byte, and regroup the 28
remaining digits. This yields a candidate address. Multiple legacy suffixes can
share the same low 112 bits, so that address alone does not establish identity.

The archived desktop identity audit of December 28, 2025 gives a reproducible example.

| Field | Recorded or derived value |
| --- | --- |
| Full node digest | `df47e995d6eec4be0ba16cc13a24ca25effeb6a3712e94977dcb91748542fd69` |
| Recorded legacy text | `fd00:feb6:a371:2e94:977d:cb91:7485:42fd:69` |
| Corrected IPv6 | `fd00:b6a3:712e:9497:7dcb:9174:8542:fd69` |
| Recorded audit digest, verified using the legacy JSON | `9fa4b3686f91877e9bfd254a6f3c0f035559ebc4263ae47deca279be8ae97082` |
| Recomputed audit digest with only the address replaced | `5e0a8953432f55e6028cd60f4f87dfe33a4731b58b1d32e5834d286da4525949` |

The domain-separated identity hash and Q6 placement are stable for identical
inputs. The audit payloads, pipeline and stress ledgers hash the serialized
address, so their commitments change. Verify old commitments over the original
bytes. Retain `NODE_HASH_LOWER120` when reading old logs. Store any cross-reference
separately from the original payload.

## Reproducing the regression

From the repository root, run the portable regression with
`python3 -B examples/tetraklein-local/tests/test_ipv6_identity.py -v`.
It exercises all 32 editable copies, including the embedded scripts, with fixed
digests and deterministic public-key byte fixtures. It checks the returned
addresses, log fields, node records and the exact JSON hashed for each commitment.

For a native desktop audit, use a Python environment with psutil and the liboqs
binding supporting ML-KEM-1024 and ML-DSA-87. This command writes to a temporary directory.

```sh
TK_LOG_DIR="$(mktemp -d)" python3 -B examples/tetraklein-local/tests/tklocal_ipv6_pqc_identity_audit.py
```
