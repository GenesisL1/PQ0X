// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
import "./Auth.t.sol";

/// These must FAIL: they say that the right keys cannot do what they are for. If one passed, the proofs above would prove nothing.
contract CanaryProof is AuthProof {
    function setUp() public { boot(29, true); }
    function check_canary_execute(address caller) public { checker.steal(DAILY, true); checker.steal(BACK[1], true); assertFalse(tryExecute(caller, 1, true)); }
    function check_canary_freeze(address caller) public { checker.steal(BACK[2], true); assertFalse(tryFreeze(caller, 2, true)); }
}

/// What two backup keys can do, and what comes out of it.
contract ResetProof is AuthProof {
    function setUp() public { boot(29, false); }
    /// After new keys: the four keys are different and none is zero, the counters say so, the account runs, and a key that was replaced never comes back.
    function check_after_new_keys(address caller, bool keepDaily, uint8 which) public {
        checker.steal(BACK[0], true); checker.steal(BACK[1], true);
        which = pick(which);                                     // one backup key is replaced, or none (3)
        PQ0X.Keys memory n; bytes32 d2 = svm.createBytes32("newDaily"); bytes32 b2 = svm.createBytes32("newBackup");
        checker.steal(d2, true); checker.steal(b2, true);
        n.daily = keepDaily ? DAILY : d2; n.backups = BACK; if (which < 3) n.backups[which] = b2;
        n.guarded = svm.createBool("guarded"); n.deadline = type(uint64).max;
        uint256 need = (keepDaily ? 0 : (d2 == DAILY ? 0 : 1)) + (which < 3 ? (b2 == BACK[which] ? 0 : 1) : 0);
        bytes[] memory p = new bytes[](need);
        St memory a = st(account);
        vm.prank(caller);
        try account.reset(n, backs(), PQ0X.Pair(0, 1, "", ""), p) {
            St memory b = st(account);
            assertTrue(n.daily != 0 && n.backups[0] != 0 && n.backups[1] != 0 && n.backups[2] != 0);
            assertTrue(n.daily != n.backups[0] && n.daily != n.backups[1] && n.daily != n.backups[2] && n.backups[0] != n.backups[1] && n.backups[0] != n.backups[2] && n.backups[1] != n.backups[2]);
            assertTrue(b.epoch == a.epoch + 1 && b.nonce == 0 && b.backupNonce == a.backupNonce + 1 && !b.frozen && b.daily == n.daily && b.guarded == n.guarded);
            assertEq(b.backupSet, keccak256(abi.encode(n.backups)));
        } catch { }
    }
    /// The old daily key cannot come back, not even with the signatures of two backup keys and its own.
    function check_a_replaced_key_never_comes_back(uint8 as_) public {
        checker.steal(BACK[0], true); checker.steal(BACK[1], true); checker.steal(DAILY, true);
        bytes32 d2 = bytes32(uint256(0xd2)); checker.steal(d2, true);
        PQ0X.Keys memory n = PQ0X.Keys(d2, BACK, false, address(0), type(uint64).max); bytes[] memory p = new bytes[](1);
        account.reset(n, backs(), PQ0X.Pair(0, 1, "", ""), p);
        as_ = pick(as_);                                        // as the daily key again, or in the place of a backup key
        PQ0X.Keys memory again = PQ0X.Keys(as_ == 3 ? DAILY : d2, BACK, false, address(0), type(uint64).max);
        if (as_ < 3) again.backups[as_] = DAILY;
        try account.reset(again, backs(), PQ0X.Pair(0, 1, "", ""), p) { assertTrue(false); } catch { }
    }
}

