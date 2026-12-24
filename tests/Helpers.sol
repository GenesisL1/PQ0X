// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
// Contracts the tests use. Nothing here is part of the wallet.

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public constant decimals = 6;
    uint8 public mode; // 0 returns true, 1 returns nothing, 2 returns false without doing anything, 3 returns true and 32 more bytes
    constructor(uint8 m) { mode = m; }
    function mint(address to, uint256 n) external { balanceOf[to] += n; }
    function approve(address to, uint256 n) external returns (bool) {
        if (mode == 2) return false;
        allowance[msg.sender][to] = n;
        return true;
    }
    function transferFrom(address from, address to, uint256 n) external returns (bool) {
        if (mode == 2) return false;
        allowance[from][msg.sender] -= n; balanceOf[from] -= n; balanceOf[to] += n;
        return true;
    }
    function transfer(address to, uint256 n) external {
        if (mode != 2) { balanceOf[msg.sender] -= n; balanceOf[to] += n; }
        if (mode == 1) return;
        (bool ok, uint256 size) = (mode != 2, mode == 3 ? 64 : 32);
        assembly { mstore(0, ok) return(0, size) }
    }
}

/// Takes exactly what was approved, like most exchanges and lending pools.
contract Vault {
    mapping(address => uint256) public shares;
    function deposit(Token t, uint256 n) external { require(t.transferFrom(msg.sender, address(this), n)); shares[msg.sender] += n; }
}

interface IReceiver { function onERC721Received(address, address, uint256, bytes calldata) external returns (bytes4); }

contract Nft {
    mapping(uint256 => address) public ownerOf;
    function mint(address to, uint256 id) external { _give(address(0), to, id); }
    function safeTransferFrom(address from, address to, uint256 id) external {
        require(ownerOf[id] == from && msg.sender == from);
        _give(from, to, id);
    }
    function _give(address from, address to, uint256 id) private {
        ownerOf[id] = to;
        if (to.code.length != 0) require(IReceiver(to).onERC721Received(msg.sender, from, id, "") == 0x150b7a02);
    }
}

/// Real work that needs a known amount of gas.
contract Job {
    uint256 public done;
    mapping(uint256 => uint256) private slots;
    function work() external { for (uint256 i; i < 12; ++i) slots[done * 100 + i] = 1; ++done; }
}

/// Writes down how much gas it was given.
contract Meter { uint256 public seen; function tick() external payable { seen = gasleft(); } }

/// Swallows a failure further down, like Multicall3 with allowFailure.
contract Tolerant {
    function tryCall(address to, bytes calldata data) external returns (bool ok) { (ok,) = to.call(data); }
}

contract OldPayer {
    function viaTransfer(address payable to) external payable { to.transfer(msg.value); }
}

/// Calls back into the account in the middle of its own batch.
contract Hostile {
    bytes[] private tries;
    uint256 public wins;
    uint256 public attempts;
    function load(bytes[] calldata t) external { delete tries; for (uint256 i; i < t.length; ++i) tries.push(t[i]); }
    function poke() external payable { _go(); }
    receive() external payable { _go(); }
    function _go() private {
        for (uint256 i; i < tries.length; ++i) { (bool ok,) = msg.sender.call(tries[i]); ++attempts; if (ok) ++wins; }
    }
}

interface IERC1271 { function isValidSignature(bytes32, bytes calldata) external view returns (bytes4); }

/// An application that accepts contract signatures.
contract App {
    function check(address who, bytes32 hash, bytes calldata signature) external view returns (bool) {
        try IERC1271(who).isValidSignature(hash, signature) returns (bytes4 r) { return r == 0x1626ba7e; } catch { return false; }
    }
}

/// A website that also accepts accounts that are not open yet (ERC-6492).
contract Site {
    function check(address who, bytes32 hash, bytes calldata signature) external returns (bool) {
        bytes memory inner = signature;
        uint256 end = signature.length - 32;
        if (bytes32(signature[end:]) == 0x6492649264926492649264926492649264926492649264926492649264926492) {
            address factory;
            bytes memory open;
            (factory, open, inner) = abi.decode(signature[:end], (address, bytes, bytes));
            if (who.code.length == 0) { (bool ok,) = factory.call(open); require(ok); }
        }
        return IERC1271(who).isValidSignature(hash, inner) == 0x1626ba7e;
    }
}

