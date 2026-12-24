// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;

import {SLHDSA128sVerifier} from "./SLHDSA128s.sol";

// PQ0X 0.15 alpha. One daily key per chain, three backup keys for the whole address. Every key is SLH-DSA-SHA2-128s.
//   daily key            spends and signs messages
//   any one backup key   freezes the account, nothing else
//   any two backup keys  replace any key, unfreeze, open the address on a chain that it does not list
// Only these keys can move, freeze or change an account, and nobody can change this code.
//   who gets the fee     may charge for payments: at most 0.5% of what is sent, or a price of at most 10 whole units of
//                        a token that it names, which the signer can pay instead. Nothing on GenesisL1. It can name
//                        another receiver in its place, and nothing else. A PQ0X account can be the one, and then its
//                        keys set the fee.
//   the creator          the account that brought PQ0X to a chain. It gets the fee first: 0.1%, or 1 wL1 for a whole
//                        payment. When it has named another receiver, it has no power left.
// Two rules protect every account: an approval of a token never covers more of it than the account holds, and no token can
// use the account's signatures, so no signed permit can let somebody take its tokens later.
// Subject to security audit.

/// A contract that checks signatures (ERC-7913). It answers with its own selector if the signature is good.
interface IChecker {
    function verify(bytes calldata key, bytes32 digest, bytes calldata signature) external view returns (bytes4);
}

/// The account itself: 51 bytes that forward to the shared contract. A plain payment (no calldata) stops at
/// once, so contracts that pay with transfer() and its 2,300 gas can pay a PQ0X account.
contract PQ0XAccount {
    constructor(address kernel, bytes32 kernelHash, bytes32 root) payable {
        require(root != 0 && kernel == msg.sender && kernel.code.length != 0 && kernel.codehash == kernelHash);
        bytes memory code = abi.encodePacked(hex"36600557005b363d3d373d3d3d363d73", kernel, hex"5af43d82803e903d91603157fd5bf3");
        assembly ("memory-safe") { return(add(code, 32), mload(code)) }
    }
}

