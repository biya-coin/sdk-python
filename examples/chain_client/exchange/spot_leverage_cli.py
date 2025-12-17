from pyinjective.wallet import PrivateKey
from pyinjective.proto.injective.exchange.v2 import spot_leverage_pb2 as sl_pb
from pyinjective.proto.injective.exchange.v2 import query_pb2_grpc as q_grpc
from pyinjective.proto.injective.exchange.v2 import query_pb2 as q_pb
from pyinjective.proto.injective.exchange.v2 import order_pb2 as ord_pb
from pyinjective.core.network import Network
from pyinjective.core.broadcaster import MsgBroadcasterWithPk
import argparse
import asyncio
import json
import logging
import os
import sys
import warnings
from decimal import Decimal

import dotenv

from pyinjective.async_client_v2 import AsyncClient

# 降低 pyinjective 客户端的日志级别，隐藏关闭时的警告
logging.getLogger(
    "pyinjective.async_client_v2.AsyncClient").setLevel(logging.ERROR)
# 抑制 SDK 关闭客户端时的 RuntimeWarning（不影响功能）
warnings.filterwarnings("ignore", category=RuntimeWarning,
                        module="pyinjective.async_client_v2")


# ------------- 基础设施 -------------
def build_network(args: argparse.Namespace) -> Network:
    if args.grpc_endpoint:
        return Network.custom(
            lcd_endpoint="",
            tm_websocket_endpoint=args.tm_ws or "",
            grpc_endpoint=args.grpc_endpoint,
            grpc_exchange_endpoint=args.exchange_grpc or args.grpc_endpoint,
            grpc_explorer_endpoint=args.explorer_grpc or args.exchange_grpc or args.grpc_endpoint,
            chain_stream_endpoint=args.chain_stream or args.grpc_endpoint,
            chain_id=args.chain_id or "injective-1",
            env=args.network or "custom",
            official_tokens_list_url="",
        )
    name = (args.network or "testnet").lower()
    mapper = {
        "mainnet": Network.mainnet,
        "testnet": Network.testnet,
        "devnet": Network.devnet,
        "local": Network.local,
    }
    if name not in mapper:
        raise ValueError(f"unsupported network: {name}")
    return mapper[name]()


async def init_clients(args: argparse.Namespace):
    network = build_network(args)
    client = AsyncClient(network)
    await client.initialize_tokens_from_chain_denoms()
    composer = await client.composer()

    gas_price = int((await client.current_chain_gas_price()) * (args.gas_multiplier or 1.1))
    if args.gas_price:
        gas_price = int(args.gas_price)

    broadcaster = MsgBroadcasterWithPk.new_using_simulation(
        network=network,
        private_key=args.private_key,
        gas_price=gas_price,
        client=client,
        composer=composer,
    )

    priv = PrivateKey.from_hex(args.private_key)
    pub = priv.to_public_key()
    address = pub.to_address()
    default_subaccount = address.get_subaccount_id(
        index=args.subaccount_index or 0)

    return client, composer, broadcaster, address, default_subaccount


def ensure_subaccount(args: argparse.Namespace, default_subaccount) -> str:
    return args.subaccount_id or default_subaccount


def load_json_file(path: str):
    if not path:
        raise ValueError("missing json file path")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ------------- 查询命令 -------------