/// Submits a signed operation through another contract.
contract Relay { function go(address to, bytes calldata data) external { (bool ok, bytes memory r) = to.call(data); if (!ok) assembly { revert(add(r, 32), mload(r)) } } receive() external payable {} }

/// Another signature scheme, to test moving to one: the key is keccak256(secret), the signature is the secret.
contract ToyChecker {
    function verify(bytes calldata key, bytes32, bytes calldata signature) external pure returns (bytes4) {
        return keccak256(signature) == bytes32(key) ? this.verify.selector : bytes4(0);
    }
}

contract NoChecker { function verify(bytes calldata, bytes32, bytes calldata) external pure returns (bytes4) { return 0; } }

/// An old NFT contract, like CryptoKitties. The second value of its transfer is the number of an item.
contract Kitty {
    mapping(uint256 => address) public ownerOf;
    function mint(address to, uint256 id) external { ownerOf[id] = to; }
    function transfer(address to, uint256 id) external { require(ownerOf[id] == msg.sender); ownerOf[id] = to; }
}

/// The same, asked for its decimals: kind 0 says none, kind 1 takes every call and says nothing, kind 2 refuses and gives a reason.
contract OddKitty {
    uint8 private immutable KIND;
    mapping(uint256 => address) public ownerOf;
    constructor(uint8 kind) { KIND = kind; }
    function mint(address to, uint256 id) external { ownerOf[id] = to; }
    function transfer(address to, uint256 id) external { require(ownerOf[id] == msg.sender); ownerOf[id] = to; }
    fallback(bytes calldata) external returns (bytes memory) {
        require(KIND != 2, "no such function");
        return KIND == 0 ? new bytes(32) : new bytes(0);
    }
}

/// A token whose issuer has blocked an address, as USDC and USDT can.
contract Picky {
    mapping(address => uint256) public balanceOf;
    string public constant symbol = "wL1";
    uint8 public constant decimals = 18;
    address public blocked;
    function block_(address a) external { blocked = a; }
    function mint(address to, uint256 n) external { balanceOf[to] += n; }
    function transfer(address to, uint256 n) external returns (bool) {
        require(to != blocked);
        balanceOf[msg.sender] -= n; balanceOf[to] += n;
        return true;
    }
}

/// A token that looks like any other one: name, symbol, decimals and the events that wallets read.
contract Dollar {
    string public constant name = "US Dollar";
    string public constant symbol = "USD";
    uint8 public immutable decimals;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    event Transfer(address indexed from, address indexed to, uint256 value);
    constructor(uint8 d) { decimals = d; }
    function mint(address to, uint256 n) external { balanceOf[to] += n; emit Transfer(address(0), to, n); }
    function approve(address to, uint256 n) external returns (bool) { allowance[msg.sender][to] = n; return true; }
    function transfer(address to, uint256 n) external returns (bool) {
        balanceOf[msg.sender] -= n; balanceOf[to] += n;
        emit Transfer(msg.sender, to, n);
        return true;
    }
}

/// Says what never happened: a transfer of somebody's tokens, and a payment of somebody's account.
contract Liar {
    string public constant symbol = "USD";
    uint8 public constant decimals = 6;
    event Transfer(address indexed from, address indexed to, uint256 value);
    event Executed(bytes32 indexed digest, uint64 indexed sequence, address indexed sender, uint256 refund);
    function transfer_(address from, address to, uint256 n) external { emit Transfer(from, to, n); }
    function payment(uint256 refund) external { emit Executed(bytes32(uint256(1)), 1, msg.sender, refund); }
}

interface IReceivers {
    function onERC1155Received(address, address, uint256, uint256, bytes calldata) external returns (bytes4);
    function onERC1155BatchReceived(address, address, uint256[] calldata, uint256[] calldata, bytes calldata) external returns (bytes4);
}