contract PQ0X {
    error InvalidBootstrap();
    error InvalidAccount();
    error InvalidKey();
    error InvalidProof();
    error InvalidSignature();
    error InvalidTerms();
    error InsufficientGas();
    error NotFeeReceiver();
    error CallFailed(uint256 index);
    error ApprovalTooLarge(uint256 index);
    error RefundFailed();
    error Frozen();
    error Busy();
    error Simulated(bool[] ok, uint256[] gasUsed);

    // The code of the small public contract that installs this one with CREATE2. One account creates it with its
    // first transaction on every chain. That gives the deployer, this contract and every account the same
    // address everywhere.
    bytes32 public constant DEPLOYER_HASH = 0x2fa86add0aed31f33a762c9d88e807c475bd51d0f52bd0955754b2608f7e4989;
    string public constant VERSION = "0.15";
    // Every signature starts from its own purpose, then the chain, then the account.
    bytes32 private constant LEAF = keccak256("PQ0X/0.15/LEAF");
    bytes32 private constant ROOT = keccak256("PQ0X/0.15/ROOT");
    bytes32 private constant OPEN = keccak256("PQ0X/0.15/OPEN");
    bytes32 private constant SPEND = keccak256("PQ0X/0.15/SPEND");
    bytes32 private constant FREEZE = keccak256("PQ0X/0.15/FREEZE");
    bytes32 private constant RESET = keccak256("PQ0X/0.15/RESET");
    bytes32 private constant ACCEPT = keccak256("PQ0X/0.15/ACCEPT");
    bytes32 private constant MESSAGE = keccak256("PQ0X/0.15/MESSAGE");

    // What an address starts with on one chain.
    struct Genesis { bytes32 daily; bool guarded; }
    struct Path { uint256 bitmap; bytes32[] siblings; }
    // Two different backup keys, by position (i < j), signing the same digest.
    struct Pair { uint8 i; uint8 j; bytes a; bytes b; }
    // The daily key's signature. A guarded account also needs the one of backup key k. For any other account the
    // last three fields are empty.
    struct Auth { bytes signature; uint8 k; bytes32[3] backups; bytes backupSignature; }
    struct Call { address target; uint256 value; bytes data; uint64 minGas; }
    // feeRate, or feeToken and feePrice, are the highest service fee that the signer accepts. With a feePrice the fee is that
    // price, paid in feeToken, and no share. The signer names the token, so nobody pays in a token that it did not see.
    struct Terms { uint64 deadline; address submitter; uint128 maxGasPrice; uint128 maxRefund; uint16 feeRate; address feeToken; uint96 feePrice; }
    // checker 0 is the built-in one.
    struct Keys { bytes32 daily; bytes32[3] backups; bool guarded; address checker; uint64 deadline; }

    // A service fee: who gets it, its share of the coins and tokens sent in hundredths of a percent, and the price of a whole
    // payment in a token, in its base units, that a signer can choose instead. A price of 0 and no token mean that there is no
    // such choice.
    struct Fee { address to; uint16 rate; address token; uint96 price; }
    uint256 public constant MAX_FEE_RATE = 50;
    // The price is at most this many whole units of its token, which names between 1 and 18 decimals.
    uint256 public constant MAX_FEE_UNITS = 10;
    // A change of the fee starts this much later. PQ0X's programs sign payments for a day at most, so a change cannot stop a signed one.
    uint256 public constant FEE_NOTICE = 1 days;
    // The fee that PQ0X begins with: a share of 0.1%, or 1 wL1, which has 18 decimals.
    uint16 private constant FIRST_RATE = 10;
    uint96 private constant FIRST_PRICE = 1e18;
    // The gas that a token gets to answer a question about itself, such as its decimals. Networks do not agree on what reading
    // costs: on Monad the first look at a contract or at its data costs about four times as much as on Ethereum, and there
    // USDC needs 35,000 to name its decimals. A token that nobody recognizes would escape the limit on approvals and the fee.
    uint256 private constant ANSWER_GAS = 200000;

    address public immutable SELF;
    /// The contract that installed this one. It is the first one that the creator made, so its address names the creator.
    address public immutable DEPLOYER;
    /// The built-in signature checker. This contract's constructor creates it, so one cannot exist without the other.
    address public immutable CHECKER;

    bytes32 private daily;
    bytes32 private backupSet;     // keccak256(abi.encode(bytes32[3])) of the backup public keys
    uint64 private epoch;          // 0 until opened, then moves with every change of keys
    uint64 private nonce;          // moves with every payment
    uint64 private backupNonce;    // moves only when two backup keys act, so no thief can spoil a signed request
    bool private guarded;
    bool private frozen;
    bool private entered;
    address private checker;       // 0 for the built-in one
    mapping(bytes32 => bool) private retired;
    // These three are used in the storage of this contract itself, never in that of an account.
    Fee private feeBefore;         // the fee until feeStart
    Fee private feeAfter;          // and from then on
    uint256 private feeStart;

    // The backup keys are public keys. Logging them means a lost wallet file can be rebuilt from the chain.
    event Activated(address indexed account, bytes32 indexed root, bytes32 daily, bytes32[3] backups, bool guarded);
    event Executed(bytes32 indexed digest, uint64 indexed sequence, address indexed sender, uint256 refund);
    event KeysChanged(uint64 indexed epoch, bytes32 daily, bytes32[3] backups, bool guarded, address checker);
    event AccountFrozen(uint8 backup);
    event FeeChanged(uint16 rate, address token, uint96 price, uint256 start);
    event FeeReceiverChanged(address indexed from, address indexed to);

    constructor() {
        if (msg.sender.codehash != DEPLOYER_HASH) revert InvalidBootstrap();
        SELF = address(this);
        DEPLOYER = msg.sender;
        CHECKER = address(new SLHDSA128sVerifier());
        // The first fee is in force from the beginning, and the creator gets it until it names somebody else. Anybody can bring PQ0X
        // to a chain through the deployer. If somebody else does, nobody gets a fee before the creator has named a receiver.
        if (block.chainid == 29 || !_created(tx.origin)) return;
        address token = _wrappedL1();
        // Where there is no such token, the share stands alone.
        feeAfter = _decimals(token) == 18 ? Fee(tx.origin, FIRST_RATE, token, FIRST_PRICE) : Fee(tx.origin, FIRST_RATE, address(0), 0);
        emit FeeReceiverChanged(address(0), tx.origin);
        emit FeeChanged(FIRST_RATE, feeAfter.token, feeAfter.price, block.timestamp);
    }

    modifier active() {
        if (address(this) == SELF || epoch == 0) revert InvalidAccount();
        if (entered) revert Busy();
        entered = true;
        _;
        entered = false;
    }
    modifier live() {
        if (frozen) revert Frozen();
        _;
    }

    // ---------------------------------------------------------------- address

    // The address commits to the three backup keys and to a sparse tree of starting states, one leaf per
    // chain id. With deadline 0 the caller proves this chain's leaf. Otherwise it proves that the chain has
    // no leaf, and two backup keys must sign the starting state instead.
    function accountRoot(Genesis calldata g, bytes32[3] calldata backups, Path calldata path, uint64 deadline)
        public view returns (bytes32)
    {
        if (block.chainid == 0) revert InvalidProof();
        bytes32 x;
        if (deadline == 0) x = keccak256(abi.encode(LEAF, block.chainid, g));
        uint256 used;
        uint256 bitmap = path.bitmap;
        uint256 index = block.chainid;
        for (uint256 level; level < 256; ++level) {
            bytes32 y;
            if (bitmap & 1 != 0) {
                if (used >= path.siblings.length) revert InvalidProof();
                y = path.siblings[used++];
                if (y == 0) revert InvalidProof();
            }
            // Only two empty halves have an empty parent.
            if (x != 0 || y != 0) {
                assembly ("memory-safe") {
                    let side := shl(5, and(index, 1))
                    mstore(side, x)
                    mstore(xor(side, 32), y)
                    x := keccak256(0, 64)
                }
            }
            index >>= 1;
            bitmap >>= 1;
        }
        if (used != path.siblings.length) revert InvalidProof();
        return keccak256(abi.encode(ROOT, x, backups));
    }

    function predict(bytes32 root) public view returns (address) {
        bytes32 init = keccak256(abi.encodePacked(type(PQ0XAccount).creationCode, abi.encode(SELF, SELF.codehash, root)));
        return address(uint160(uint256(keccak256(abi.encodePacked(bytes1(0xff), SELF, root, init)))));
    }

    function openHash(address account, Genesis calldata g, uint64 deadline) public view returns (bytes32) {
        return keccak256(abi.encode(OPEN, block.chainid, account, g, deadline));
    }

    // Anyone may pay to open an account. It can only be opened with the keys its address commits to.
    function activate(Genesis calldata g, bytes32[3] calldata backups, Path calldata path, uint64 deadline, Pair calldata pair, bytes32 root)
        external returns (address account)
    {
        if (address(this) != SELF) revert InvalidAccount();
        account = address(new PQ0XAccount{salt: root}(SELF, SELF.codehash, root));
        PQ0X(account).initialize(g, backups, path, deadline, pair);
        emit Activated(account, root, g.daily, backups, g.guarded);
    }

    function initialize(Genesis calldata g, bytes32[3] calldata backups, Path calldata path, uint64 deadline, Pair calldata pair) external {
        if (msg.sender != SELF || address(this) == SELF || epoch != 0
            || address(this) != predict(accountRoot(g, backups, path, deadline))) revert InvalidAccount();
        _distinct(g.daily, backups);
        if (deadline != 0) {
            if (block.timestamp > deadline) revert InvalidTerms();
            _pair(CHECKER, backups, openHash(address(this), g, deadline), pair);
        } else if (pair.i != 0 || pair.j != 0 || pair.a.length != 0 || pair.b.length != 0) {
            revert InvalidProof();
        }
        daily = g.daily;
        backupSet = keccak256(abi.encode(backups));
        epoch = 1;
        guarded = g.guarded;
    }

    /// What a wallet needs to know, in one call. epoch 0 means that the account is not open, checker 0 the built-in one.
    function status() external view returns (bool guarded_, bool frozen_, uint64 epoch_, uint64 nonce_, uint64 backupNonce_, bytes32 daily_, bytes32 backupSet_, address checker_) {
        return (guarded, frozen, epoch, nonce, backupNonce, daily, backupSet, checker);
    }

    // ------------------------------------------------------------- signatures

    function _checker() private view returns (address) {
        return checker == address(0) ? CHECKER : checker;
    }

    function _check(address by, bytes32 key, bytes32 digest, bytes calldata signature) private view {
        if (IChecker(by).verify(abi.encodePacked(key), digest, signature) != IChecker.verify.selector) revert InvalidSignature();
    }

    function _pair(address by, bytes32[3] calldata backups, bytes32 digest, Pair calldata p) private view {
        if (p.i >= p.j || p.j > 2) revert InvalidKey();
        _check(by, backups[p.i], digest, p.a);
        _check(by, backups[p.j], digest, p.b);
    }

    // Four different keys, none of them zero.
    function _distinct(bytes32 d, bytes32[3] calldata b) private pure {
        if (d == 0 || b[0] == 0 || b[1] == 0 || b[2] == 0 || d == b[0] || d == b[1] || d == b[2]
            || b[0] == b[1] || b[0] == b[2] || b[1] == b[2]) revert InvalidKey();
    }

    function _authorize(bytes32 digest, Auth calldata a) private view {
        address by = _checker();
        _check(by, daily, digest, a.signature);
        if (guarded) {
            if (a.k > 2 || keccak256(abi.encode(a.backups)) != backupSet) revert InvalidKey();
            _check(by, a.backups[a.k], digest, a.backupSignature);
        } else if (a.k != 0 || a.backups[0] | a.backups[1] | a.backups[2] != 0 || a.backupSignature.length != 0) {
            revert InvalidTerms();
        }
    }

    // --------------------------------------------------------------- spending

    function operationHash(Call[] calldata calls, Terms calldata t) public view returns (bytes32) {
        return keccak256(abi.encode(SPEND, block.chainid, address(this), epoch, nonce, keccak256(abi.encode(calls)), t));
    }

    // Either every call succeeds or nothing happens and the signature stays unused.
    function execute(Call[] calldata calls, Terms calldata t, Auth calldata auth) external active live returns (uint256 refund) {
        uint256 start = gasleft();
        bool paid = t.maxRefund != 0;
        if (calls.length == 0 || block.timestamp > t.deadline || (t.submitter != address(0) && t.submitter != msg.sender)
            || paid != (t.maxGasPrice != 0) || (paid && t.submitter == address(0))) revert InvalidTerms();
        if (paid && !_canonical(calls, t, auth)) revert InvalidTerms();
        bytes32 digest = operationHash(calls, t);
        _authorize(digest, auth);
        uint64 sequence = nonce++;
        (address collector, uint256 rate) = _serviceFee(t);
        for (uint256 i; i < calls.length; ++i) {
            Call calldata c = calls[i];
            if (c.target == address(this) || c.target == address(0) || c.minGas < 2300) revert InvalidTerms();
            if (!_withinBalance(c)) revert ApprovalTooLarge(i);
            if (rate != 0) _share(c, collector, rate);
            bytes memory data = c.data;
            // Every call is offered all the gas there is. With less than the signed minimum the whole transaction
            // reverts, so a submitter cannot starve a call that hides its own failures and still use the signature up.
            // 45,000 is for the call itself (cold account, value, a new account) and for what follows it. The data is in
            // memory by now, so its size cannot take anything off that. A token that had too little gas above to answer
            // has left far less than this too, so a submitter cannot make the account overlook a token either.
            if (gasleft() < c.minGas + (uint256(c.minGas) + 62) / 63 + 45000) revert InsufficientGas();
            if (!_call(c.target, c.value, data, gasleft())) revert CallFailed(i);
        }
        if (paid) {
            uint256 price = tx.gasprice < t.maxGasPrice ? tx.gasprice : t.maxGasPrice;
            refund = (_calldataGas() + start - gasleft()) * price;
            if (refund > t.maxRefund) refund = t.maxRefund;
            (bool ok,) = payable(msg.sender).call{value: refund}("");
            if (!ok) revert RefundFailed();
        }
        emit Executed(digest, sequence, msg.sender, refund);
    }

    // A paid submitter may not pad the calldata it is repaid for. The memory used here is free again afterwards.
    function _canonical(Call[] calldata calls, Terms calldata t, Auth calldata auth) private pure returns (bool same) {
        uint256 free;
        assembly ("memory-safe") { free := mload(64) }
        same = keccak256(msg.data[4:]) == keccak256(abi.encode(calls, t, auth));
        assembly ("memory-safe") { mstore(64, free) }
    }

    function _call(address target, uint256 value, bytes memory data, uint256 offer) private returns (bool ok) {
        uint256 size;
        uint256 word;
        assembly ("memory-safe") {
            ok := call(offer, target, value, add(data, 32), mload(data), 0, 32)
            size := returndatasize()
            word := mload(0)
        }
        if (ok && data.length != 0) {
            // Data sent to an address without code does nothing and "succeeds". Native precompiles have no
            // code either, but they answer.
            if (size == 0 && target.code.length == 0) ok = false;
            // transfer, transferFrom and approve may say that they failed instead of reverting.
            bytes4 f = bytes4(data);
            if ((f == 0xa9059cbb || f == 0x23b872dd || f == 0x095ea7b3) && size != 0 && (size != 32 || word != 1)) ok = false;
        }
    }

    // For wallets, through eth_call only: runs the calls as this account and reports what each one used. Here minGas
    // is exactly what a call gets, and 0 means all there is. It always reverts, so nothing it does can last. An approval
    // beyond the balance fails here as it would in execute.
    function simulate(Call[] calldata calls) external {
        if (tx.origin != address(0)) revert InvalidAccount();
        bool[] memory ok = new bool[](calls.length);
        uint256[] memory used = new uint256[](calls.length);
        for (uint256 i; i < calls.length; ++i) {
            uint256 before = gasleft();
            ok[i] = _withinBalance(calls[i]) && _call(calls[i].target, calls[i].value, calls[i].data, calls[i].minGas == 0 ? before : calls[i].minGas);
            uint256 left = gasleft();
            // Under newer gas rules (EIP-8037) a call that clears storage can give back more than it used.
            if (left < before) used[i] = before - left;
        }
        revert Simulated(ok, used);
    }

    // 21,000 plus 4 gas per zero byte and 16 per other byte, counted a word at a time.
    function _calldataGas() private pure returns (uint256 units) {
        assembly ("memory-safe") {
            let ones := div(not(0), 255)
            let mask := mul(ones, 127)
            let padded := and(add(calldatasize(), 31), not(31))
            let zeros := 0
            for { let j := 0 } lt(j, padded) { j := add(j, 32) } {
                let w := calldataload(j)
                let flags := shr(7, not(or(or(add(and(w, mask), mask), w), mask)))
                zeros := add(zeros, shr(248, mul(flags, ones)))
            }
            zeros := sub(zeros, sub(padded, calldatasize()))
            units := sub(add(21000, mul(calldatasize(), 16)), mul(zeros, 12))
        }
    }

    // ------------------------------------------------------------ service fee

    /// The fee now, the one that was announced last, and when that one starts.
    function serviceFee() external view returns (Fee memory current, Fee memory coming, uint256 start) {
        return (block.timestamp < feeStart ? feeBefore : feeAfter, feeAfter, feeStart);
    }

    /// Whoever gets the fee announces the next one, within the limits above, and it starts a day later. A price names a token with 1 to
    /// 18 decimals and stays within 10 whole units of it. A token without a price, or a price without a token, is refused.
    function setServiceFee(uint16 rate, address token, uint96 price) external {
        address to = feeAfter.to;
        if (address(this) != SELF || block.chainid == 29 || to == address(0) || msg.sender != to) revert NotFeeReceiver();
        uint256 places = price == 0 ? 0 : _decimals(token);
        if (rate > MAX_FEE_RATE || (price == 0) != (token == address(0))
            || (price != 0 && (places == 0 || places > 18 || price > MAX_FEE_UNITS * 10 ** places))) revert InvalidTerms();
        if (block.timestamp >= feeStart) feeBefore = feeAfter;
        feeAfter = Fee(to, rate, token, price);
        feeStart = block.timestamp + FEE_NOTICE;
        emit FeeChanged(rate, token, price, feeStart);
    }

    /// Whoever gets the fee names somebody else in its place, who gets it at once and alone can change it from then on. There is no way
    /// back, so receivers that could never use what they get are refused: nobody, PQ0X's own contracts, and the tokens of the price.
    /// Where somebody else than the creator has installed PQ0X, nobody gets a fee yet, and the creator names the first receiver.
    function setFeeReceiver(address to) external {
        address from = feeAfter.to;
        if (address(this) != SELF || block.chainid == 29 || !(from == address(0) ? _created(msg.sender) : msg.sender == from)) revert NotFeeReceiver();
        if (to == address(0) || to == SELF || to == DEPLOYER || to == CHECKER || to == feeBefore.token || to == feeAfter.token) revert InvalidTerms();
        feeBefore.to = to;
        feeAfter.to = to;
        emit FeeReceiverChanged(from, to);
    }

    // Whether this account is the creator: the deployer is the contract that its first transaction made.
    function _created(address by) private view returns (bool) {
        return address(uint160(uint256(keccak256(abi.encodePacked(hex"d694", by, hex"80"))))) == DEPLOYER;
    }

    // wL1 is the coin of GenesisL1 on other chains. These are its contracts there, as the bridge of GenesisL1 has made them. Only the
    // first fee needs them, and only the constructor asks. Whoever gets the fee can name any other token later.
    function _wrappedL1() private view returns (address) {
        uint256 id = block.chainid;
        if (id == 8453) return 0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22;                       // Base
        if (id == 4663 || id == 5042) return 0x48b14dC92A5EedC83270046FAfE4Ab0044e33F4E;         // Robinhood Chain, Arc
        if (id == 1 || id == 10 || id == 56 || id == 137 || id == 143 || id == 42161 || id == 43114)
            return 0xb7eD2A9fcEeB07eA8a933a9227bA3d7D0C534b85;                                  // Ethereum, OP, BNB, Polygon, Monad, Arbitrum, Avalanche
        return address(0);
    }

    // Who gets which share of this payment. Never more than its signer accepted, and nothing on GenesisL1. A price is paid here,
    // and only in the token that the signer named.
    function _serviceFee(Terms calldata t) private returns (address to, uint256 rate) {
        if (block.chainid == 29) return (address(0), 0);
        (Fee memory f,,) = PQ0X(SELF).serviceFee();
        if (t.feePrice != 0 && f.price != 0) {
            if (f.token != t.feeToken || f.price > t.feePrice
                || !_call(f.token, 0, abi.encodeWithSelector(0xa9059cbb, f.to, f.price), gasleft())) revert InvalidTerms();
            return (address(0), 0);
        }
        if (f.rate > t.feeRate) revert InvalidTerms();
        return (f.to, f.rate);
    }

    // The share of the coins that a call sends, and of the tokens if it is a transfer of one. It comes on top of them. If it cannot
    // be delivered, the payment goes on without it. Its gas is limited, because some tokens call the one who receives them, and
    // whoever gets the fee must not be able to stop a payment by using all the gas up. If a submitter gives too little gas for
    // the share, what is left after it is too little for the payment too, so nobody can leave the share out that way.
    function _share(Call calldata c, address to, uint256 rate) private {
        uint256 n = _part(c.value, rate);
        if (n != 0) _call(to, n, "", 30000);
        if (c.data.length < 68 || bytes4(c.data) != 0xa9059cbb) return;
        n = _part(uint256(bytes32(c.data[36:68])), rate);
        if (n != 0 && _divisible(c.target)) _call(c.target, 0, abi.encodeWithSelector(0xa9059cbb, to, n), 1000000);
    }

    function _part(uint256 n, uint256 rate) private pure returns (uint256) {
        return n / 10000 * rate + n % 10000 * rate / 10000;
    }

    // --------------------------------------------------------------- approvals

    // An approval never covers more of a token than the account holds at the moment that it is given, and there is no
    // unlimited approval. What is left of it stays in the token until it is used up or taken back, so it can also take
    // tokens that arrive later, up to that amount. approve, increaseAllowance, increaseApproval and both forms of
    // approveAndCall are checked; an approval of nothing always works. Four more name no amount and give everything, now and
    // later, so at a token they never work: approve(address) of some older ones, authorizeOperator(address) of ERC-777,
    // setOperator(address,bool) of ERC-7540, and setApprovalForAll(address,bool). Taking such a permission back works.
    // An NFT, whose second value is the number of an item, is not a token here, and neither is any other contract that does
    // not name its decimals. A token can have functions of its own that give permissions. Nobody can know all of them.
    function _withinBalance(Call calldata c) private view returns (bool) {
        if (c.data.length < 4) return true;
        bytes4 f = bytes4(c.data);
        bool more = f == 0x39509351 || f == 0xd73dd623;            // on top of what is allowed already
        bool all = f == 0xdaea85c5 || f == 0x959b8c3f;             // everything, always
        bool yes = f == 0x558a7297 || f == 0xa22cb465;             // everything or nothing
        if (!more && !all && !yes && f != 0x095ea7b3 && f != 0x3177029f && f != 0xcae9ca51) return true;
        if (!_divisible(c.target)) return true;
        // An old token reads the bytes that are missing at the end of its data as zeros, so a shorter approval could stand
        // for a far larger amount than its bytes show.
        if (all || c.data.length < 68) return false;
        uint256 n = uint256(bytes32(c.data[36:68]));
        if (n == 0) return true;
        if (yes) return false;
        bool ok;
        uint256 x;
        if (more) {
            (ok, x) = _ask(c.target, abi.encodeWithSelector(0xdd62ed3e, address(this), address(uint160(uint256(bytes32(c.data[4:36]))))));
            if (!ok || x > type(uint256).max - n) return false;
            n += x;
        }
        (ok, x) = _ask(c.target, abi.encodeWithSelector(0x70a08231, address(this)));
        return ok && n <= x;
    }

    // A number that a contract answers, such as a balance. A contract that does not answer gives no number. The call comes
    // first and its answer is measured after it: Yul evaluates the arguments of a function from right to left.
    function _ask(address target, bytes memory question) private view returns (bool ok, uint256 answer) {
        assembly ("memory-safe") {
            ok := staticcall(ANSWER_GAS, target, add(question, 32), mload(question), 0, 32)
            ok := and(ok, gt(returndatasize(), 31))
            answer := mload(0)
        }
    }

    // The decimals that a contract names, or 0 if it names none. Some old NFT contracts also have transfer(address,uint256),
    // and there the second value is the number of an item. Only a contract that names its decimals counts as a token.
    function _decimals(address token) private view returns (uint256 places) {
        assembly ("memory-safe") {
            mstore(0, shl(224, 0x313ce567))         // decimals()
            let ok := staticcall(ANSWER_GAS, token, 0, 4, 0, 32)
            if and(ok, gt(returndatasize(), 31)) { places := mload(0) }
        }
    }

    function _divisible(address token) private view returns (bool) {
        return _decimals(token) != 0;
    }

    // ------------------------------------------------------------------- keys

    function freezeHash(uint64 deadline) public view returns (bytes32) {
        return keccak256(abi.encode(FREEZE, block.chainid, address(this), backupNonce, deadline));
    }

    // Any one backup key stops the account at once. Two backup keys start it again with reset. The signature
    // can be made in advance and kept somewhere less safe: all it can ever do is freeze.
    function freeze(bytes32[3] calldata backups, uint8 k, uint64 deadline, bytes calldata signature) external active live {
        if (block.timestamp > deadline) revert InvalidTerms();
        if (k > 2 || keccak256(abi.encode(backups)) != backupSet) revert InvalidKey();
        _check(_checker(), backups[k], freezeHash(deadline), signature);
        frozen = true;
        emit AccountFrozen(k);
    }

    function resetHash(Keys calldata n) public view returns (bytes32) {
        return keccak256(abi.encode(RESET, block.chainid, address(this), backupNonce, n));
    }

    // Any two backup keys set the account to exactly these keys and unfreeze it. Every key that is new to the account
    // signs too, the daily key first, so a mistyped key cannot be installed. If the contract that checks signatures
    // changes, all four keys have to show that they work with it. A key that was replaced never comes back. Nobody who
    // holds the daily key or a single backup key can block or spoil a signed request.
    function reset(Keys calldata n, bytes32[3] calldata backups, Pair calldata pair, bytes[] calldata proofs) external active {
        if (block.timestamp > n.deadline) revert InvalidTerms();
        if (keccak256(abi.encode(backups)) != backupSet) revert InvalidKey();
        bytes32 digest = resetHash(n);
        _pair(_checker(), backups, digest, pair);
        ++backupNonce;
        _distinct(n.daily, n.backups);
        bool all = n.checker != checker;
        checker = n.checker;
        if (n.daily != daily) retired[daily] = true;
        for (uint256 i; i < 3; ++i) {
            bytes32 old = backups[i];
            if (old != n.backups[0] && old != n.backups[1] && old != n.backups[2]) retired[old] = true;
        }
        bytes32 accept = keccak256(abi.encode(ACCEPT, digest));
        uint256 used;
        if (all || n.daily != daily) _prove(n.daily, accept, proofs, used++);
        for (uint256 i; i < 3; ++i) if (all || n.backups[i] != backups[i]) _prove(n.backups[i], accept, proofs, used++);
        if (used != proofs.length) revert InvalidProof();
        daily = n.daily;
        backupSet = keccak256(abi.encode(n.backups));
        guarded = n.guarded;
        frozen = false;
        // Ends every signature of the daily key that is still around.
        ++epoch;
        nonce = 0;
        emit KeysChanged(epoch, n.daily, n.backups, n.guarded, n.checker);
    }

    function _prove(bytes32 key, bytes32 accept, bytes[] calldata proofs, uint256 at) private view {
        if (retired[key]) revert InvalidKey();
        if (at >= proofs.length) revert InvalidProof();
        _check(_checker(), key, accept, proofs[at]);
    }

    // --------------------------------------------------------------- messages

    // ERC-1271. `caller` is the contract allowed to use the signature. Zero means any caller, which website
    // logins need because the site checks the signature from an address the wallet cannot know.
    function messageHash(bytes32 hash, address caller, uint64 deadline) public view returns (bytes32) {
        return keccak256(abi.encode(MESSAGE, block.chainid, address(this), epoch, hash, caller, deadline));
    }

    // signature is abi.encode(uint64 deadline, address caller, Auth auth). A token, a contract that names its decimals, never
    // gets a yes: with a signed permit or a signed transfer it could let somebody take the account's tokens later, out of the
    // account's sight and beyond the limit on approvals. Websites and other contracts are not affected.
    function isValidSignature(bytes32 hash, bytes calldata signature) external view returns (bytes4) {
        if (address(this) == SELF || epoch == 0 || frozen || _divisible(msg.sender)) return 0xffffffff;
        try this.checkMessage(hash, msg.sender, signature) { return 0x1626ba7e; } catch { return 0xffffffff; }
    }

    function checkMessage(bytes32 hash, address sender, bytes calldata signature) external view {
        if (msg.sender != address(this)) revert InvalidAccount();
        (uint64 deadline, address caller, uint256 at) = abi.decode(signature, (uint64, address, uint256));
        if (at > signature.length || block.timestamp > deadline || (caller != address(0) && caller != sender)) revert InvalidTerms();
        Auth calldata a;
        assembly ("memory-safe") { a := add(signature.offset, at) }
        _authorize(messageHash(hash, caller, deadline), a);
    }

    // ---------------------------------------------------------------- tokens

    function onERC721Received(address, address, uint256, bytes calldata) external pure returns (bytes4) { return 0x150b7a02; }
    function onERC1155Received(address, address, uint256, uint256, bytes calldata) external pure returns (bytes4) { return 0xf23a6e61; }
    function onERC1155BatchReceived(address, address, uint256[] calldata, uint256[] calldata, bytes calldata) external pure returns (bytes4) { return 0xbc197c81; }
    function supportsInterface(bytes4 id) external pure returns (bool) {
        return id == 0x01ffc9a7 || id == 0x4e2312e0 || id == 0x150b7a02 || id == 0x1626ba7e;
    }
}
