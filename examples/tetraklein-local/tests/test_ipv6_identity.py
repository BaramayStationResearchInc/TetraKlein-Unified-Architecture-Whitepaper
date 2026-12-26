"""Regression tests for issue #1. Run directly with standard-library Python."""

import hashlib
import ipaddress
import itertools
import json
import logging
import random
import sys
import tempfile
import unittest
from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[1]
PI = EXAMPLES / "RaspberryPi5HailoNPUZKtest"
TREES = (
    HERE,
    PI / "BranchATest/TetraKlein/examples/tetraklein-local/tests",
    PI / "BranchATest/tetraklein-local/tests",
    PI / "BranchBTest/examples/tetraklein-local/tests",
)
# Each suite embeds the four desktop scripts, even in the Pi trees.
AUDITS = {
    "tklocal_ipv6_pqc_identity_audit.py": ("run_ipv6_pqc_identity_audit", b"TETRAKLEIN::PQC::IPV6::NODEID"),
    "tklocal_full_pipeline_audit.py": ("run_full_pipeline_audit", b"TETRAKLEIN::PIPELINE::IDENTITY"),
    "tklocal_unified_stress_test.py": ("run_unified_stress_audit", b"TETRAKLEIN::UNIFIED::IDENTITY"),
    "tklocal_mega_coupled_stress_audit.py": ("run_mega_coupled_stress", b"TETRAKLEIN::MEGA::STRESS"),
}
VECTORS = (
    (bytes(32), "fd00:0000:0000:0000:0000:0000:0000:0000"),
    (b"\xff" * 32, "fd00:ffff:ffff:ffff:ffff:ffff:ffff:ffff"),
    (bytes(31) + b"\x01", "fd00:0000:0000:0000:0000:0000:0000:0001"),
    (bytes(range(32)), "fd00:1213:1415:1617:1819:1a1b:1c1d:1e1f"),
    (b"\xff" * 18 + bytes(range(18, 32)), "fd00:1213:1415:1617:1819:1a1b:1c1d:1e1f"),
    (bytes.fromhex("df47e995d6eec4be0ba16cc13a24ca25effeb6a3712e94977dcb91748542fd69"),
     "fd00:b6a3:712e:9497:7dcb:9174:8542:fd69"),
)


def copies():
    for tree in TREES:
        suite = (tree / "fulltestsuite.txt").read_text(encoding="utf-8")
        for name, (runner, domain) in AUDITS.items():
            path = tree / name
            yield str(path), path.read_text(encoding="utf-8"), runner, domain
            # Locate by the desktop module title and its own entry point.
            header = (HERE / name).read_text(encoding="utf-8").splitlines()[:2]
            start = suite.index("\n".join(header))
            end_marker = 'if __name__ == "__main__":\n    main()'
            end = suite.index(end_marker, start) + len(end_marker)
            yield f"{tree}/fulltestsuite.txt#{name}", suite[start:end], runner, domain


def key_bytes(algorithm, index):
    # Deterministic public-key byte fixtures, consumed only as hash inputs.
    if algorithm == "ML-KEM-1024":
        return bytes([0x30 + index]) * 1568
    if algorithm == "ML-DSA-87":
        return bytes([0x70 + index]) * 2592
    raise ValueError(algorithm)


@contextmanager
def load_audit(label, source):
    counts = {alg: itertools.count() for alg in ("ML-KEM-1024", "ML-DSA-87")}

    def key_context(algorithm):
        public = key_bytes(algorithm, next(counts[algorithm]))
        return nullcontext(SimpleNamespace(generate_keypair=lambda: public))

    module = ModuleType("identity_audit_under_test")
    state = random.getstate()
    with tempfile.TemporaryDirectory() as tmp:
        process = SimpleNamespace(memory_info=lambda: SimpleNamespace(rss=0))
        deps = {"psutil": SimpleNamespace(Process=lambda pid: process),
                "oqs": SimpleNamespace(KeyEncapsulation=key_context, Signature=key_context),
                "tklocal_paths": SimpleNamespace(LOG_ROOT=Path(tmp)), module.__name__: module}
        # The audits redirect stdout/stderr and seed random at import time.
        with patch.dict(sys.modules, deps), patch.object(logging, "basicConfig"), \
                redirect_stdout(None), redirect_stderr(None):
            try:
                exec(compile(source, label, "exec"), module.__dict__)
                yield module
            finally:
                random.setstate(state)
                if hasattr(module, "logfile"):
                    module.logfile.close()


