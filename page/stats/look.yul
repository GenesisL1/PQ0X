// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Reads many wallets with one question, for the page Stats. It runs inside of an eth_call and is never on a chain.
// Behind it stand words of 32 bytes: how many accounts there are, the accounts, and the tokens. For each account it gives its coins, the first four answers
// of status(), which are guarded, frozen, epoch and nonce, and what it holds of each token. A token that does not answer gives the highest number there is, which stands for "not known".
object "Look" {
  code {
    let size := sub(codesize(), datasize("Look"))
    codecopy(0, datasize("Look"), size)
    let tokens := add(32, shl(5, mload(0)))
    let out := add(size, 256)                         // between them is room for one answer of status()
    let p := out
    for { let a := 32 } lt(a, tokens) { a := add(a, 32) } {
      let who := mload(a)
      mstore(p, balance(who))
      p := add(p, 32)
      mstore(size, shl(224, 0x200d2ed2))              // status()
      let ok := staticcall(gas(), who, size, 4, size, 256)
      if and(ok, gt(returndatasize(), 255)) {
        for { let i := 0 } lt(i, 128) { i := add(i, 32) } { mstore(add(p, i), mload(add(size, i))) }
      }
      p := add(p, 128)
      for { let t := tokens } lt(t, size) { t := add(t, 32) } {
        mstore(size, shl(224, 0x70a08231))            // balanceOf(address)
        mstore(add(size, 4), who)
        ok := staticcall(gas(), mload(t), size, 36, size, 32)
        switch and(ok, gt(returndatasize(), 31)) case 0 { mstore(p, not(0)) } default { mstore(p, mload(size)) }
        p := add(p, 32)
      }
    }
    return(out, sub(p, out))
  }
}