async def cmd_params(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        resp = await stub.SpotLeverageParams(sl_pb.QuerySpotLeverageParamsRequest())
        print(resp)
    finally:
        await client.close_chain_channel()


async def cmd_pools(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        resp = await stub.AllLendingPools(sl_pb.QueryAllLendingPoolsRequest())
        print(resp)
    finally:
        await client.close_chain_channel()


async def cmd_pool(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        resp = await stub.LendingPool(sl_pb.QueryLendingPoolRequest(denom=args.denom))
        print(resp)
    finally:
        await client.close_chain_channel()


async def cmd_account(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        resp = await stub.SpotLeverageAccount(sl_pb.QuerySpotLeverageAccountRequest(subaccount_id=args.subaccount_id))
        print(resp)
    finally:
        await client.close_chain_channel()


async def cmd_risk(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        resp = await stub.RiskMetrics(sl_pb.QueryRiskMetricsRequest(subaccount_id=args.subaccount_id))
        print(resp)
    finally:
        await client.close_chain_channel()


async def cmd_rate_history(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        req = sl_pb.QueryLendingRateHistoryRequest(
            denom=args.denom,
            start_time=args.start_time or 0,
            end_time=args.end_time or 0,
            limit=args.limit or 0,
        )
        resp = await stub.LendingRateHistory(req)
        print(resp)
    finally:
        await client.close_chain_channel()


async def cmd_supply_record(args):
    client, _, _, _, _ = await init_clients(args)
    try:
        stub = q_grpc.QueryStub(client.chain_channel)
        resp = await stub.SupplyRecord(sl_pb.QuerySupplyRecordRequest(supplier=args.supplier, denom=args.denom))
        print(resp)
    finally:
        await client.close_chain_channel()


# ------------- 操作命令 -------------
async def cmd_enable(args):
    client, _, broadcaster, address, _ = await init_clients(args)
    try:
        msg = sl_pb.MsgEnableSpotLeverage(
            sender=address.to_acc_bech32(), subaccount_id=args.subaccount_id)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_disable(args):
    client, _, broadcaster, address, _ = await init_clients(args)
    try:
        msg = sl_pb.MsgDisableSpotLeverage(
            sender=address.to_acc_bech32(), subaccount_id=args.subaccount_id)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_supply(args):
    client, _, broadcaster, address, _ = await init_clients(args)
    try:
        # 用户输入的是“人类可读数量”，例如 100 = 100 USDT
        human_amount = Decimal(args.amount)

        # 现货杠杆链上逻辑：将 MsgSupplyToLendingPool.Amount 视为“人类可读数量”
        # 因此这里只需要做 LegacyDec 的 10^18 扩展，不做 token decimals 转换
        from pyinjective.core.token import Token
        amount_legacydec = Token.convert_value_to_extended_decimal_format(
            human_amount
        )
        amount_str = f"{amount_legacydec.normalize():f}"

        print(f"DEBUG: human_amount={human_amount}, amount_legacydec={amount_str}",
              file=sys.stderr)

        msg = sl_pb.MsgSupplyToLendingPool(
            sender=address.to_acc_bech32(),
            denom=args.denom,
            amount=amount_str,
        )

        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_withdraw(args):
    client, _, broadcaster, address, _ = await init_clients(args)
    try:
        # shares 说明：
        # - 链上 MsgWithdrawFromLendingPool 的 shares 口径是“链上最小单位数量”（与 denom decimals 对齐），并额外扩展 10^18；
        # - 为了让 CLI 与 supply 一样可直接输入“人类可读数量”（例如 USDT 输入 10000），默认会先按 denom decimals 转成链上最小单位；
        # - 如需兼容旧用法（直接输入链上最小单位数量），可加 --shares-chain-units 跳过 decimals 转换。
        human_shares = Decimal(args.shares)

        denom_decimals = 0
        if not getattr(args, "shares_chain_units", False):
            resp = await client.fetch_denom_decimal(args.denom)
            denom_decimals = int(resp.get("decimal", 0))

        from pyinjective.core.token import Token
        shares_chain_units = human_shares * Decimal(f"1e{denom_decimals}")
        shares_legacydec = Token.convert_value_to_extended_decimal_format(shares_chain_units)
        shares_str = f"{shares_legacydec.normalize():f}"

        msg = sl_pb.MsgWithdrawFromLendingPool(
            sender=address.to_acc_bech32(),
            denom=args.denom,
            shares=shares_str,
        )
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


def build_spot_order(composer, market_id, subaccount_id, fee_recipient, price, qty, side, cid, trigger_price=None):
    order_type = "BUY" if side.lower() == "buy" else "SELL"
    tp = Decimal(trigger_price) if trigger_price is not None else None
    return composer.spot_order(
        market_id=market_id,
        subaccount_id=subaccount_id,
        fee_recipient=fee_recipient,
        price=Decimal(price),
        quantity=Decimal(qty),
        order_type=order_type,
        cid=cid,
        trigger_price=tp,
    )


async def cmd_limit_order(args):
    client, composer, broadcaster, address, default_sub = await init_clients(args)
    try:
        sub_id = ensure_subaccount(args, default_sub)
        order = build_spot_order(
            composer=composer,
            market_id=args.market_id,
            subaccount_id=sub_id,
            fee_recipient=args.fee_recipient or address.to_acc_bech32(),
            price=args.price,
            qty=args.qty,
            side=args.side,
            cid=args.cid or "",
            trigger_price=args.trigger_price,
        )
        msg = sl_pb.MsgCreateSpotLeverageLimitOrder(
            sender=address.to_acc_bech32(), order=order)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_market_order(args):
    client, composer, broadcaster, address, default_sub = await init_clients(args)
    try:
        sub_id = ensure_subaccount(args, default_sub)
        # 市价单：price 作为滑点保护价
        order = build_spot_order(
            composer=composer,
            market_id=args.market_id,
            subaccount_id=sub_id,
            fee_recipient=args.fee_recipient or address.to_acc_bech32(),
            price=args.price or "0",
            qty=args.qty,
            side=args.side,
            cid=args.cid or "",
            trigger_price=args.trigger_price,
        )
        msg = sl_pb.MsgCreateSpotLeverageMarketOrder(
            sender=address.to_acc_bech32(), order=order)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_cancel(args):
    client, _, broadcaster, address, default_sub = await init_clients(args)
    try:
        sub_id = ensure_subaccount(args, default_sub)
        msg = sl_pb.MsgCancelSpotLeverageOrder(
            sender=address.to_acc_bech32(),
            market_id=args.market_id,
            subaccount_id=sub_id,
            order_hash=args.order_hash or "",
            cid=args.cid or "",
        )
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_batch_limit(args):
    client, composer, broadcaster, address, default_sub = await init_clients(args)
    try:
        orders_json = load_json_file(args.orders_json)
        if not isinstance(orders_json, list) or len(orders_json) == 0:
            raise ValueError("orders_json must be a non-empty list")
        orders = []
        for item in orders_json:
            sub_id = item.get("subaccount_id") or default_sub
            fee_recipient = item.get(
                "fee_recipient") or address.to_acc_bech32()
            orders.append(
                build_spot_order(
                    composer=composer,
                    market_id=item["market_id"],
                    subaccount_id=sub_id,
                    fee_recipient=fee_recipient,
                    price=item["price"],
                    qty=item["qty"],
                    side=item["side"],
                    cid=item.get("cid", ""),
                    trigger_price=item.get("trigger_price"),
                )
            )
        msg = sl_pb.MsgBatchCreateSpotLeverageLimitOrders(
            sender=address.to_acc_bech32(), orders=orders)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_batch_cancel(args):
    client, _, broadcaster, address, default_sub = await init_clients(args)
    try:
        items_json = load_json_file(args.items_json)
        if not isinstance(items_json, list) or len(items_json) == 0:
            raise ValueError("items_json must be a non-empty list")
        data_items = []
        for item in items_json:
            sub_id = item.get("subaccount_id") or default_sub
            if not item.get("order_hash") and not item.get("cid"):
                raise ValueError("each cancel item requires order_hash or cid")
            data_items.append(
                sl_pb.SpotLeverageOrderData(
                    market_id=item["market_id"],
                    subaccount_id=sub_id,
                    order_hash=item.get("order_hash", ""),
                    cid=item.get("cid", ""),
                    order_mask=int(item.get("order_mask", 0)),
                )
            )
        msg = sl_pb.MsgBatchCancelSpotLeverageOrders(
            sender=address.to_acc_bech32(), data=data_items)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


async def cmd_update_params(args):
    client, _, broadcaster, _, _ = await init_clients(args)
    try:
        params_obj = load_json_file(args.params_json)
        # 简单把 json 映射到 SpotLeverageParams，要求调用者提供完整字段
        params = sl_pb.SpotLeverageParams(**params_obj)
        msg = sl_pb.MsgUpdateSpotLeverageParams(
            authority=args.authority, params=params)
        res = await broadcaster.broadcast([msg])
        print(res)
    finally:
        await client.close_chain_channel()


# ------------- CLI -------------
def add_common_args(p):
    p.add_argument("--network", help="mainnet/testnet/devnet/local/custom",
                   default=os.getenv("INJECTIVE_NETWORK"))
    p.add_argument("--grpc-endpoint", help="custom chain grpc endpoint",
                   default=os.getenv("INJECTIVE_GRPC_ENDPOINT"))
    p.add_argument("--exchange-grpc", help="custom exchange grpc endpoint",
                   default=os.getenv("INJECTIVE_EXCHANGE_GRPC"))
    p.add_argument("--chain-stream", help="custom chain stream grpc endpoint",
                   default=os.getenv("INJECTIVE_CHAIN_STREAM"))
    p.add_argument("--tm-ws", help="tendermint websocket endpoint",
                   default=os.getenv("INJECTIVE_TM_WS"))
    p.add_argument("--explorer-grpc", help="custom explorer grpc endpoint",
                   default=os.getenv("INJECTIVE_EXPLORER_GRPC"))
    p.add_argument("--chain-id", help="chain id",
                   default=os.getenv("INJECTIVE_CHAIN_ID"))
    p.add_argument("--gas-price", help="override gas price (int, chain units)",
                   default=os.getenv("INJECTIVE_GAS_PRICE"))
    p.add_argument("--gas-multiplier", type=float, default=None,
                   help="gas price multiplier (default 1.1)")
    p.add_argument("--private-key", required=False,
                   default=os.getenv("INJECTIVE_PRIVATE_KEY"), help="hex private key")
    p.add_argument("--subaccount-index", type=int, default=0,
                   help="default subaccount index")


def main():
    dotenv.load_dotenv()
    parser = argparse.ArgumentParser(description="Spot Leverage CLI")
    subparsers = parser.add_subparsers(dest="cmd")

    # 查询
    sp = subparsers.add_parser("params", help="Query spot leverage params")
    add_common_args(sp)
    sp.set_defaults(func=cmd_params)

    sp = subparsers.add_parser("pools", help="Query all lending pools")
    add_common_args(sp)
    sp.set_defaults(func=cmd_pools)

    sp = subparsers.add_parser("pool", help="Query one lending pool")
    add_common_args(sp)
    sp.add_argument("--denom", required=True)
    sp.set_defaults(func=cmd_pool)

    sp = subparsers.add_parser("account", help="Query spot leverage account")
    add_common_args(sp)
    sp.add_argument("--subaccount-id", required=True)
    sp.set_defaults(func=cmd_account)

    sp = subparsers.add_parser("risk", help="Query risk metrics")
    add_common_args(sp)
    sp.add_argument("--subaccount-id", required=True)
    sp.set_defaults(func=cmd_risk)

    sp = subparsers.add_parser(
        "rate-history", help="Query lending rate history")
    add_common_args(sp)
    sp.add_argument("--denom", required=True)
    sp.add_argument("--start-time", type=int, default=0)
    sp.add_argument("--end-time", type=int, default=0)
    sp.add_argument("--limit", type=int, default=0)
    sp.set_defaults(func=cmd_rate_history)

    sp = subparsers.add_parser("supply-record", help="Query supply record")
    add_common_args(sp)
    sp.add_argument("--supplier", required=True)
    sp.add_argument("--denom", required=True)
    sp.set_defaults(func=cmd_supply_record)

    # 操作
    sp = subparsers.add_parser("enable", help="Enable spot leverage")
    add_common_args(sp)
    sp.add_argument("--subaccount-id", required=True)
    sp.set_defaults(func=cmd_enable)

    sp = subparsers.add_parser("disable", help="Disable spot leverage")
    add_common_args(sp)
    sp.add_argument("--subaccount-id", required=True)
    sp.set_defaults(func=cmd_disable)

    sp = subparsers.add_parser("supply", help="Supply to lending pool")
    add_common_args(sp)
    sp.add_argument("--denom", required=True)
    sp.add_argument("--amount", required=True,
                    help="amount in human unit, e.g. 100 for 100 USDT")
    sp.set_defaults(func=cmd_supply)

    sp = subparsers.add_parser("withdraw", help="Withdraw from lending pool")
    add_common_args(sp)
    sp.add_argument("--denom", required=True)
    sp.add_argument("--shares", required=True,
                    help="shares in human unit (e.g. 50). Use --shares-chain-units to pass chain units directly.")
    sp.add_argument("--shares-chain-units", action="store_true",
                    help="interpret --shares as chain units (skip denom decimals conversion)")
    sp.set_defaults(func=cmd_withdraw)

    sp = subparsers.add_parser("limit", help="Place spot leverage limit order")
    add_common_args(sp)
    sp.add_argument("--market-id", required=True)
    sp.add_argument("--price", required=True, help="price (human)")
    sp.add_argument("--qty", required=True, help="quantity (human)")
    sp.add_argument("--side", required=True, choices=["buy", "sell"])
    sp.add_argument("--fee-recipient", help="fee recipient bech32")
    sp.add_argument("--cid", help="client order id")
    sp.add_argument("--trigger-price", help="trigger price (optional)")
    sp.add_argument("--subaccount-id", help="override subaccount id (hex)")
    sp.set_defaults(func=cmd_limit_order)

    sp = subparsers.add_parser(
        "market", help="Place spot leverage market order")
    add_common_args(sp)
    sp.add_argument("--market-id", required=True)
    sp.add_argument("--qty", required=True, help="quantity (human)")
    sp.add_argument("--side", required=True, choices=["buy", "sell"])
    sp.add_argument("--price", help="optional slippage price cap/floor")
    sp.add_argument("--fee-recipient", help="fee recipient bech32")
    sp.add_argument("--cid", help="client order id")
    sp.add_argument("--trigger-price", help="trigger price (optional)")
    sp.add_argument("--subaccount-id", help="override subaccount id (hex)")
    sp.set_defaults(func=cmd_market_order)

    sp = subparsers.add_parser("cancel", help="Cancel spot leverage order")
    add_common_args(sp)
    sp.add_argument("--market-id", required=True)
    sp.add_argument("--order-hash", help="order hash")
    sp.add_argument("--cid", help="client order id")
    sp.add_argument("--subaccount-id", help="override subaccount id (hex)")
    sp.set_defaults(func=cmd_cancel)

    sp = subparsers.add_parser(
        "batch-limit", help="Batch create spot leverage limit orders from json file")
    add_common_args(sp)
    sp.add_argument("--orders-json", required=True,
                    help="path to json array, items: market_id, price, qty, side, [subaccount_id], [fee_recipient], [cid], [trigger_price]")
    sp.add_argument("--subaccount-id",
                    help="default subaccount id for items (hex)")
    sp.set_defaults(func=cmd_batch_limit)

    sp = subparsers.add_parser(
        "batch-cancel", help="Batch cancel spot leverage orders from json file")
    add_common_args(sp)
    sp.add_argument("--items-json", required=True,
                    help="path to json array, items: market_id, [subaccount_id], [order_hash], [cid], [order_mask]")
    sp.add_argument("--subaccount-id",
                    help="default subaccount id for items (hex)")
    sp.set_defaults(func=cmd_batch_cancel)

    sp = subparsers.add_parser(
        "update-params", help="Update spot leverage params (admin/governance)")
    add_common_args(sp)
    sp.add_argument("--authority", required=True,
                    help="governance/admin address")
    sp.add_argument("--params-json", required=True,
                    help="json object matching SpotLeverageParams fields")
    sp.set_defaults(func=cmd_update_params)

    args = parser.parse_args()
    if not getattr(args, "func", None):
        parser.print_help()
        sys.exit(1)
    if not args.private_key:
        print("error: missing private key (set INJECTIVE_PRIVATE_KEY or --private-key)", file=sys.stderr)
        sys.exit(1)
    # 额外参数校验，避免缺参数直接广播
    if args.cmd == "cancel" and not args.order_hash and not args.cid:
        print("error: cancel requires --order-hash or --cid", file=sys.stderr)
        sys.exit(1)
    if args.cmd == "batch-cancel" and args.items_json is None:
        print("error: batch-cancel requires --items-json", file=sys.stderr)
        sys.exit(1)
    if args.cmd == "batch-limit" and args.orders_json is None:
        print("error: batch-limit requires --orders-json", file=sys.stderr)
        sys.exit(1)
    if args.cmd == "update-params" and (not args.params_json or not args.authority):
        print(
            "error: update-params requires --authority and --params-json", file=sys.stderr)
        sys.exit(1)
    asyncio.run(args.func(args))


if __name__ == "__main__":
    main()
