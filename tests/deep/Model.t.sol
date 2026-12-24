// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
import {Test} from "forge-std/Test.sol";
import {PQ0X} from "../src/PQ0X.sol";
import {SLHDSA128sVerifier} from "../src/SLHDSA128s.sol";

contract Tok {
    mapping(address => uint256) public balanceOf; mapping(address => mapping(address => uint256)) public allowance; mapping(address => mapping(address => bool)) public everything;
    uint8 public immutable decimals; bool public tells; mapping(bytes32 => bool) public permitted;
    constructor(uint8 d) { decimals = d; }
    function mint(address a, uint256 n) external { balanceOf[a] += n; }
    function transfer(address to, uint256 n) external returns (bool) { balanceOf[msg.sender] -= n; balanceOf[to] += n; return true; }
    function transferFrom(address a, address to, uint256 n) external returns (bool) { allowance[a][msg.sender] -= n; balanceOf[a] -= n; balanceOf[to] += n; return true; }
    function approve(address s, uint256 n) external returns (bool) { allowance[msg.sender][s] = n; return true; }
    function increaseAllowance(address s, uint256 n) external returns (bool) { allowance[msg.sender][s] += n; return true; }
    function approve(address s) external returns (bool) { everything[msg.sender][s] = true; return true; }
    function authorizeOperator(address s) external { everything[msg.sender][s] = true; }
    function setOperator(address s, bool yes) external returns (bool) { everything[msg.sender][s] = yes; return true; }
    function setApprovalForAll(address s, bool yes) external { everything[msg.sender][s] = yes; }
    function permit(address owner, address s, uint256 n, bytes32 h, bytes calldata sig) external { require(PQ0X(owner).isValidSignature(h, sig) == 0x1626ba7e); allowance[owner][s] = n; }
}
/// Gets the fee, and tries everything while it does.
contract Shop {
    PQ0X a; bytes public again;
    function aim(PQ0X x, bytes calldata data) external { a = x; again = data; }
    receive() external payable { if (address(a) != address(0)) { (bool ok,) = address(a).call{gas: gasleft() - 2000}(again); require(!ok, "came in again"); } }
}
/// Called by a payment. It tries to get into the account again with whatever it was given.
contract Hook {
    PQ0X a; bytes public again; bool public got;
    function aim(PQ0X x, bytes calldata data) external { a = x; again = data; }
    function poke() external payable { if (address(a) == address(0)) return; (bool ok,) = address(a).call(again); if (ok) got = true; }
}

