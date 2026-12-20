"""The first-dimension policy file the second lab adopted on 19 December.

testdata/policy-first-dimension.second-lab-holder-scoped.json is a byte copy of the second
lab's adopted file, pinned by sha256. It carries `widen_roles` and `holder_widen_roles`.
The labels library accepts `holder_widen_roles` from ee5bd3b and `widen_roles` from fe59e6c (#74);
a library older than ee5bd3b refuses this file (9855f2a refuses `widen_roles` as well).
"""

import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib" / "python"))

from openddil_labels.policy import load_policy, policy_from_data  # noqa: E402

PATH = pathlib.Path(__file__).resolve().parent / "testdata" / "policy-first-dimension.second-lab-holder-scoped.json"
SHA256 = "d021844ac3a40513dda1a7e586f4a240374ea61c3b0b93d4fb80b7b50f5f98d6"
POLICY_ID = "urn:oid:2.25.202596141409218652962742680103443204499"


def _check(pol):
    assert pol.policy_id == POLICY_ID
    assert dict(pol.widen_roles).get("data_rights_holder") == ("rights-steward",)
    assert not dict(pol.widen_roles).get("nation")
    assert dict(pol.holder_widen_roles).get("data_rights_holder") == ("holder-steward",)
    assert not dict(pol.holder_widen_roles).get("nation")


def test_the_copy_is_pinned():
    assert hashlib.sha256(PATH.read_bytes()).hexdigest() == SHA256


def test_load_policy_reads_both_role_sets():
    _check(load_policy(PATH))


def test_policy_from_data_reads_both_role_sets():
    _check(policy_from_data(json.loads(PATH.read_bytes())))
