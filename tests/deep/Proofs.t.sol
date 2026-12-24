// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
import "./Base.sol";

contract NobodyProof is Base {
    function setUp() public { boot(8453, false); }

    /// Whoever holds none of the keys cannot change anything in an account, with any values. The three functions that check signatures and write, execute, freeze and reset, are in
    /// Auth.t.sol. The other three that are left out only read: the prover cannot follow a position in the data that is itself unknown.
    function check_without_a_key_nothing_changes(address caller) public {
        vm.assume(caller != address(kernel) && caller != address(account));
        bytes memory data = svm.createCalldata("PQ0X"); bytes4 f = bytes4(data);
        vm.assume(f != PQ0X.execute.selector && f != PQ0X.freeze.selector && f != PQ0X.reset.selector);
        vm.assume(f != PQ0X.isValidSignature.selector && f != PQ0X.checkMessage.selector && f != PQ0X.accountRoot.selector);
        account.status(); account.serviceFee();                  // the prover's snapshot also notes which places were read, so all of them are read before the first one
        uint256 before = svm.snapshotStorage(address(account)); uint256 coins = address(account).balance;
        vm.prank(caller);
        (bool ok,) = address(account).call(data);
        ok;
        assertEq(svm.snapshotStorage(address(account)), before);
        assertEq(address(account).balance, coins);
    }
}

contract KernelProof is Base {
    function setUp() public { boot(8453, false, CREATOR); }

    /// Sets the scene and says who gets the fee in it, who is the one who may change it. PQ0X has just been installed by the creator, or the creator has named a receiver, which may be itself. In the others that one has
    /// also announced another fee, a day or less ago or longer, and in the last one it has passed the fee on after that. The receivers, the fees and the times are any that there can be.
    function scene(uint8 which) internal returns (address may) {
        if (which == 0) return CREATOR;
        may = svm.createAddress("the first receiver");
        vm.prank(CREATOR); kernel.setFeeReceiver(may);
        if (which == 1) return may;
        uint16 rate = uint16(svm.createUint(16, "the next rate"));
        vm.prank(may); kernel.setServiceFee(rate, address(0), 0);
        vm.warp(block.timestamp + svm.createUint(40, "the time after it"));
        if (which == 2) return may;
        address next = svm.createAddress("the next receiver");
        vm.prank(may); kernel.setFeeReceiver(next);
        return next;
    }
    function sameTerms(PQ0X.Fee memory a, PQ0X.Fee memory b) internal pure returns (bool) { return a.rate == b.rate && a.token == b.token && a.price == b.price; }
    /// Whatever anybody calls on PQ0X itself, its own storage changes only through the one who gets the fee, and only in one of two ways. Either another fee is announced, within the limits: then the receiver stays, and the fee in
    /// force stays for a day. Or another receiver is named, at once and for both: then the fees and the day stay as they are. The name is never one that could not use the fee.
    function check_only_who_gets_it_and_only_within_the_limits(address caller, uint8 which) public {
        which = which == 0 ? 0 : which == 1 ? 1 : which == 2 ? 2 : 3;
        address may = scene(which);
        assertTrue(may != address(0));
        Tok t = new Tok(18); t.setDecimals(svm.createUint256("decimals"));
        bytes memory data = svm.createCalldata("PQ0X");
        (PQ0X.Fee memory f0, PQ0X.Fee memory n0, uint256 s0) = kernel.serviceFee();
        assertTrue(f0.to == may && n0.to == may);
        uint256 before = svm.snapshotStorage(address(kernel));
        vm.prank(caller);
        (bool ok,) = address(kernel).call(data);
        ok;
        if (svm.snapshotStorage(address(kernel)) != before) {
            assertEq(caller, may);
            (PQ0X.Fee memory f1, PQ0X.Fee memory n1, uint256 s1) = kernel.serviceFee();
            assertTrue(sameTerms(f0, f1) && f1.to == n1.to);                          // the fee in force stays in any case, and there is one receiver
            if (bytes4(data) == PQ0X.setServiceFee.selector) {
                assertEq(n1.to, may);
                assertEq(s1, block.timestamp + 1 days);
                assertTrue(n1.rate <= 50 && (n1.price == 0) == (n1.token == address(0)));
            } else {
                assertTrue(sameTerms(n0, n1) && s0 == s1);
                assertTrue(n1.to != address(0) && n1.to != address(kernel) && n1.to != deployer && n1.to != address(checker) && n1.to != f1.token && n1.to != n1.token);
            }
        }
    }
    /// The fee from the beginning: 0.1%, or one of the token that the source names for this chain.
    function check_the_first_fee(uint40 later) public {
        vm.warp(block.timestamp + later);
        (PQ0X.Fee memory f, PQ0X.Fee memory n, uint256 start) = kernel.serviceFee();
        assertTrue(f.to == CREATOR && f.rate == 10 && f.token == WL1 && f.price == 1e18 && start == 0);
        assertTrue(n.to == CREATOR && sameTerms(f, n));
    }
    /// The price: at most 10 whole units of a token with 1 to 18 decimals.
    function check_the_price(uint16 rate, uint96 price, uint256 decimals) public {
        Tok t = new Tok(1); t.setDecimals(decimals);
        vm.assume(price != 0);
        vm.prank(CREATOR);
        try kernel.setServiceFee(rate, address(t), price) { assertTrue(decimals >= 1 && decimals <= 18 && uint256(price) <= 10 * 10 ** decimals && rate <= 50); } catch { }
    }
}

/// Anybody can bring PQ0X to a chain, through the creator's deployer.
contract SomebodyProof is Base {
    function setUp() public { }
    /// If that is not the creator, there is no fee, and only the creator can change that: it names a receiver, whose fee is nothing.
    function check_no_fee_without_the_creator(address by, address caller, uint8 which) public {
        vm.assume(by != CREATOR);
        boot(8453, false, by);
        (PQ0X.Fee memory f,, uint256 start) = kernel.serviceFee();
        assertTrue(f.to == address(0) && f.rate == 0 && f.token == address(0) && f.price == 0 && start == 0);
        bytes memory data = svm.createCalldata("PQ0X"); which;
        uint256 before = svm.snapshotStorage(address(kernel));
        vm.prank(caller);
        (bool ok,) = address(kernel).call(data);
        ok;
        if (svm.snapshotStorage(address(kernel)) != before) {
            assertEq(caller, CREATOR);
            (PQ0X.Fee memory f1, PQ0X.Fee memory n1, uint256 s1) = kernel.serviceFee();
            assertTrue(f1.to != address(0) && f1.to == n1.to && s1 == 0);
            assertTrue(f1.rate == 0 && f1.price == 0 && f1.token == address(0) && n1.rate == 0 && n1.price == 0 && n1.token == address(0));
        }
    }
}

contract GenesisProof is Base {
    function setUp() public { boot(29, false, CREATOR); }
    /// On GenesisL1 there is no fee, and nobody can set one or name somebody for it, the creator included.
    function check_no_fee_on_genesis(address caller) public {
        (PQ0X.Fee memory f, PQ0X.Fee memory n, uint256 start) = kernel.serviceFee();
        assertTrue(f.to == address(0) && f.rate == 0 && f.price == 0 && n.to == address(0) && n.rate == 0 && n.price == 0 && start == 0);
        bytes memory data = svm.createCalldata("PQ0X");
        uint256 before = svm.snapshotStorage(address(kernel));
        vm.prank(caller);
        (bool ok,) = address(kernel).call(data);
        ok;
        assertEq(svm.snapshotStorage(address(kernel)), before);
    }
}
