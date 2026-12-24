// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Required Notice: Copyright 2026 Decentralized Science Labs LLC
// License terms: https://polyformproject.org/licenses/noncommercial/1.0.0
pragma solidity 0.8.26;
import {Test} from "forge-std/Test.sol";
import {SymTest} from "halmos-cheatcodes/SymTest.sol";
import {PQ0X, PQ0XAccount} from "../src/PQ0X.sol";
import {SLHDSA128sVerifier} from "../src/SLHDSA128s.sol";

/// A token with every way of approving. Its answers are whatever the proof sets.
contract Tok {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => mapping(address => bool)) public everything;     // approve(address), authorizeOperator
    uint256 public decimals;
    uint256 public permits;
    constructor(uint256 d) { decimals = d; }
    function set(address who, uint256 n) external { balanceOf[who] = n; }
    function setAllowance(address a, address b, uint256 n) external { allowance[a][b] = n; }
    function setDecimals(uint256 d) external { decimals = d; }
    function transfer(address to, uint256 n) external returns (bool) { balanceOf[msg.sender] -= n; unchecked { balanceOf[to] += n; } return true; }
    function approve(address s, uint256 n) external returns (bool) { allowance[msg.sender][s] = n; return true; }
    function increaseAllowance(address s, uint256 n) external returns (bool) { allowance[msg.sender][s] += n; return true; }
    function increaseApproval(address s, uint256 n) external returns (bool) { allowance[msg.sender][s] += n; return true; }
    function approveAndCall(address s, uint256 n) external returns (bool) { allowance[msg.sender][s] = n; return true; }
    function approveAndCall(address s, uint256 n, bytes calldata) external returns (bool) { allowance[msg.sender][s] = n; return true; }
    function approve(address s) external returns (bool) { everything[msg.sender][s] = true; return true; }
    function authorizeOperator(address s) external { everything[msg.sender][s] = true; }
    function setOperator(address s, bool yes) external returns (bool) { everything[msg.sender][s] = yes; return true; }
    function setApprovalForAll(address s, bool yes) external { everything[msg.sender][s] = yes; }
    function permit(address owner, address s, uint256 n, bytes calldata sig) external {
        require(PQ0X(owner).isValidSignature(keccak256(abi.encode(owner, s, n)), sig) == 0x1626ba7e);
        allowance[owner][s] = n; ++permits;
    }
}

contract Base is Test, SymTest {
    address constant CREATOR = address(0x00000000000000000000000000000000C0FFEE);
    address constant WL1 = 0xE6522A891702Cd2E8CC2A5182638c9DA1DD44B22;      // on Base, chain 8453
    bytes constant DEPLOYER_CODE = hex"7fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffe03601600081602082378035828234f58015156039578182fd5b8082525050506014600cf3";
    PQ0X kernel; PQ0X account; SLHDSA128sVerifier checker; address deployer;
    bytes32 constant DAILY = bytes32(uint256(0xda11)); bytes32[3] BACK;

    /// Somebody else than the creator installs it here, so that it begins without a fee.
    function boot(uint256 chain, bool guarded) internal { boot(chain, guarded, address(0xe15e)); }
    function boot(uint256 chain, bool guarded, address by) internal {
        vm.chainId(chain); vm.warp(1_800_000_000);
        BACK = [bytes32(uint256(0xb1)), bytes32(uint256(0xb2)), bytes32(uint256(0xb3))];
        deployer = address(uint160(uint256(keccak256(abi.encodePacked(hex"d694", CREATOR, hex"80")))));
        vm.etch(deployer, DEPLOYER_CODE);
        vm.etch(WL1, address(new Tok(18)).code); Tok(WL1).setDecimals(18);
        bytes memory code = abi.encodePacked(bytes32(0), type(PQ0X).creationCode);
        vm.prank(by, by);
        (bool ok, bytes memory r) = deployer.call(code);
        require(ok && r.length == 20);
        kernel = PQ0X(address(bytes20(r)));
        checker = SLHDSA128sVerifier(kernel.CHECKER());
        account = open(DAILY, BACK, guarded);
        vm.deal(address(account), 100 ether);
    }
    function open(bytes32 daily, bytes32[3] memory backups, bool guarded) internal returns (PQ0X) {
        PQ0X.Genesis memory g = PQ0X.Genesis(daily, guarded);
        PQ0X.Path memory p; PQ0X.Pair memory none;
        bytes32 root = kernel.accountRoot(g, backups, p, 0);
        return PQ0X(kernel.activate(g, backups, p, 0, none, root));
    }
    struct St { bool guarded; bool frozen; uint64 epoch; uint64 nonce; uint64 backupNonce; bytes32 daily; bytes32 backupSet; address by; }
    function st(PQ0X a) internal view returns (St memory s) { (s.guarded, s.frozen, s.epoch, s.nonce, s.backupNonce, s.daily, s.backupSet, s.by) = a.status(); }
}