/// What the account ought to be, kept next to what it is. Every signature that was ever made can be used by anybody, in any order.
contract Handler is Test {
    address constant CREATOR = address(0x00000000000000000000000000000000C0FFEE); address constant TO = address(0x7070707070);
    address constant WL1 = 0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22;      // on Base, chain 8453, where the first fee can be paid in it
    bytes constant DEPLOYER_CODE = hex"7fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe03601600081602082378035828234f58015156039578182fd5b8082525050506014600cf3";
    PQ0X public kernel; PQ0X public account; SLHDSA128sVerifier public checker; Tok public tok; Tok public nft; Shop public shop; Hook public hook; address deployer; address constant OTHER = address(0x5e5e5e);

    // the model
    uint64 public epoch = 1; uint64 public nonce; uint64 public backupNonce; bool public frozen; bool public guarded; bytes32 public daily; bytes32[3] public backs;
    mapping(bytes32 => bool) public replaced; mapping(bytes32 => bool) public used; mapping(uint256 => bool) taken; uint256 fresh = 1000;
    struct Fee { address to; uint16 rate; address token; uint96 price; }
    Fee public feeNow; Fee public feeNext; uint256 public feeStart;
    struct Req { uint8 kind; bytes data; uint64 epoch; uint64 nonce; uint64 deadline; address submitter; uint8 what; uint256 n; uint16 rate; uint96 price; bytes32 digest; bool complete; uint128 back; }
    Req[] public reqs; bytes32[] public olds;
    uint256 public paid; uint256 public resets; uint256 public freezes; uint256 public refusedReplays; uint256 public messagesGood; uint256 public approvalsRefused; uint256 public feesPaid; uint256 public feesSet; uint256 public receivers;

    /// PQ0X is installed by its creator, and then the first fee is in force, or by somebody else, and then there is none.
    constructor(bool byCreator) {
        vm.chainId(8453); vm.warp(1_800_000_000);
        vm.etch(WL1, address(new Tok(18)).code); tok = Tok(WL1); address by = byCreator ? CREATOR : address(0xe15e);
        if (byCreator) feeNext = Fee(CREATOR, 10, WL1, 1 ether);
        address d = address(uint160(uint256(keccak256(abi.encodePacked(hex"d694", CREATOR, hex"80")))));
        vm.etch(d, DEPLOYER_CODE); deployer = d; bytes memory code = abi.encodePacked(bytes32(0), type(PQ0X).creationCode);
        vm.prank(by, by); (bool ok, bytes memory r) = d.call(code); require(ok);
        kernel = PQ0X(address(bytes20(r))); checker = SLHDSA128sVerifier(kernel.CHECKER());
        daily = key(); backs = [key(), key(), key()];
        PQ0X.Path memory p; PQ0X.Pair memory none; PQ0X.Genesis memory g = PQ0X.Genesis(daily, false);
        account = PQ0X(kernel.activate(g, backs, p, 0, none, kernel.accountRoot(g, backs, p, 0)));
        nft = new Tok(0); shop = new Shop(); hook = new Hook();
        vm.deal(address(account), 1000 ether); tok.mint(address(account), 1e24); nft.mint(address(account), 1e24);
    }
    function key() internal returns (bytes32) { return bytes32(++fresh); }
    /// Every request ends at a time of its own. So no two of them are the same, and the model always knows which one it was: the signatures here all look alike.
    function end(uint256 at) internal returns (uint64) { while (taken[at]) ++at; taken[at] = true; return uint64(at); }
    function submitterOf(uint8 who) internal pure returns (address) { return address(uint160(0xabc000 + who % 3)); }

    // ------------------------------------------------------------------ what the owner signs

    function signPayment(uint8 what, uint128 n, uint16 rate, uint8 who, uint32 ttl, uint8 k, bool back) external {
        what = what % 12; k = k % 3;
        PQ0X.Call[] memory c = new PQ0X.Call[](1); address s = submitterOf(who);
        uint256 have = tok.balanceOf(address(account));
        c[0] = what == 0 ? PQ0X.Call(TO, uint256(n) % 3 ether, "", 2300) : what == 1 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0xa9059cbb, TO, uint256(n) % 1e21), 60000)
            : what == 2 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0x095ea7b3, s, n), 60000) : what == 3 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0x39509351, s, n), 60000)
            : what == 4 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0xdaea85c5, s), 60000) : what == 5 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0x959b8c3f, s), 60000)
            : what == 6 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0x558a7297, s, n % 2 == 1), 60000) : what == 7 ? PQ0X.Call(address(tok), 0, abi.encodeWithSelector(0xa22cb465, s, n % 2 == 1), 60000)
            : what == 8 ? PQ0X.Call(address(nft), 0, abi.encodeWithSelector(0xa22cb465, s, true), 60000) : what == 9 ? PQ0X.Call(address(hook), uint256(n) % 1 ether, abi.encodeWithSelector(Hook.poke.selector), 200000)
            : what == 10 ? PQ0X.Call(address(nft), 0, abi.encodeWithSelector(0xa9059cbb, TO, uint256(n) % 1e21), 60000)
            : PQ0X.Call(address(kernel), 0, own(n), 60000);                       // the account is the one that gets the fee, or it is not
        have; Fee memory f = current();
        bool price = who % 5 == 4 && f.price != 0;
        uint128 most = !back ? 0 : who % 3 == 0 ? 0.00001 ether : 0.01 ether;
        PQ0X.Terms memory t = PQ0X.Terms(end(block.timestamp + ttl % 2 days), who % 2 == 0 || back ? s : address(0), back ? 3 gwei : 0, most, price ? 0 : rate % 60, price ? f.token : address(0), price ? f.price : 0);
        bytes32 digest = account.operationHash(c, t);
        bool complete = ttl % 9 != 8; if (complete || ttl % 2 == 0) checker.sign(daily, digest); if (guarded && (complete || ttl % 2 == 1)) checker.sign(backs[k], digest); if (!guarded && ttl % 2 == 0) complete = true;
        PQ0X.Auth memory a; a.signature = "s"; if (guarded) { a.k = k; a.backups = backs; a.backupSignature = "s"; }
        reqs.push(Req(0, abi.encodeCall(PQ0X.execute, (c, t, a)), epoch, nonce, t.deadline, t.submitter, what, what == 0 || what == 9 ? c[0].value : what == 1 || what == 10 ? uint256(n) % 1e21 : n, t.feeRate, t.feePrice, digest, complete, most));
    }
    function signReset(uint8 which, bool newDaily, bool g, uint8 pair, uint32 ttl) external {
        PQ0X.Keys memory n; n.daily = newDaily ? key() : daily; n.backups = backs; if (which % 5 < 3) n.backups[which % 5] = key(); if (which % 5 == 3) (n.backups[0], n.backups[1]) = (n.backups[1], n.backups[0]);
        if (which % 7 == 6) n.daily = backs[0];                                   // mixes that must not work
        bool complete = pair % 8 != 7; if (which % 11 == 10) { n.backups[1] = n.backups[0]; complete = false; }
        if (which % 13 == 12 && olds.length != 0) { n.daily = olds[ttl % olds.length]; complete = false; }
        if (which % 17 == 16 && olds.length != 0) { n.backups[2] = olds[ttl % olds.length]; complete = false; }
        n.guarded = g; n.deadline = end(block.timestamp + ttl % 4 days);
        (uint8 i, uint8 j) = pair % 3 == 0 ? (0, 1) : pair % 3 == 1 ? (0, 2) : (1, 2);
        bytes32 digest = account.resetHash(n); if (pair % 8 != 7 || pair % 16 == 7) checker.sign(backs[i], digest); if (pair % 8 != 7 || pair % 16 == 15) checker.sign(backs[j], digest);
        bytes32 accept = keccak256(abi.encode(keccak256("PQ0X/0.15/ACCEPT"), digest)); uint256 many;
        if (n.daily != daily) { checker.sign(n.daily, accept); ++many; }
        for (uint256 x; x < 3; ++x) if (n.backups[x] != backs[x]) { checker.sign(n.backups[x], accept); ++many; }
        reqs.push(Req(1, abi.encodeCall(PQ0X.reset, (n, backs, PQ0X.Pair(i, j, "s", "s"), new bytes[](many))), epoch, backupNonce, n.deadline, address(0), 0, 0, 0, 0, digest, complete, 0));
    }
    function signFreeze(uint8 k, uint32 ttl) external {
        k = k % 3; uint64 until = end(block.timestamp + ttl % 30 days); bytes32 digest = account.freezeHash(until); checker.sign(backs[k], digest);
        reqs.push(Req(2, abi.encodeCall(PQ0X.freeze, (backs, k, until, "s")), epoch, backupNonce, until, address(0), 0, 0, 0, 0, digest, true, 0));
    }

    // ------------------------------------------------------------------ what anybody does

    function current() public view returns (Fee memory) { return block.timestamp < feeStart ? feeNow : feeNext; }
    /// Who may name the next receiver: the one who gets the fee now, or the creator as long as nobody does.
    function may() public view returns (address) { return feeNext.to == address(0) ? CREATOR : feeNext.to; }
    /// What the account itself does with the fee: it announces another one, or passes it on.
    function own(uint256 n) internal view returns (bytes memory) { return n % 4 < 2 ? abi.encodeCall(PQ0X.setServiceFee, (ownRate(n), address(0), 0)) : abi.encodeCall(PQ0X.setFeeReceiver, (n % 4 == 2 ? address(shop) : OTHER)); }
    function ownRate(uint256 n) internal pure returns (uint16) { return uint16(n >> 8) % 52; }
    struct Seen { uint256 coins; uint256 tokens; uint256 shopCoins; uint256 shopTokens; uint256 s; uint256 allow; uint256 mine; }
    function look(address s) internal view returns (Seen memory) { return look(s, address(shop)); }
    function look(address s, address gets) internal view returns (Seen memory) { return Seen(address(account).balance, tok.balanceOf(address(account)), gets.balance, tok.balanceOf(gets), s.balance, tok.allowance(address(account), s), tok.balanceOf(s)); }

    function submit(uint256 i, uint8 who, uint8 aim) external {
        if (reqs.length == 0) return;
        i = bound(i, 0, reqs.length - 1); Req memory r = reqs[aim % 3 == 0 ? reqs.length - 1 : i]; address s = r.submitter != address(0) && who % 4 != 3 ? r.submitter : submitterOf(who);
        if (aim % 7 == 1) { bytes memory other = reqs[bound(uint256(keccak256(abi.encode(i))), 0, reqs.length - 1)].data; hook.aim(account, other); shop.aim(account, other); }
        Fee memory f = current(); Seen memory a = look(s, f.to); vm.txGasPrice(1 gwei); vm.prank(s);
        (bool ok, bytes memory out) = address(account).call(r.data);
        if (!ok) { if (used[r.digest]) ++refusedReplays; if (r.kind == 0 && bytes4(out) == PQ0X.ApprovalTooLarge.selector) ++approvalsRefused; require(!must(r, f, s, a), "a good request was refused"); same(); return; }
        // it went through, so every one of these has to be true
        require(r.complete, "too few keys, or keys that do not go together"); require(!used[r.digest], "a signature was used twice"); used[r.digest] = true;
        require(block.timestamp <= r.deadline, "too late"); require(r.submitter == address(0) || r.submitter == s, "somebody else sent it");
        if (r.kind == 0) {
            require(!frozen && r.epoch == epoch && r.nonce == nonce, "not the payment that is next"); ++nonce; ++paid;
            Seen memory b = look(s, f.to); uint256 refund = abi.decode(out, (uint256));
            require(r.price != 0 && f.price != 0 ? f.price <= r.price : f.rate <= r.rate, "a fee above the signed one");
            uint256 rate = r.price != 0 && f.price != 0 ? 0 : f.rate; uint256 flat = r.price != 0 && f.price != 0 ? f.price : 0;
            uint256 value = r.what == 0 || r.what == 9 ? r.n : 0; uint256 sent = r.what == 1 ? r.n : 0;
            require(a.coins - b.coins <= value + value * rate / 10000 + refund, "more coins left than was signed"); require(refund <= r.back, "a refund above the signed one");
            bool self = f.to == address(account);                                  // it pays the fee to itself
            require(a.tokens - b.tokens == sent + (self ? 0 : sent * rate / 10000 + flat), "more tokens left than was signed"); if (rate + flat != 0) ++feesPaid;
            if (!self) require(b.shopTokens - a.shopTokens == sent * rate / 10000 + flat, "the shop got another share");
            if (!self) require(b.shopCoins - a.shopCoins <= value * rate / 10000, "the shop got more coins");
            if (r.what == 11) { require(feeNext.to == address(account), "an account that does not get the fee has changed it"); if (r.n % 4 < 2) announced(ownRate(r.n), address(0), 0); else named(r.n % 4 == 2 ? address(shop) : OTHER); }
            if (r.what == 2 || r.what == 3) require(b.allow <= a.tokens - flat || r.n == 0, "an approval beyond the balance");
            require(!tok.everything(address(account), s), "an approval of everything");
        } else if (r.kind == 1) {
            require(r.nonce == backupNonce, "an old reset"); (PQ0X.Keys memory n,,,) = abi.decode(cut(r.data), (PQ0X.Keys, bytes32[3], PQ0X.Pair, bytes[])); ++resets;
            if (n.daily != daily) { replaced[daily] = true; olds.push(daily); }
            for (uint256 x; x < 3; ++x) if (backs[x] != n.backups[0] && backs[x] != n.backups[1] && backs[x] != n.backups[2]) { replaced[backs[x]] = true; olds.push(backs[x]); }
            daily = n.daily; backs = n.backups; guarded = n.guarded; frozen = false; ++epoch; nonce = 0; ++backupNonce;
            require(!replaced[daily] && !replaced[backs[0]] && !replaced[backs[1]] && !replaced[backs[2]], "a replaced key came back");
        } else { require(!frozen && r.nonce == backupNonce, "an old freeze"); frozen = true; ++freezes; }
        require(!hook.got(), "a payment inside a payment");
        same();
    }
    /// A request that is good now has to go through, so that the rules above are no excuse for a contract that refuses everything.
    function must(Req memory r, Fee memory f, address s, Seen memory a) internal view returns (bool) {
        if (!r.complete || used[r.digest] || block.timestamp > r.deadline || (r.submitter != address(0) && r.submitter != s)) return false;
        if (r.kind == 2) return !frozen && r.nonce == backupNonce;
        if (r.kind == 1) {
            if (r.nonce != backupNonce) return false;
            (PQ0X.Keys memory n,,,) = abi.decode(cut(r.data), (PQ0X.Keys, bytes32[3], PQ0X.Pair, bytes[]));
            for (uint256 x; x < 3; ++x) if (n.daily == n.backups[x] || n.daily == backs[x]) return false;
            return true;
        }
        if (frozen || r.epoch != epoch || r.nonce != nonce) return false;
        bool flat = r.price != 0 && f.price != 0; if (flat ? f.price > r.price || f.token != address(tok) : f.rate > r.rate) return false;
        uint256 value = r.what == 0 || r.what == 9 ? r.n : 0; uint256 sent = r.what == 1 ? r.n : 0;
        if (a.coins < value + value / 200 + 0.01 ether || a.tokens < sent + sent / 200 + (flat ? f.price : 0)) return false;
        if (r.what == 10) return nft.balanceOf(address(account)) >= r.n;
        if (r.what == 4 || r.what == 5) return false;
        if (r.what == 11) return feeNext.to == address(account) && (r.n % 4 > 1 || ownRate(r.n) <= 50);
        if (r.what == 6 || r.what == 7) return r.n % 2 == 0;
        if (r.what == 2) return r.n <= a.tokens - (flat ? f.price : 0);
        if (r.what == 3) return a.allow + r.n <= a.tokens - (flat ? f.price : 0) && r.submitter != address(0);
        return true;
    }
    /// The payment after this one is signed already, and the contract that this one calls tries to send it in the middle of this one.
    function nested(uint96 n) external {
        PQ0X.Terms memory t; t.deadline = end(block.timestamp + 1 hours); t.feeRate = 50; PQ0X.Auth memory a; a.signature = "s"; if (guarded) { a.backups = backs; a.backupSignature = "s"; }
        PQ0X.Call[] memory second = new PQ0X.Call[](1); second[0] = PQ0X.Call(TO, uint256(n) % 1 ether, "", 2300);
        bytes32 d2 = keccak256(abi.encode(keccak256("PQ0X/0.15/SPEND"), block.chainid, address(account), epoch, nonce + 1, keccak256(abi.encode(second)), t)); checker.sign(daily, d2); if (guarded) checker.sign(backs[0], d2);
        bytes memory data = abi.encodeCall(PQ0X.execute, (second, t, a)); hook.aim(account, data); shop.aim(account, data);
        PQ0X.Call[] memory first = new PQ0X.Call[](1); first[0] = PQ0X.Call(address(hook), uint256(n) % 1 ether, abi.encodeWithSelector(Hook.poke.selector), 400000);
        bytes32 d1 = account.operationHash(first, t); checker.sign(daily, d1); if (guarded) checker.sign(backs[0], d1);
        uint256 before = address(account).balance; Fee memory f = current();
        try account.execute(first, t, a) {
            require(!frozen, "while frozen"); used[d1] = true; ++nonce; ++paid; require(!hook.got(), "a payment inside a payment"); require(before - address(account).balance <= first[0].value + first[0].value * f.rate / 10000, "more than was signed");
            reqs.push(Req(0, data, epoch, nonce, t.deadline, address(0), 0, second[0].value, 50, 0, d2, true, 0));                                    // it is good now, and somebody may send it
        } catch { require(frozen || before < 3 ether, "a good payment was refused"); }
        same();
    }
    function cut(bytes memory d) internal pure returns (bytes memory o) { o = new bytes(d.length - 4); for (uint256 i; i < o.length; ++i) o[i] = d[i + 4]; }
    /// Whatever somebody without a key calls, nothing changes.
    function noise(uint8 who, uint8 f, uint256 x, uint256 y, bytes calldata junk) external {
        bytes4[13] memory all = [PQ0X.execute.selector, PQ0X.reset.selector, PQ0X.freeze.selector, PQ0X.initialize.selector, PQ0X.activate.selector, PQ0X.simulate.selector, PQ0X.setServiceFee.selector, PQ0X.setFeeReceiver.selector, PQ0X.checkMessage.selector, PQ0X.isValidSignature.selector, bytes4(0xa9059cbb), PQ0X.status.selector, PQ0X.onERC721Received.selector];
        Seen memory a = look(submitterOf(who)); vm.prank(submitterOf(who));
        (bool ok,) = address(f % 5 == 4 ? kernel : account).call(abi.encodePacked(all[f % 13], x, y, junk)); ok;
        Seen memory b = look(submitterOf(who)); require(a.coins == b.coins && a.tokens == b.tokens && a.allow == b.allow, "something left without a key"); same();
    }
    function take(uint8 who, uint256 n) external {                                 // what was approved can be taken, and no more
        address s = submitterOf(who); uint256 may = tok.allowance(address(account), s); uint256 have = tok.balanceOf(address(account)); n = bound(n, 0, 1e25);
        vm.prank(s); (bool ok,) = address(tok).call(abi.encodeWithSelector(0x23b872dd, address(account), TO, n)); require(!ok || n <= may && n <= have);
    }
    function message(bytes32 h, uint8 who, uint32 ttl, uint32 later, uint8 k, bool any) external {
        address by = submitterOf(who); address caller = any ? address(0) : by; uint64 until = uint64(block.timestamp + ttl % 2 days); k = k % 3;
        bytes32 digest = account.messageHash(h, caller, until); checker.sign(daily, digest); if (guarded) checker.sign(backs[k], digest);
        PQ0X.Auth memory a; a.signature = "s"; if (guarded) { a.k = k; a.backups = backs; a.backupSignature = "s"; }
        bytes memory sig = abi.encode(until, caller, a); vm.warp(block.timestamp + later % 1 days);
        bool good = !frozen && block.timestamp <= until; vm.prank(by); require((account.isValidSignature(h, sig) == 0x1626ba7e) == good, "a message"); if (good) ++messagesGood;
        vm.prank(address(0xeeee)); require((account.isValidSignature(h, sig) == 0x1626ba7e) == (good && any), "for somebody else");
        vm.prank(address(tok)); require(account.isValidSignature(h, sig) != 0x1626ba7e, "a token got a yes");
        try tok.permit(address(account), by, 1, h, sig) { revert("a permit"); } catch { }
    }
    function announced(uint16 rate, address token, uint96 price) internal { if (block.timestamp >= feeStart) feeNow = feeNext; feeNext = Fee(feeNext.to, rate, token, price); feeStart = block.timestamp + 1 days; ++feesSet; }
    function named(address to) internal { feeNow.to = to; feeNext.to = to; ++receivers; }
    function someone(uint8 who) internal view returns (address) { return who % 8 == 0 ? submitterOf(who) : who % 8 == 1 ? CREATOR : who % 8 == 2 ? address(shop) : who % 8 == 3 ? OTHER : may(); }
    /// Another fee, which starts a day later. Only the one who gets it can announce it. As long as nobody does, that is nobody, not even the zero address.
    function setFee(uint16 rate, uint96 price, uint8 how, uint8 who) external {
        rate = rate % 60; address token = how % 2 == 0 ? address(tok) : how % 5 == 0 ? address(nft) : address(0); price = how % 2 == 0 ? price % 11e18 : how % 7 == 0 ? 5 : 0;
        address by = who % 9 == 8 ? feeNext.to : someone(who);
        bool good = by == feeNext.to && by != address(0) && rate <= 50 && price <= 10e18 && (price == 0) == (token == address(0)) && token != address(nft);
        vm.prank(by);
        try kernel.setServiceFee(rate, token, price) { require(good, "a fee beyond the limits, or set by somebody else"); announced(rate, token, price); } catch { require(!good, "a good fee was refused"); }
        sameFee();
    }
    /// Another receiver, who gets the fee in force at once, and the one that is announced too.
    function setReceiver(uint8 who, uint8 to) external {
        address[8] memory all = [address(0), address(kernel), address(checker), deployer, address(tok), OTHER, address(account), address(shop)]; address next = all[to % 13 < 8 ? to % 13 : to % 13 < 11 ? 6 : 7];
        address by = someone(who); bool good = by == may() && to % 13 > 3 && next != feeNow.token && next != feeNext.token;
        vm.prank(by);
        try kernel.setFeeReceiver(next) { require(good, "somebody who may not has named a receiver, or one that could not use the fee"); named(next); } catch { require(!good, "a good receiver was refused"); }
        sameFee();
    }
    function later(uint32 dt) external { vm.warp(block.timestamp + dt % 2 days); sameFee(); }
    function arrives(uint96 n) external { vm.deal(address(account), address(account).balance + n % 10 ether); tok.mint(address(account), n % 1e22); }

    // ------------------------------------------------------------------ is it what it ought to be?

    function sameFee() public view {
        (PQ0X.Fee memory a, PQ0X.Fee memory b, uint256 start) = kernel.serviceFee(); Fee memory f = current();
        require(a.to == f.to && a.rate == f.rate && a.token == f.token && a.price == f.price && b.to == feeNext.to && b.rate == feeNext.rate && b.price == feeNext.price && start == feeStart, "another fee");
    }
    function same() public view {
        (bool g, bool fr, uint64 e, uint64 n, uint64 bn, bytes32 d, bytes32 bs, address by) = account.status();
        require(g == guarded && fr == frozen && e == epoch && n == nonce && bn == backupNonce && d == daily && bs == keccak256(abi.encode(backs)) && by == address(0), "the account is not what it ought to be"); sameFee();
    }
}