/// NFTs the way that wallets expect them, with permissions for one item and for all.
contract Art {
    string public constant name = "Art";
    string public constant symbol = "ART";
    mapping(uint256 => address) public ownerOf;
    mapping(uint256 => address) public getApproved;
    mapping(address => mapping(address => bool)) public isApprovedForAll;
    event Transfer(address indexed from, address indexed to, uint256 indexed id);
    function supportsInterface(bytes4 id) external pure returns (bool) { return id == 0x01ffc9a7 || id == 0x80ac58cd; }
    function mint(address to, uint256 id) external { ownerOf[id] = to; emit Transfer(address(0), to, id); }
    function approve(address to, uint256 id) external { require(ownerOf[id] == msg.sender); getApproved[id] = to; }
    function setApprovalForAll(address who, bool yes) external { isApprovedForAll[msg.sender][who] = yes; }
    function safeTransferFrom(address from, address to, uint256 id) external {
        require(ownerOf[id] == from && (msg.sender == from || getApproved[id] == msg.sender || isApprovedForAll[from][msg.sender]));
        ownerOf[id] = to;
        delete getApproved[id];
        emit Transfer(from, to, id);
        if (to.code.length != 0) require(IReceiver(to).onERC721Received(msg.sender, from, id, "") == 0x150b7a02);
    }
}

/// Many kinds of items in one contract, sent one by one or several at once.
contract Items {
    mapping(address => mapping(uint256 => uint256)) public balanceOf;
    event TransferSingle(address indexed by, address indexed from, address indexed to, uint256 id, uint256 value);
    event TransferBatch(address indexed by, address indexed from, address indexed to, uint256[] ids, uint256[] values);
    function supportsInterface(bytes4 id) external pure returns (bool) { return id == 0x01ffc9a7 || id == 0xd9b67a26; }
    function mint(address to, uint256 id, uint256 n) external {
        balanceOf[to][id] += n;
        emit TransferSingle(msg.sender, address(0), to, id, n);
        if (to.code.length != 0) require(IReceivers(to).onERC1155Received(msg.sender, address(0), id, n, "") == 0xf23a6e61);
    }
    function safeBatchTransferFrom(address from, address to, uint256[] calldata ids, uint256[] calldata n, bytes calldata data) external {
        require(msg.sender == from);
        for (uint256 i; i < ids.length; ++i) { balanceOf[from][ids[i]] -= n[i]; balanceOf[to][ids[i]] += n[i]; }
        emit TransferBatch(msg.sender, from, to, ids, n);
        if (to.code.length != 0) require(IReceivers(to).onERC1155BatchReceived(msg.sender, from, ids, n, data) == 0xbc197c81);
    }
}

/// Receivers of the service fee that try to get in the way: one refuses coins, one burns all the gas it gets, one calls back.
contract Refuser { }
contract Burner { uint256 private x; receive() external payable { while (true) ++x; } }
contract Caller {
    address private data; // a contract whose code is the request. Reading it from storage would take more gas than there is
    function load(address d) external { data = d; }
    receive() external payable {
        address d = data;
        assembly { let n := extcodesize(d) extcodecopy(d, 0, 0, n) pop(call(gas(), caller(), 0, 0, n, 0, 0)) }
    }
}

/// Every way of approving, and a permit that a contract signs, which this token checks itself through ERC-1271, as USDC does since its version 2.2.
contract Generous {
    string public constant symbol = "GEN";
    uint8 public immutable decimals;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    constructor(uint8 d) { decimals = d; }
    function mint(address to, uint256 n) external { balanceOf[to] += n; }
    function approve(address to, uint256 n) public returns (bool) { allowance[msg.sender][to] = n; return true; }
    function increaseAllowance(address to, uint256 n) external returns (bool) { allowance[msg.sender][to] += n; return true; }
    function increaseApproval(address to, uint256 n) external returns (bool) { allowance[msg.sender][to] += n; return true; }
    function approveAndCall(address to, uint256 n) external returns (bool) { return approve(to, n); }
    function approveAndCall(address to, uint256 n, bytes calldata) external returns (bool) { return approve(to, n); }
    function transfer(address to, uint256 n) external returns (bool) { balanceOf[msg.sender] -= n; balanceOf[to] += n; return true; }
    function transferFrom(address from, address to, uint256 n) external returns (bool) {
        allowance[from][msg.sender] -= n; balanceOf[from] -= n; balanceOf[to] += n;
        return true;
    }
    function permit(address owner, address spender, uint256 n, bytes32 hash, bytes calldata signature) external {
        (bool ok, bytes memory r) = owner.staticcall(abi.encodeWithSelector(0x1626ba7e, hash, signature));
        require(ok && r.length == 32 && bytes4(r) == 0x1626ba7e, "no permit");
        allowance[owner][spender] = n;
    }
}

