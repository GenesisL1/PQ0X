// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
// Subject to security audit.
pragma solidity 0.8.26;

/*
 * SLH-DSA-SHA2-128s signature verification (FIPS 205), for PQ0X.
 *
 * FIPS 205 Algorithms 20 (slh_verify_internal) and 24 (slh_verify, pure, with a context of 0 to 255 bytes),
 * parameter set SLH-DSA-SHA2-128s: n 16, h 63, d 7, h' 9, a 12, k 14, lg_w 4, m 30; signatures of 7,856
 * bytes, public keys of 32 (PK.seed | PK.root). Security category 1. Stateless: one key signs any number
 * of messages.
 *
 * Every hash is SHA-256 (FIPS 205 Section 11.2.1, security category 1), computed by the SHA-256 contract
 * that every EVM has had at address 0x02 since 2015; nothing else is called. F, H and T_l are
 * Trunc_16(SHA-256(PK.seed | 0^48 | ADRSc | M)); H_msg is MGF1-SHA-256 over SHA-256(R | PK.seed | PK.root | M').
 * The signature is read in place from calldata.
 *
 * Cost. Almost all of it is WOTS+ hash chains (about 1,870 steps per signature). A step here is one 32-byte
 * store of its address and one call whose output lands where the next step reads its input, with the chain
 * unrolled in blocks of 8, 4, 2 and 1 steps: about 265 gas, of which 208 are the call itself (100 for the
 * warm call, 108 for hashing four words). Verification costs about 0.76 million gas on average.
 *
 * tests/test_checker.py runs it against NIST's ACVP sigVer vectors for this parameter set (pure and internal
 * interfaces) and against pq0x/slh.py.
 */
