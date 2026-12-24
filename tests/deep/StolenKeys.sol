// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
/// In the place of the real checker, for proofs only: whoever holds a stolen key can sign anything with it, and nobody can sign with another key.
/// Which keys are stolen stands in this contract's storage, written by the proof.
contract SLHDSA128sVerifier {
    mapping(bytes32 => bool) public stolen;
    function steal(bytes32 key, bool yes) external { stolen[key] = yes; }
    function verify(bytes calldata pk, bytes32, bytes calldata) external view returns (bytes4) {
        return pk.length == 32 && stolen[bytes32(pk)] ? this.verify.selector : bytes4(0xffffffff);
    }
}