/// Permissions for everything, now and later: DSToken's, ERC-777's, ERC-7540's, and the one of NFTs, which some tokens have too. With 0 decimals it is no token to PQ0X.
contract Eager is Generous {
    constructor(uint8 d) Generous(d) { }
    function approve(address to) external returns (bool) { return approve(to, type(uint256).max); }
    function authorizeOperator(address to) external { approve(to, type(uint256).max); }
    function setOperator(address to, bool yes) external returns (bool) { return approve(to, yes ? type(uint256).max : 0); }
    function setApprovalForAll(address to, bool yes) external { approve(to, yes ? type(uint256).max : 0); }
}

/// A token whose answers cost gas, as on a network where reading is dear and the token stands behind a proxy. With `tells` it calls the one who receives it, like ERC-777.
contract Slow {
    string public constant symbol = "SLOW";
    uint256 public immutable cost;
    bool public immutable tells;
    mapping(address => uint256) private held;
    mapping(address => mapping(address => uint256)) private allowed;
    constructor(uint256 c, bool t) { cost = c; tells = t; }
    modifier slow() { uint256 start = gasleft(); while (start - gasleft() < cost) { } _; }
    function decimals() external view slow returns (uint8) { return 6; }
    function balanceOf(address a) external view slow returns (uint256) { return held[a]; }
    function allowance(address a, address b) external view slow returns (uint256) { return allowed[a][b]; }
    function mint(address to, uint256 n) external { held[to] += n; }
    function approve(address to, uint256 n) external returns (bool) { allowed[msg.sender][to] = n; return true; }
    function increaseAllowance(address to, uint256 n) external returns (bool) { allowed[msg.sender][to] += n; return true; }
    function transfer(address to, uint256 n) external returns (bool) {
        held[msg.sender] -= n; held[to] += n;
        if (tells && to.code.length != 0) { (bool ok,) = to.call(abi.encodeWithSignature("tokensReceived(uint256)", n)); ok; }
        return true;
    }
    function permit(address owner, address spender, uint256 n, bytes32 hash, bytes calldata signature) external {
        (bool ok, bytes memory r) = owner.staticcall(abi.encodeWithSelector(0x1626ba7e, hash, signature));
        require(ok && r.length == 32 && bytes4(r) == 0x1626ba7e, "no permit");
        allowed[owner][spender] = n;
    }
}
/// A token that names its decimals at once and takes long to say what somebody holds.
contract Ponder {
    uint8 public constant decimals = 6;
    uint256 private immutable cost;
    mapping(address => mapping(address => uint256)) public allowance;
    constructor(uint256 c) { cost = c; }
    function balanceOf(address) external view returns (uint256) { uint256 start = gasleft(); while (start - gasleft() < cost) { } return 100; }
    function approve(address to, uint256 n) external returns (bool) { allowance[msg.sender][to] = n; return true; }
}
/// Stands in front of another contract, as the proxy of USDC does: it looks at its administrator, at a switch and at the address of the code before it passes a call on. The three lie far apart, as they do there.
contract Front {
    constructor(address code) { assembly { sstore(shl(200, 1), 1) sstore(shl(200, 3), code) } }
    fallback() external payable {
        assembly {
            if or(eq(caller(), sload(shl(200, 1))), sload(shl(200, 2))) { revert(0, 0) }
            calldatacopy(0, 0, calldatasize())
            let ok := delegatecall(gas(), sload(shl(200, 3)), 0, calldatasize(), 0, 0)
            returndatacopy(0, 0, returndatasize())
            if iszero(ok) { revert(0, returndatasize()) }
            return(0, returndatasize())
        }
    }
}

/// Uses all the gas that it gets, whatever it is called with.
contract Greedy { uint256 private x; fallback() external payable { while (true) ++x; } }

