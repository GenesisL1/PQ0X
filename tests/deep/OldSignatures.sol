// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
/// In the place of the real checker, for tests only. A signature is a note that a key has signed a digest. Notes are public and stay for ever, so everybody can use every signature that was ever made.
contract SLHDSA128sVerifier {
    mapping(bytes32 => mapping(bytes32 => bool)) public signed;
    function sign(bytes32 key, bytes32 digest) external { signed[key][digest] = true; }
    function verify(bytes calldata pk, bytes32 digest, bytes calldata) external view returns (bytes4) {
        return pk.length == 32 && signed[bytes32(pk)][digest] ? this.verify.selector : bytes4(0xffffffff);
    }
}