library SLHDSA128s {
    uint256 internal constant SIG_BYTES = 7856;

    /// @notice FIPS 205 Algorithm 20: verifies `sig` over the formatted message M'.
    /// @param pk PK.seed (high 16 bytes) and PK.root (low 16 bytes)
    function verifyInternal(bytes32 pk, bytes memory mPrime, bytes calldata sig) internal view returns (bool ok) {
        if (sig.length != SIG_BYTES) return false;
        assembly ("memory-safe") {
            // Memory, from p (the free pointer): the F and H input at b = p, the T_len and T_k input at b + 0x80,
            // a 32-byte output at b + 0x340, the H_msg input at b + 0x360. Each input is PK.seed (16 bytes) | 0^48 |
            // ADRSc (22 bytes, from +64) | M (from +86). ADRSc is written as a 32-byte store at +54 of a word whose
            // low 22 bytes are ADRSc and whose top 10 bytes are zeros of the prefix. In that word the fields sit at
            // bits: layer 168, tree 104, type 96, key pair 64, chain or tree height 32, hash or tree index 0.
            // Every hash goes to the SHA-256 contract at 0x02; a failed call leaves `g` zero and the signature fails.

            // SHA-256(buf[0:len]) for H_msg; reverts if the call fails.
            function sha(buf, len, out) -> r {
                if iszero(staticcall(gas(), 2, buf, len, out, 0x20)) { revert(0, 0) }
                r := mload(out)
            }

            // `steps` steps of a WOTS+ chain from x (16 bytes, high), with w the ADRSc word of the first step.
            // Each step's hash is written straight back as the next step's input (its low 16 bytes fall beyond the
            // 102 bytes hashed), so a step is one ADRSc store and one call. Unrolled in blocks of 8, 4, 2 and 1.
            function chain(b, x, w, steps) -> y, g {
                let b54 := add(b, 54)
                let b86 := add(b, 86)
                mstore(b86, x)
                g := 1
            if and(steps, 8) {
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
            }
            if and(steps, 4) {
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
            }
            if and(steps, 2) {
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
            }
            if and(steps, 1) {
                mstore(b54, w) g := and(g, staticcall(gas(), 2, b, 102, b86, 32)) w := add(w, 1)
            }
                y := and(mload(b86), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
            }

            // xmss_pkFromSig (Algorithm 11) with wots_pkFromSig (Algorithm 8), for the XMSS signature at sigOff of
            // message msg (16 bytes, high), at layer/tree, leaf index leaf.
            function xmssPk(b, sigOff, msg, layer, tree, leaf) -> node, good {
                let b2 := add(b, 0x80)
                let kp := or(or(shl(168, layer), shl(104, tree)), shl(64, leaf))              // type WOTS_HASH (0)
                let csum := 0
                good := 1
                for { let i := 0 } lt(i, 35) { i := add(i, 1) } {
                    let d
                    switch lt(i, 32)
                    case 1 {
                        d := and(shr(sub(252, shl(2, i)), msg), 15)
                        csum := add(csum, sub(15, d))
                    }
                    default { d := and(shr(sub(12, shl(2, sub(i, 32))), shl(4, csum)), 15) }
                    let x := and(calldataload(add(sigOff, shl(4, i))), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                    if lt(d, 15) {
                        let g
                        x, g := chain(b, x, or(kp, or(shl(32, i), d)), sub(15, d))
                        good := and(good, g)
                    }
                    mstore(add(b2, add(86, shl(4, i))), x)                  // chain end i of the T_len input
                }
                let out := add(b, 0x340)
                mstore(add(b2, 54), or(kp, shl(96, 1)))                     // type WOTS_PK (1)
                good := and(good, staticcall(gas(), 2, b2, 646, out, 32))
                node := and(mload(out), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                let tw := or(or(shl(168, layer), shl(104, tree)), shl(96, 2))   // type TREE (2)
                let authOff := add(sigOff, 560)
                for { let k := 0 } lt(k, 9) { k := add(k, 1) } {
                    let au := and(calldataload(add(authOff, shl(4, k))), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                    switch and(shr(k, leaf), 1)
                    case 0 { mstore(add(b, 86), or(node, shr(128, au))) }
                    default { mstore(add(b, 86), or(au, shr(128, node))) }
                    mstore(add(b, 54), or(tw, or(shl(32, add(k, 1)), shr(add(k, 1), leaf))))
                    good := and(good, staticcall(gas(), 2, b, 118, out, 32))
                    node := and(mload(out), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                }
            }

            // fors_pkFromSig (Algorithm 17) for the FORS signature at sigOff and the digest dg (md in its top 21 bytes).
            function forsPk(b, sigOff, dg, tree, leaf) -> pkf, good {
                let b2 := add(b, 0x80)
                let out := add(b, 0x340)
                let base := or(or(shl(104, tree), shl(96, 3)), shl(64, leaf))            // type FORS_TREE (3)
                good := 1
                for { let i := 0 } lt(i, 14) { i := add(i, 1) } {
                    let ind := and(shr(sub(244, mul(12, i)), dg), 0xfff)
                    let off := add(sigOff, mul(i, 208))
                    let li := add(shl(12, i), ind)
                    mstore(add(b, 86), and(calldataload(off), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000))
                    mstore(add(b, 54), or(base, li))                                 // tree height 0, index li
                    good := and(good, staticcall(gas(), 2, b, 102, out, 32))
                    let node := and(mload(out), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                    for { let j := 0 } lt(j, 12) { j := add(j, 1) } {
                        let au := and(calldataload(add(off, shl(4, add(j, 1)))), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                        switch and(shr(j, ind), 1)
                        case 0 { mstore(add(b, 86), or(node, shr(128, au))) }
                        default { mstore(add(b, 86), or(au, shr(128, node))) }
                        mstore(add(b, 54), or(base, or(shl(32, add(j, 1)), shr(add(j, 1), li))))
                        good := and(good, staticcall(gas(), 2, b, 118, out, 32))
                        node := and(mload(out), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
                    }
                    mstore(add(b2, add(86, shl(4, i))), node)                         // root i of the T_k input
                }
                mstore(add(b2, 54), or(or(shl(104, tree), shl(96, 4)), shl(64, leaf)))  // type FORS_ROOTS (4)
                good := and(good, staticcall(gas(), 2, b2, 310, out, 32))
                pkf := and(mload(out), 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000)
            }

            let mask := 0xffffffffffffffffffffffffffffffff00000000000000000000000000000000
            let b := mload(0x40)
            let m := add(b, 0x360)          // H_msg and MGF1 input
            let seed := and(pk, mask)
            let root := shl(128, pk)
            mstore(b, seed)
            mstore(add(b, 32), 0)
            mstore(add(b, 0x80), seed)
            mstore(add(b, 0xa0), 0)

            // digest = MGF1-SHA-256(R | PK.seed | SHA-256(R | PK.seed | PK.root | M'), 30)
            let r := and(calldataload(sig.offset), mask)
            mstore(m, r)
            mstore(add(m, 16), seed)
            mstore(add(m, 32), root)
            let len := mload(mPrime)
            for { let i := 0 } lt(i, len) { i := add(i, 32) } {
                mstore(add(add(m, 48), i), mload(add(add(mPrime, 32), i)))
            }
            let out := add(b, 0x340)
            let hm := sha(m, add(48, len), out)
            mstore(m, r)
            mstore(add(m, 16), seed)
            mstore(add(m, 32), hm)
            mstore(add(m, 64), 0)
            let dg := sha(m, 68, out)

            let idxTree := and(shr(32, dg), sub(shl(54, 1), 1))     // bytes 21..27 mod 2^54
            let idxLeaf := and(shr(16, dg), 511)                     // bytes 28..29 mod 2^9
            let node, good := forsPk(b, add(sig.offset, 16), dg, idxTree, idxLeaf)
            let htOff := add(sig.offset, 2928)
            let g
            node, g := xmssPk(b, htOff, node, 0, idxTree, idxLeaf)
            good := and(good, g)
            for { let j := 1 } lt(j, 7) { j := add(j, 1) } {
                idxLeaf := and(idxTree, 511)
                idxTree := shr(9, idxTree)
                node, g := xmssPk(b, add(htOff, mul(j, 704)), node, j, idxTree, idxLeaf)
                good := and(good, g)
            }
            ok := and(good, eq(node, root))
        }
    }

    /// @notice FIPS 205 Algorithm 24, pure SLH-DSA: M' = 0x00 | len(ctx) | ctx | M.
    function verify(bytes32 pk, bytes memory message, bytes memory ctx, bytes calldata sig) internal view returns (bool) {
        if (ctx.length > 255) return false;
        return verifyInternal(pk, abi.encodePacked(bytes1(0), uint8(ctx.length), ctx, message), sig);
    }
}

/// @notice SLH-DSA-SHA2-128s verifier with the interface of ERC-7913: verify(pk, hash, sig) returns its own
///         selector for a valid signature and 0xffffffff otherwise.
contract SLHDSA128sVerifier {
    string public constant ALGORITHM = "SLH-DSA-SHA2-128s";

    /// @notice Pure SLH-DSA with an empty context over the 32-byte message `hash`.
    function verify(bytes calldata pk, bytes32 hash, bytes calldata signature) external view returns (bytes4) {
        if (pk.length != 32) return 0xffffffff;
        return SLHDSA128s.verify(bytes32(pk), abi.encodePacked(hash), "", signature)
            ? this.verify.selector
            : bytes4(0xffffffff);
    }

    /// @notice FIPS 205 Algorithm 24 for any message and context.
    function verifyMessage(bytes calldata pk, bytes calldata message, bytes calldata ctx, bytes calldata signature)
        external
        view
        returns (bool)
    {
        return pk.length == 32 && SLHDSA128s.verify(bytes32(pk), message, ctx, signature);
    }

    /// @notice FIPS 205 Algorithm 20 for an already formatted message M'.
    function verifyInternal(bytes calldata pk, bytes calldata mPrime, bytes calldata signature)
        external
        view
        returns (bool)
    {
        return pk.length == 32 && SLHDSA128s.verifyInternal(bytes32(pk), mPrime, signature);
    }
}