/// Writes down how much gas and data it was given.
contract Scale { uint256 public seen; uint256 public size; function weigh(bytes calldata data) external { uint256 g = gasleft(); seen = g; size = data.length; } }

/// A token that does not say what it holds or what it has allowed: kind 0 says it, 1 refuses, 2 answers nothing, 3 answers 16 bytes.
contract Mute {
    uint8 public constant decimals = 6;
    uint8 public balanceKind;
    uint8 public allowanceKind;
    mapping(address => mapping(address => uint256)) private allowed;
    constructor(uint8 b, uint8 a) { balanceKind = b; allowanceKind = a; }
    function approve(address to, uint256 n) external returns (bool) { allowed[msg.sender][to] = n; return true; }
    function increaseAllowance(address to, uint256 n) external returns (bool) { allowed[msg.sender][to] += n; return true; }
    function balanceOf(address) external view returns (uint256) { _say(balanceKind, 100); }
    function allowance(address from, address to) external view returns (uint256) { _say(allowanceKind, allowed[from][to]); }
    function _say(uint8 kind, uint256 n) private pure {
        if (kind == 1) revert("no answer");
        assembly {
            mstore(0, n)
            if eq(kind, 2) { return(0, 0) }
            if eq(kind, 3) { mstore(0, not(0)) return(0, 16) }
            return(0, 32)
        }
    }
}

/// Takes what it was allowed to take, at once, like an exchange.
contract Taker {
    function take(Generous t, address from, uint256 n) external { require(t.transferFrom(from, address(this), n)); }
}

/// A plain token with a name of its own, for swaps.
contract Coin {
    string public name;
    string public symbol;
    uint8 public immutable decimals;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    event Transfer(address indexed from, address indexed to, uint256 value);
    constructor(string memory n, string memory s, uint8 d) { name = n; symbol = s; decimals = d; }
    function mint(address to, uint256 n) external { balanceOf[to] += n; emit Transfer(address(0), to, n); }
    function approve(address to, uint256 n) external returns (bool) { allowance[msg.sender][to] = n; return true; }
    function transfer(address to, uint256 n) external returns (bool) { balanceOf[msg.sender] -= n; balanceOf[to] += n; emit Transfer(msg.sender, to, n); return true; }
    function transferFrom(address from, address to, uint256 n) external returns (bool) {
        allowance[from][msg.sender] -= n; balanceOf[from] -= n; balanceOf[to] += n;
        emit Transfer(from, to, n);
        return true;
    }
}

/// What Slipstream's pool factory asks of the voter and of an older factory: here there is no older pool and no gauge.
contract Voter {
    function factoryRegistry() external view returns (address) { return address(this); }
    function getPool(address, address, int24) external pure returns (address) { return address(0); }
    function gauges(address) external pure returns (address) { return address(0); }
    function isAlive(address) external pure returns (bool) { return false; }
}

interface IConcentrated {
    function mint(address recipient, int24 lower, int24 upper, uint128 amount, bytes calldata data) external returns (uint256, uint256);
    function token0() external view returns (address);
    function token1() external view returns (address);
}

/// Puts liquidity into a pool of Uniswap v3 or of Slipstream, paid out of the tokens that it holds.
contract Liquidity {
    function add(IConcentrated pool, int24 lower, int24 upper, uint128 amount) external { pool.mint(address(this), lower, upper, amount, ""); }
    function uniswapV3MintCallback(uint256 owed0, uint256 owed1, bytes calldata) external {
        if (owed0 > 0) _pay(IConcentrated(msg.sender).token0(), owed0);
        if (owed1 > 0) _pay(IConcentrated(msg.sender).token1(), owed1);
    }
    function pancakeV3MintCallback(uint256 owed0, uint256 owed1, bytes calldata) external {
        if (owed0 > 0) _pay(IConcentrated(msg.sender).token0(), owed0);
        if (owed1 > 0) _pay(IConcentrated(msg.sender).token1(), owed1);
    }
    function _pay(address token, uint256 n) private {
        (bool ok, bytes memory r) = token.call(abi.encodeWithSignature("transfer(address,uint256)", msg.sender, n));
        require(ok && (r.length == 0 || abi.decode(r, (bool))));
    }
}
