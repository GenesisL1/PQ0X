// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
import "./Base.sol";

/// Attackers with some of the keys, who can sign anything they like with those. Every number, address and flag is symbolic unless it says otherwise.
abstract contract AuthProof is Base {
    function pick(uint8 k) internal pure returns (uint8) { if (k == 0) return 0; if (k == 1) return 1; if (k == 2) return 2; return 3; }
    function sig(string memory name) internal returns (bytes memory) { return svm.createBytes(32, name); }

    function one(address target, uint256 value, bytes memory data, uint64 minGas) internal pure returns (PQ0X.Call[] memory c) {
        c = new PQ0X.Call[](1); c[0] = PQ0X.Call(target, value, data, minGas);
    }
    function backs() internal view returns (bytes32[3] memory b) { b = BACK; }
    function freshBacks(string memory n) internal returns (bytes32[3] memory b) { b[0] = svm.createBytes32(n); b[1] = svm.createBytes32(n); b[2] = svm.createBytes32(n); }
    function same(St memory a, St memory b) internal pure returns (bool) { return keccak256(abi.encode(a)) == keccak256(abi.encode(b)); }

    function tryExecute(address caller, uint8 k, bool rightBackups) internal returns (bool ok) {
        PQ0X.Terms memory t;
        t.deadline = uint64(svm.createUint(64, "deadline")); t.submitter = svm.createAddress("submitter"); t.maxGasPrice = uint128(svm.createUint(128, "maxGasPrice"));
        t.maxRefund = uint128(svm.createUint(128, "maxRefund")); t.feeRate = uint16(svm.createUint(16, "feeRate")); t.feeToken = svm.createAddress("feeToken"); t.feePrice = uint96(svm.createUint(96, "feePrice"));
        PQ0X.Auth memory a = PQ0X.Auth(sig("daily"), pick(k), rightBackups ? backs() : freshBacks("backups"), sig("backup"));
        PQ0X.Call[] memory c = one(address(0x7777), svm.createUint256("value"), "", uint64(svm.createUint(64, "minGas")));
        vm.prank(caller);
        try account.execute(c, t, a) { ok = true; } catch { }
    }
    function tryFreeze(address caller, uint8 k, bool rightBackups) internal returns (bool ok) {
        uint64 d = uint64(svm.createUint(64, "deadline")); bytes32[3] memory b = rightBackups ? backs() : freshBacks("backups"); bytes memory s = sig("freeze");
        vm.prank(caller);
        try account.freeze(b, pick(k), d, s) { ok = true; } catch { }
    }
    function tryReset(address caller, uint8 i, uint8 j, bool rightBackups, uint8 proofs) internal returns (bool ok, PQ0X.Keys memory n) {
        n = PQ0X.Keys(svm.createBytes32("newDaily"), freshBacks("newBackups"), svm.createBool("guarded"), svm.createAddress("checker"), uint64(svm.createUint(64, "deadline")));
        vm.assume(n.checker == address(0) || n.checker == address(checker));            // a foreign checker is the choice of whoever holds two backup keys
        bytes[] memory p = new bytes[](proofs);
        for (uint256 x; x < proofs; ++x) p[x] = sig("proof");
        PQ0X.Pair memory pair = PQ0X.Pair(pick(i), pick(j), sig("a"), sig("b")); bytes32[3] memory b = rightBackups ? backs() : freshBacks("backups");
        vm.prank(caller);
        try account.reset(n, b, pair, p) { ok = true; } catch { }
    }
}

contract StandardProof is AuthProof {
    function setUp() public { boot(29, false); }

    /// Nothing leaves an account without its daily key, whatever else is stolen: here all three backup keys.
    function check_spending_needs_the_daily_key(address caller, uint8 k, bool right) public {
        checker.steal(BACK[0], true); checker.steal(BACK[1], true); checker.steal(BACK[2], true);
        assertFalse(tryExecute(caller, k, right));
    }
    /// Freezing needs a backup key. The daily key cannot do it.
    function check_freezing_needs_a_backup_key(address caller, uint8 k, bool right) public {
        checker.steal(DAILY, true);
        assertFalse(tryFreeze(caller, k, right));
    }
    /// One stolen backup key freezes the account and changes nothing else, and only with its own number.
    function check_one_backup_key_only_freezes(address caller, uint8 k, uint8 mine) public {
        mine = pick(mine); vm.assume(mine < 3);
        checker.steal(BACK[mine], true);
        St memory a = st(account); uint256 coins = address(account).balance;
        bool ok = tryFreeze(caller, k, true);
        St memory b = st(account);
        if (ok) { assertEq(pick(k), mine); assertTrue(b.frozen); b.frozen = false; }
        assertTrue(same(a, b)); assertEq(address(account).balance, coins);
    }
    /// New keys need two of the three backup keys that count now. The daily key and one backup key together cannot do it.
    function check_new_keys_need_two_backup_keys(address caller, uint8 i, uint8 j, uint8 mine, bool right, uint8 proofs) public {
        mine = pick(mine); vm.assume(mine < 3); vm.assume(proofs < 5);
        checker.steal(BACK[mine], true); checker.steal(DAILY, true);
        for (uint8 n; n < 5; ++n) if (n == proofs) { (bool ok,) = tryReset(caller, i, j, right, n); assertFalse(ok); }
    }
    /// After a frozen account nothing goes out, even with all keys but a reset.
    function check_frozen_means_frozen(address caller, uint8 k) public {
        checker.steal(BACK[0], true); checker.steal(DAILY, true);
        bytes memory s = sig("freeze");
        account.freeze(backs(), 0, type(uint64).max, s);
        assertFalse(tryExecute(caller, k, true));
        vm.prank(caller);
        assertTrue(account.isValidSignature(svm.createBytes32("hash"), svm.createBytes(512, "signature")) == bytes4(0xffffffff));
    }
}

contract GuardedProof is AuthProof {
    function setUp() public { boot(29, true); }

    /// With the level High the daily key alone spends nothing.
    function check_the_daily_key_alone_spends_nothing(address caller, uint8 k, bool right) public {
        checker.steal(DAILY, true);
        assertFalse(tryExecute(caller, k, right));
    }
    /// And neither do all backup keys without the daily key.
    function check_the_backup_keys_alone_spend_nothing(address caller, uint8 k, bool right) public {
        checker.steal(BACK[0], true); checker.steal(BACK[1], true); checker.steal(BACK[2], true);
        assertFalse(tryExecute(caller, k, right));
    }
    /// The daily key and one backup key can spend, and only with the number of that backup key.
    function check_the_second_key_is_the_one_that_it_names(address caller, uint8 k, uint8 mine, bool right) public {
        mine = pick(mine); vm.assume(mine < 3);
        checker.steal(DAILY, true); checker.steal(BACK[mine], true);
        bool ok = tryExecute(caller, k, right);
        if (ok) assertEq(pick(k), mine);
    }
}