class IdentityRegression(unittest.TestCase):
    def test_digest_vectors(self):
        for label, source, _, _ in copies():
            with self.subTest(copy=label), load_audit(label, source) as audit:
                formatter = getattr(audit, "derive_ipv6", None) or audit.derive_ipv6_from_hash
                for digest, expected in VECTORS:
                    actual = formatter(digest)
                    self.assertEqual(actual, expected)
                    self.assertEqual(ipaddress.IPv6Address(actual).packed, b"\xfd\x00" + digest[-14:])

                for size in (0, 14, 31, 33):
                    with self.assertRaises(ValueError):
                        formatter(bytes(size))

    def test_identity_consumers(self):
        for label, source, runner, domain in copies():
            with self.subTest(copy=label), load_audit(label, source) as audit:
                payloads = []
                nodes = []

                def serialize(value, **kwargs):
                    encoded = json.dumps(value, **kwargs)
                    payloads.append(encoded)
                    return encoded

                audit.json = SimpleNamespace(dumps=serialize)
                if hasattr(audit, "Node"):
                    node_type = audit.Node

                    def make_node(**fields):
                        node = node_type(**fields)
                        nodes.append(node)
                        return node

                    audit.Node = make_node

                result = getattr(audit, runner)()
                with patch.object(audit, runner, return_value=result), self.assertLogs() as log:
                    audit.main()
                messages = [record.getMessage() for record in log.records]
                encoded, = payloads
                payload = json.loads(encoded)
                commitment = hashlib.sha256(encoded.encode()).hexdigest()

                expected = []
                for index in range(getattr(audit, "NODE_COUNT", 1)):
                    if hasattr(audit, "derive_identity"):  # Pi mega uses a node-index surrogate
                        material = index.to_bytes(2, "big")
                    else:
                        material = key_bytes("ML-KEM-1024", index) + key_bytes("ML-DSA-87", index)
                    digest = hashlib.sha256(domain + material).digest()
                    address = ipaddress.IPv6Address(b"\xfd\x00" + digest[18:]).exploded
                    q_node = int.from_bytes(digest[:2], "big") % 64
                    expected.append((address, q_node))

                if hasattr(audit, "Node"):
                    self.assertEqual([(node.ipv6, node.q_node) for node in nodes], expected)
                    self.assertEqual([(addr, q) for addr, q, state in payload], sorted(expected))
                    self.assertEqual(result["ledger_root"], commitment)
                    self.assertTrue(any(m.startswith("LEDGER_ROOT_SHA256") and m.endswith(commitment)
                                        for m in messages))
                else:
                    address, q_node = expected[0]
                    self.assertEqual(payload["ipv6"], address)
                    logged = [m.split(":", 1)[1].strip() for m in messages if m.startswith("IPV6_ADDRESS")]
                    self.assertEqual(logged, [address])
                    if hasattr(result, "ipv6_address"):
                        self.assertEqual(result.ipv6_address, address)
                        self.assertEqual(result.node_hash, digest.hex())
                        self.assertEqual(result.node_hash_lower112, digest[-14:].hex())
                        self.assertIn(f"NODE_HASH_LOWER112 : {digest[-14:].hex()}", messages)
                        self.assertIn("ULA_PREFIX         : fd00::/16", messages)
                        self.assertEqual(payload["node_index"], q_node)
                        self.assertEqual(result.audit_digest, commitment)
                    else:
                        self.assertEqual((result.ipv6, result.q_node), (address, q_node))
                        self.assertEqual(payload["q_node"], q_node)
                        self.assertEqual(result.ledger_root, commitment)


if __name__ == "__main__":
    unittest.main()