contract ModelTest is Test {
    Handler h;
    function byCreator() internal pure virtual returns (bool) { return true; }
    function setUp() public {
        h = new Handler(byCreator()); targetContract(address(h));
        bytes4[] memory f = new bytes4[](18); f[16] = Handler.nested.selector; f[17] = Handler.setReceiver.selector;
        f[0] = f[1] = f[2] = Handler.signPayment.selector; f[3] = Handler.signReset.selector; f[4] = Handler.signFreeze.selector; f[5] = f[6] = f[7] = f[8] = f[9] = Handler.submit.selector;
        f[10] = Handler.noise.selector; f[11] = Handler.message.selector; f[12] = Handler.setFee.selector; f[13] = Handler.later.selector; f[14] = Handler.arrives.selector; f[15] = Handler.take.selector;
        targetSelector(FuzzSelector(address(h), f));
    }
    function invariant_the_account_is_what_it_ought_to_be() public view { h.same(); }
    function afterInvariant() public {
        emit log_named_uint("payments", h.paid()); emit log_named_uint("resets", h.resets()); emit log_named_uint("freezes", h.freezes()); emit log_named_uint("replays refused", h.refusedReplays()); emit log_named_uint("messages", h.messagesGood());
        emit log_named_uint("approvals refused", h.approvalsRefused()); emit log_named_uint("payments with a fee", h.feesPaid()); emit log_named_uint("fees set", h.feesSet()); emit log_named_uint("receivers named", h.receivers());
    }
}
/// The same, where somebody else than the creator has installed PQ0X.
contract ModelOfSomebodyTest is ModelTest { function byCreator() internal pure override returns (bool) { return false; } }
