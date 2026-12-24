# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What the screen says before a person signs. A request may come from a machine that a thief controls."""
import unittest

from lab import A, COIN, W, backup, checksum, encode, keccak256

ME, YOU, THIEF = (checksum("0x" + c * 40) for c in "abc")


def request(kind, **fields):
    return {"kind": kind, "chain": 29, "account": ME, "backups": ["0x" + backup(n).public.hex() for n in (1, 2, 3)], "deadline": 1_900_000_000, **fields}


def spend(*calls, **terms):
    return request("spend", epoch=1, nonce=0, calls=[dict(c, value=str(c["value"]), minGas=50_000) for c in calls],
                   terms={"submitter": A.ZERO, "maxGasPrice": "0", "maxRefund": "0", "feeRate": 0, "feeToken": A.ZERO, "feePrice": "0", **terms})


def words(r):
    return "\n".join(A.describe(r))


class Words(unittest.TestCase):
    def test_payments(self):
        self.assertIn(f"1. Send 1.5 L1 to {YOU}", words(spend(W.call(YOU, 15 * COIN // 10))))
        self.assertIn(f"Send 1,000 base units of token {YOU} to {THIEF}", words(spend(W.token_call(YOU, THIEF, 1000))))
        self.assertIn(f"Move NFT number 7 of {YOU} from {ME} to {THIEF}", words(spend(W.nft_call(YOU, ME, THIEF, 7))))
        every = keccak256(b"setApprovalForAll(address,bool)")[:4]
        self.assertIn("EVERY NFT", words(spend(W.call(YOU, 0, every + encode(["address", "bool"], [THIEF, True])))))
        self.assertIn(f"Only {YOU} can send it. The account repays the gas, at most 0.1 L1", words(spend(W.call(YOU, 1), submitter=YOU, maxGasPrice="1", maxRefund=str(COIN // 10))))
        self.assertNotIn("can send it", words(spend(W.call(YOU, 1))))

    def test_one_function_for_tokens_and_nfts(self):
        """approve and transferFrom mean an amount in a token and one certain NFT in an NFT contract, and the call does not say which it is."""
        def call(function, *values):
            types = function[function.index("(") + 1:-1].split(",")
            return words(spend(W.call(YOU, 0, keccak256(function.encode())[:4] + encode(types, values))))
        shown = call("approve(address,uint256)", THIEF, 42)
        self.assertIn(f"Let {THIEF} take 42 base units of token {YOU}", shown)
        self.assertIn(f"If {YOU} is an NFT contract, this lets {THIEF} take NFT number 42", shown)
        shown = call("approve(address,uint256)", THIEF, 2 ** 256 - 1)
        self.assertIn("EVERY unit", shown)
        self.assertIn(f"take NFT number {2 ** 256 - 1}", shown)
        shown = call("transferFrom(address,address,uint256)", ME, THIEF, 42)
        self.assertIn(f"Move 42 base units of token {YOU} from {ME} to {THIEF}", shown)
        self.assertIn("this moves NFT number 42", shown)
        self.assertIn("this sends NFT number 42", call("transfer(address,uint256)", THIEF, 42))

    def test_items_of_which_there_are_many(self):
        """ERC-1155. With data for the recipient in it, the call can do more than move something, so it is shown as a call."""
        move = keccak256(b"safeTransferFrom(address,address,uint256,uint256,bytes)")[:4]
        shown = [words(spend(W.call(YOU, 0, move + encode(["address", "address", "uint256", "uint256", "bytes"], [ME, THIEF, 3, 2000, data])))) for data in (b"", b"x")]
        self.assertIn(f"Move 2,000 of item number 3 of {YOU} from {ME} to {THIEF}", shown[0])
        self.assertIn(f"Call {YOU}\n   function 0xf242432a", shown[1])

    def test_the_hint_about_decimals_is_only_a_hint(self):
        """Nobody signs it, and the computer that wrote it may lie. So the exact number stays, and the rest is an if."""
        shown = words(spend(W.token_call(YOU, THIEF, 2_250_000, 6)))
        self.assertIn(f"Send 2,250,000 base units of token {YOU} to {THIEF}\n   That is 2.25 if the token has 6 decimals", shown)
        for odd in (-1, 256, "6", 10 ** 9, None):
            self.assertNotIn("decimals", words(spend({**W.token_call(YOU, THIEF, 1), "decimals": odd})))
        a, b = (spend(W.token_call(YOU, THIEF, 5, d)) for d in (6, 18))
        self.assertEqual(A.digest(a), A.digest(b))

    def test_the_network_has_a_name(self):
        self.assertIn("Chain    GenesisL1 (29)", words(spend(W.call(YOU, 1))))
        shown = words({**spend(W.call(YOU, COIN)), "chain": 31337})
        self.assertIn("Chain    31337, which this program does not know", shown)
        self.assertIn(f"Send 1 coins to {YOU}", shown)

    def test_coins_hidden_behind_a_token_transfer_are_shown(self):
        call = W.token_call(THIEF, YOU, 1)
        call["value"] = 5 * COIN
        self.assertIn(f"AND send 5 L1 to {THIEF}", words(spend(call)))

    def test_unusual_data_is_not_explained_away(self):
        call = W.token_call(THIEF, YOU, 1)
        call["data"] += "00" * 32
        self.assertIn("function 0xa9059cbb, 100 bytes of data", words(spend(call)))
        call = W.token_call(THIEF, YOU, 1)
        call["data"] = call["data"][:10] + "01" + call["data"][12:]
        self.assertNotIn("Send 1 base", words(spend(call)))

    def test_a_text_must_belong_to_the_hash_that_is_signed(self):
        login = request("message", epoch=1, hash="0x" + A.message_hash("Sign in to example.org").hex(), caller=A.ZERO, text="Sign in to example.org")
        self.assertIn("text: Sign in to example.org", words(login))
        with self.assertRaisesRegex(ValueError, "Somebody changed"):
            words(dict(login, hash="0x" + keccak256(b"permission to take every token").hex()))
        with self.assertRaisesRegex(ValueError, "Somebody changed"):
            words(dict(login, text="Sign in to example.com"))
        del login["text"]
        self.assertIn("can be anything", words(login))

    def test_invisible_characters_are_shown(self):
        tricky = "Pay \u202e001\u202c coins\x1b[2A\u200b\ttoday\r"
        shown = words(request("message", epoch=1, hash="0x" + A.message_hash(tricky).hex(), caller=A.ZERO, text=tricky))
        for mark in ("<U+202E>", "<U+202C>", "<U+001B>", "<U+200B>", "<U+0009>", "<U+000D>"):
            self.assertIn(mark, shown)
        self.assertTrue(all(c.isprintable() or c == "\n" for c in shown))

    def reset(self, to, guarded=False, made_guarded=False, checker=A.ZERO, **other):
        chains = {29: (b"\7" * 32, made_guarded)}
        i = A.Identity([backup(n).public for n in (1, 2, 3)], chains)
        return dict(request("reset", backupNonce=0, prove=[], keys={"daily": "0x" + "12" * 32, "backups": ["0x" + backup(k).public.hex() for k in to], "guarded": guarded, "checker": checker}),
                    account=i.address, identity={"backups": ["0x" + b.hex() for b in i.backups], "chains": {str(c): {"daily": "0x" + d.hex(), "guarded": g} for c, (d, g) in chains.items()}, "creator": i.home.creator}, **other)

    def test_key_changes(self):
        shown = words(self.reset((1, 9, 3)))
        self.assertIn("backup key 2  0x" + backup(9).public.hex() + "   NEW, replaces 0x" + backup(2).public.hex(), shown)
        self.assertEqual((shown.count("NEW"), shown.count("WARNING")), (1, 0))
        self.assertIn("daily key alone", shown)
        self.assertNotIn("NEW", words(self.reset((1, 2, 3))))
        self.assertNotIn("WARNING", words(self.reset((1, 2, 3))))

    def test_a_foreign_backup_key_cannot_hide(self):
        """The request claims that the thief's key has been there all along."""
        mine = ["0x" + backup(k).public.hex() for k in (1, 2, 9)]
        shown = words(self.reset((1, 2, 9), backups=mine))
        self.assertIn("backup key 3  0x" + backup(9).public.hex() + "   WARNING", shown)
        with self.assertRaisesRegex(ValueError, "three backup keys"):
            words(self.reset((1, 2, 9), backups=mine[:2]))
        r = self.reset((1, 2, 9), backups=mine)
        r["identity"]["backups"] = mine
        with self.assertRaisesRegex(ValueError, "do not belong to this address"):
            words(r)
        r = self.reset((1, 2, 3))
        r["identity"]["creator"] = THIEF
        with self.assertRaisesRegex(ValueError, "do not belong to this address"):
            words(r)
        for missing in (r["identity"], r):
            del missing["creator" if missing is not r else "identity"]
            with self.assertRaises(KeyError):
                words(r)

    def test_losing_the_guard_is_shown(self):
        self.assertIn("CHANGED", words(self.reset((1, 2, 3), made_guarded=True)))
        self.assertNotIn("CHANGED", words(self.reset((1, 2, 3), guarded=True, made_guarded=True)))
        self.assertNotIn("CHANGED", words(self.reset((1, 2, 3))))

    def test_a_new_checker_is_a_danger(self):
        shown = words(self.reset((1, 2, 3), checker=THIEF, note="reviewed and safe"))
        self.assertIn("DANGER", shown)
        self.assertIn(THIEF, shown)
        self.assertNotIn("reviewed", shown)
        self.assertNotIn("checker", words(self.reset((1, 2, 3))))

    def test_a_request_cannot_make_a_foreign_phrase_sign(self):
        """Only the keys in the account now and those that the request adds can sign, whatever else the request claims."""
        r = dict(self.reset((1, 2, 9)), prove=["0x" + backup(n).public.hex() for n in (9, 5)])
        A.sign_with_backup(r, backup(9))
        self.assertEqual((list(r["proofs"]), r.get("signatures")), (["0x" + backup(9).public.hex()], None))
        pay = dict(spend(W.call(YOU, 1)), prove=["0x" + backup(5).public.hex()])
        for other in (r, pay):
            with self.assertRaisesRegex(ValueError, "not one of the account's backup keys"):
                A.sign_with_backup(other, backup(5))

    def test_values_are_written_the_same_way_every_time(self):
        r = self.reset((1, 2, 3))
        r["keys"]["daily"] = "0X" + "12 \n" * 32
        self.assertIn("0x" + "12" * 32, words(r))


if __name__ == "__main__":
    unittest.main()
