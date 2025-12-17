# 现货杠杆功能命令行测试指南

本文档介绍如何在本仓库直接通过命令行测试现货杠杆相关的所有单条功能（查询、开关杠杆、存取款、下单、撤单）。工具位置：`examples/chain_client/exchange/spot_leverage_cli.py`，根目录有短入口 `./spotcli`。

## 环境准备

1. 安装依赖

在仓库根目录执行（使用已配置的 Python 3.11 环境）：

```bash
pip3 install -r requirements-cli.txt
```

`requirements-cli.txt` 内容：

- `-e .` （以可编辑方式安装本仓库代码和本地 proto）
- `python-dotenv`

2. 设置私钥（必填，hex）：

- 环境变量 `INJECTIVE_PRIVATE_KEY`，或
- 命令行参数 `--private-key <hex>`

3. 网络配置（可选）：

- 预置网络：`--network mainnet|testnet|devnet|local`（默认 testnet）。
- 自定义端点（优先级更高）：`--grpc-endpoint`（链 gRPC），`--exchange-grpc`（撮合 gRPC），`--chain-id` 等。

4. Gas 相关（可选）：

- 默认取链上 gas price ×1.1。
- 可用 `--gas-price <int>` 或 `--gas-multiplier <float>` 覆盖。

## 快速使用

在仓库根目录：

```bash
chmod +x ./spotcli    # 仅首次需要
./spotcli params
./spotcli pools
./spotcli pool --denom USDT
./spotcli account --subaccount-id 0x...
./spotcli risk --subaccount-id 0x...
./spotcli rate-history --denom USDT --limit 10
./spotcli supply-record --supplier inj1... --denom USDT

./spotcli enable  --subaccount-id 0x...
./spotcli disable --subaccount-id 0x...
./spotcli supply  --denom USDT --amount 100
./spotcli withdraw --denom USDT --shares 50
./spotcli limit   --market-id 0x... --price 10.5 --qty 1 --side buy
./spotcli market  --market-id 0x... --qty 1 --side buy --price 11.0   # price 为滑点保护，可选
./spotcli cancel  --market-id 0x... --order-hash 0x...                # 或 --cid CID
./spotcli batch-limit  --orders-json orders.json
./spotcli batch-cancel --items-json cancel_items.json
./spotcli update-params --authority inj1... --params-json params.json
```

等价长命令（无需 chmod）：
`python -m examples.chain_client.exchange.spot_leverage_cli <subcommand> ...`

## 子命令一览

- 查询类：

  - `params`：现货杠杆参数
  - `pools` / `pool --denom <denom>`：借贷池列表 / 单个借贷池
  - `account --subaccount-id <hex>`：杠杆账户
  - `risk --subaccount-id <hex>`：风险指标
  - `rate-history --denom <denom> [--start-time ts] [--end-time ts] [--limit n]`：利率历史
  - `supply-record --supplier inj1... --denom <denom>`：存款记录

- 操作类：

  - `enable --subaccount-id <hex>` / `disable --subaccount-id <hex>`
  - `supply --denom <denom> --amount <human>`（存入借贷池）
  - `withdraw --denom <denom> --shares <human>`（按份额提取）
  - `limit --market-id <id> --price <human> --qty <human> --side buy|sell [--cid CID] [--trigger-price P]`
  - `market --market-id <id> --qty <human> --side buy|sell [--price P] [--cid CID] [--trigger-price P]`
    - `price` 为滑点保护价，可选；未给则默认为 0。
  - `cancel --market-id <id> [--order-hash 0x...] [--cid CID]`（二选一必填）
  - `batch-limit --orders-json <path>`：批量限价下单，json 数组元素需包含 `market_id, price, qty, side`，可选 `subaccount_id, fee_recipient, cid, trigger_price`
  - `batch-cancel --items-json <path>`：批量撤单，json 数组元素需包含 `market_id`，至少给 `order_hash` 或 `cid`，可选 `subaccount_id, order_mask`
  - `update-params --authority <addr> --params-json <path>`：更新现货杠杆参数（治理/管理员）

## 安全校验

- 私钥缺失会直接报错退出。
- `cancel` 必须提供 `--order-hash` 或 `--cid`。
- 其他必填参数已在 argparse 层声明为 required。

请在操作前确认链上已有对应的市场、流动性，并确保账户余额充足。
