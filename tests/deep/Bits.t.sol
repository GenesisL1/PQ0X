// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
import {Test} from "forge-std/Test.sol";
import {SLHDSA128sVerifier} from "../src/SLHDSA128s.sol";
/// The real checker, a good signature, and every single bit of it, of the key and of the digest turned around once.
contract FlipTest is Test {
    SLHDSA128sVerifier v; bytes pk; bytes32 digest; bytes sig;
    function load(uint256 n) internal {
        v = new SLHDSA128sVerifier(); bytes memory all = vm.readFileBinary(string.concat("v", vm.toString(n), ".bin"));
        require(all.length == 64 + 7856); pk = new bytes(32); sig = new bytes(7856); bytes memory p = new bytes(32); bytes memory s = new bytes(7856); bytes32 d;
        for (uint256 i; i < 32; ++i) p[i] = all[i]; assembly { d := mload(add(all, 64)) } for (uint256 i; i < 7856; ++i) s[i] = all[64 + i];
        pk = p; sig = s; digest = d;
    }
    function ok(bytes memory p, bytes32 d, bytes memory s) internal view returns (bool) {
        (bool fine, bytes memory r) = address(v).staticcall(abi.encodeCall(v.verify, (p, d, s))); return fine && r.length == 32 && bytes4(bytes32(r)) == v.verify.selector;
    }
    function run(uint256 n, uint256 from, uint256 to) internal {
        load(n); bytes memory s = sig; bytes memory p = pk; bytes32 d = digest; assertTrue(ok(p, d, s), "the good one");
        uint256 free; assembly { free := mload(64) }
        for (uint256 bit = from; bit < to; ++bit) {
            uint256 at = bit / 8; bytes1 m = bytes1(uint8(1 << (bit % 8))); s[at] ^= m; bool yes = ok(p, d, s); s[at] ^= m; assembly { mstore(64, free) }
            if (yes) revert(string.concat("bit ", vm.toString(bit)));
        }
        assertTrue(ok(p, d, s), "the good one again");
    }
    function test_a1() public { run(0, 0, 15712); }
    function test_a2() public { run(0, 15712, 31424); }
    function test_a3() public { run(0, 31424, 47136); }
    function test_a4() public { run(0, 47136, 62848); }
    function test_key_and_digest() public {
        for (uint256 n; n < 3; ++n) {
            load(n); bytes memory p = pk; assertTrue(ok(p, digest, sig));
            for (uint256 bit; bit < 256; ++bit) {
                bytes1 m = bytes1(uint8(1 << (bit % 8))); p[bit / 8] ^= m; assertFalse(ok(p, digest, sig)); p[bit / 8] ^= m;
                assertFalse(ok(p, digest ^ bytes32(uint256(1) << bit), sig));
            }
            for (uint256 len; len < 40; ++len) if (len != 32) assertFalse(ok(new bytes(len), digest, sig));
        }
    }
    function test_other_lengths() public {
        load(1); bytes memory s = sig; uint256 real = s.length;
        for (uint256 cut = 1; cut < 200; ++cut) { assembly { mstore(s, sub(real, cut)) } assertFalse(ok(pk, digest, s)); }
        assembly { mstore(s, 0) } assertFalse(ok(pk, digest, s)); assembly { mstore(s, real) } assertTrue(ok(pk, digest, s));
        for (uint256 more = 1; more < 100; ++more) assertFalse(ok(pk, digest, bytes.concat(s, new bytes(more))));
    }
}
