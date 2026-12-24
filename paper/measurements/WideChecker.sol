// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;

// An example for the paper, and no part of the wallet: a signature checker whose public keys do not fit into the 32 bytes that an
// account keeps for a key. The account keeps a hash of the scheme and the public key, and every signature brings the public key along.
// The scheme here asks for two signatures by two keys of SLH-DSA-SHA2-128s, so a public key has 64 bytes and a signature 15,712.
//
// Until a given time it also accepts ordinary keys of 32 bytes. Then an account can move here with its old keys and replace them one after
// the other, in transactions that stay small. Afterwards the old scheme does not count any more.

interface IChecker { function verify(bytes calldata key, bytes32 digest, bytes calldata signature) external view returns (bytes4); }

contract WideChecker {
    bytes32 private constant KEY = keccak256("PQ0X/0.15/KEY");
    bytes32 private constant SCHEME = keccak256("2 x SLH-DSA-SHA2-128s");
    IChecker private immutable ONE;
    uint256 private immutable UNTIL;

    constructor(IChecker one, uint256 until) { ONE = one; UNTIL = until; }

    function verify(bytes calldata key, bytes32 digest, bytes calldata signature) external view returns (bytes4) {
        if (signature.length == 7856 && block.timestamp < UNTIL) return ONE.verify(key, digest, signature);
        if (key.length != 32 || signature.length != 64 + 2 * 7856) return 0xffffffff;
        bytes calldata long = signature[:64];
        if (keccak256(abi.encode(KEY, SCHEME, long)) != bytes32(key)) return 0xffffffff;
        for (uint256 i; i < 2; ++i) {
            bytes calldata part = signature[64 + i * 7856:64 + (i + 1) * 7856];
            if (ONE.verify(long[i * 32:(i + 1) * 32], digest, part) != IChecker.verify.selector) return 0xffffffff;
        }
        return IChecker.verify.selector;
    }
}