/// What a payment can cost at most. Gas is symbolic for the prover, so this holds for every amount of gas used.
contract CostProof is AuthProof {
    address constant SHOP = address(0x5e5e); address constant TO = address(0x7777);
    function setUp() public { boot(8453, false); checker.steal(DAILY, true); }
    function check_coins(address payable sender, uint256 value, uint16 rate, uint16 accept, uint128 maxGasPrice, uint128 maxRefund) public {
        vm.assume(rate <= 50 && value < 1 << 200 && sender != address(account) && sender != SHOP && sender != TO && sender != address(0));
        vm.assume(uint160(address(sender)) > 0xffffffff && sender.code.length == 0);
        vm.prank(CREATOR); kernel.setFeeReceiver(SHOP); vm.prank(SHOP); kernel.setServiceFee(rate, address(0), 0); vm.warp(block.timestamp + 1 days);
        PQ0X.Terms memory t = PQ0X.Terms(type(uint64).max, sender, maxGasPrice, maxRefund, accept, address(0), 0);
        bytes32[3] memory none; uint256 a = address(account).balance; uint256 s = SHOP.balance;
        vm.prank(sender);
        try account.execute(one(TO, value, "", 2300), t, PQ0X.Auth("", 0, none, "")) returns (uint256 refund) {
            assertTrue(rate <= accept);
            assertTrue(refund <= maxRefund);
            uint256 share = value / 10000 * rate + value % 10000 * rate / 10000;
            assertEq(SHOP.balance - s, share);
            assertEq(a - address(account).balance, value + share + refund);
        } catch { }
    }
}

/// The two rules about tokens, for a token with any decimals, any balance and any allowance.
contract TokenProof is AuthProof {
    Tok tok;
    function setUp() public { boot(29, false); checker.steal(DAILY, true); tok = new Tok(18); }
    function run(bytes memory data) internal returns (bool ok) {
        bytes32[3] memory none; PQ0X.Terms memory t; t.deadline = type(uint64).max;
        try account.execute(one(address(tok), 0, data, 2300), t, PQ0X.Auth("", 0, none, "")) { ok = true; } catch { }
    }
    function check_no_approval_beyond_the_balance(uint8 how, uint256 n, uint256 held, uint256 before, uint256 decimals) public {
        address s = address(0x5555);
        tok.setDecimals(decimals); tok.set(address(account), held); tok.setAllowance(address(account), s, before);
        bytes memory data = how == 0 ? abi.encodeWithSignature("approve(address,uint256)", s, n) : how == 1 ? abi.encodeWithSignature("increaseAllowance(address,uint256)", s, n)
            : how == 2 ? abi.encodeWithSignature("increaseApproval(address,uint256)", s, n) : how == 3 ? abi.encodeWithSignature("approveAndCall(address,uint256)", s, n)
            : how == 4 ? abi.encodeWithSignature("approveAndCall(address,uint256,bytes)", s, n, "") : how == 5 ? abi.encodeWithSignature("approve(address)", s) : how == 6 ? abi.encodeWithSignature("authorizeOperator(address)", s)
            : how == 7 ? abi.encodeWithSignature("setOperator(address,bool)", s, n != 0) : abi.encodeWithSignature("setApprovalForAll(address,bool)", s, n != 0);
        bool ok = run(data);
        if (ok && decimals != 0) {
            assertFalse(tok.everything(address(account), s));
            uint256 now_ = tok.allowance(address(account), s);
            assertTrue(now_ <= held || now_ == before && n == 0);       // nothing on top of an old approval always works
        }
    }
    /// A signature of the account never works for a token, whatever is signed and by whichever keys.
    function check_no_permit(uint256 n, uint256 decimals) public {
        vm.assume(decimals != 0);
        tok.setDecimals(decimals); checker.steal(BACK[0], true); checker.steal(BACK[1], true); checker.steal(BACK[2], true);
        bytes32[3] memory none;
        bytes memory s = abi.encode(uint64(type(uint64).max), address(0), PQ0X.Auth("", 0, none, ""));
        try tok.permit(address(account), address(0x5555), n, s) { assertTrue(false); } catch { }
        assertEq(tok.permits(), 0);
    }
    /// The same signature works for a contract that is no token: the refusal above is the rule and nothing else.
    function check_canary_no_permit(uint256 n) public {
        tok.setDecimals(0); bytes32[3] memory none;
        bytes memory s = abi.encode(uint64(type(uint64).max), address(0), PQ0X.Auth("", 0, none, ""));
        try tok.permit(address(account), address(0x5555), n, s) { assertTrue(false); } catch { }
    }
}
