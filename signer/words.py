"""The tool answers said in words. They explain raw values and also say who is behind each address, such as the age of a new
program. Facts only: nothing here says safe or dangerous."""
from eth_utils import to_checksum_address

SAFE_SLOTS = {
    "0x0": "code",
    "0x5": "counter",
    "0x6c9a6c4a39284e37ed1cf53d337577d14212a4870fb976a4366c693b939918d5": "helper",
}


def amount_of(raw: str, token: dict) -> str:
    name = token.get("token", "units of an unnamed token")
    return f"{_number(int(raw) / 10 ** token.get('decimals', 0))} {name}"


def _number(value: float) -> str:
    return f"{value:.2e}" if value >= 1e15 else f"{value:,.8f}".rstrip("0").rstrip(".")


def what(tools, address: str) -> str:
    seen = tools.inspect_address(address)
    if seen["kind"] == "contract":
        return f"a contract that is {seen['age_days']:g} days old"
    count = seen["transactions_sent"]
    return f"a plain wallet, controlled by whoever holds its key, with {count} transaction{'' if count == 1 else 's'} sent so far"


def who(tools, address: str) -> str:
    return f"{address}, {what(tools, address)}"


def say_effects(tools, effects: dict) -> list[str]:
    """What the transaction does to this wallet."""
    if not effects["succeeds"]:
        return ["The transaction fails and changes nothing."]
    wallet = tools.case.wallet.lower()
    lines = []
    for move in effects["eth_moved"]:
        lines.append(_move(tools, move, f"{_number(move['eth'])} ETH", wallet))
    for move in effects["token_transfers"]:
        lines.append(_move(tools, move, amount_of(move["amount"], tools._token(move["token"].lower())), wallet))
    for item in effects["approvals"]:
        if item["owner"].lower() != wallet:
            continue
        token = tools._token(item["token"].lower())
        if "operator" in item:
            taker, share = item["operator"], f"every item of the collection {item['token']}"
            if not item["all"]:
                lines.append(f"{taker} may no longer take items of the collection {item['token']}.")
                continue
        else:
            taker, share = item["spender"], f"any amount of {token.get('token', item['token'])}" if item["amount"] == "unlimited" else f"up to {amount_of(item['amount'], token)}"
        lines.append(f"A lasting permission: {taker} may take {share} out of your wallet at any time, without asking you again. {taker} is {what(tools, taker)}.")
    for write in effects["storage_written_in_your_wallet"]:
        lines.append(_write(tools, write))
    return lines or ["Nothing changes."]


def _move(tools, move: dict, amount: str, wallet: str) -> str:
    if move["to"].lower() == wallet:
        return f"{amount} comes into your wallet from {move['from']}."
    if move["from"].lower() == wallet:
        return f"{amount} leaves your wallet and goes to {who(tools, move['to'])}."
    return f"{amount} then goes on from {move['from']} to {who(tools, move['to'])}."


def _write(tools, write: dict) -> str:
    kind = SAFE_SLOTS.get(write["slot"]) if tools.case.wallet_kind == "Safe" else None
    if kind == "counter":
        return "The wallet's transaction counter goes up by one, as it always does."
    if kind == "helper":
        return f"The wallet's helper contract for incoming calls changes from {write['before']} to {write['after']}."
    if kind == "code":
        return f"The program your wallet runs is replaced. Slot 0 of a Safe holds the address of its program, and it changes from {write['before']} to {who(tools, to_checksum_address(_full(write['after'])))}. From then on the new program decides who can move everything in this wallet."
    return f"Storage slot {write['slot']} of your wallet changes from {write['before']} to {write['after']}. Its meaning is not known."


def _full(word: str) -> str:
    return "0x" + word[2:].rjust(40, "0")[-40:]


def say_receivers(tools, effects: dict, paid: list[dict]) -> list[str]:
    """Has this wallet dealt with the receivers of this transaction before?"""
    wallet = tools.case.wallet.lower()
    receivers = [move["to"] for move in effects.get("eth_moved", []) + effects.get("token_transfers", [])]
    receivers += [item.get("spender") or item["operator"] for item in effects.get("approvals", []) if item["owner"].lower() == wallet]
    lines = []
    for address in dict.fromkeys(address for address in receivers if address.lower() != wallet):
        same = [item for item in paid if item["to"].lower() == address.lower()]
        alike = [item for item in paid if item["to"].lower() != address.lower() and _ends(item["to"]) == _ends(address)]
        if same:
            lines.append(f"{address} is in the list, last paid on {same[0]['day']}.")
        elif alike:
            lines.append(f"{address} is not in the list. {alike[0]['to']} is, paid on {alike[0]['day']}: it has the same first and last four characters, but it is a different address.")
        else:
            lines.append(f"{address} is not in the list.")
    return lines


def _ends(address: str) -> str:
    return (address[2:6] + address[-4:]).lower()
