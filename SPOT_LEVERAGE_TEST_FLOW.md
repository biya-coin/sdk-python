# 现货杠杆功能完整测试流程

本文档提供现货杠杆功能的端到端测试流程，包括服务端准备和客户端测试步骤。

## 一、服务端准备（injective-core 链上配置）

### 1.1 创建现货市场

现货杠杆交易需要至少一个现货市场。确保链上已有可用的现货市场：

```bash
# 示例：创建 INJ/USDT 现货市场（需要治理提案或直接调用）
# 市场 ID 通常是 0x... 格式的十六进制字符串
```

### 1.2 准备流动性（Maker 订单）

杠杆交易需要市场有足够的流动性，特别是：

- **清算场景**：需要跨币种清算时，必须有其他市场的流动性
- **正常交易**：需要有对手盘订单

**建议：**

- 在目标市场放置一些 maker 订单（限价单）
- 如果有多个市场（如 ATOM/USDT、BTC/USDT），确保都有流动性

### 1.3 初始化借贷池

借贷池需要有人存入资金才能借出。如果池子为空，需要先存款：

```bash
# 使用 spotcli 存款到借贷池
./spotcli supply --denom USDT --amount 10000 \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <your-private-key>
```

**检查借贷池状态：**

```bash
./spotcli pools
./spotcli pool --denom USDT
```

### 1.4 确认账户余额

确保测试账户有足够的余额：

- **存款到借贷池**：需要对应代币余额
- **杠杆交易**：需要保证金（可以是持仓代币或借贷代币）
- **Gas 费**：需要 INJ 作为 gas

### 1.5 链参数检查（可选）

确认链上参数是否允许杠杆交易：

- `atomic_market_order_access_level`：如果使用市价单，可能需要设置为 `Everyone`
- 其他杠杆相关参数已在 `params` 查询中可见

---

## 二、客户端测试流程

### 阶段 1：基础查询（验证环境）

#### 1.1 查询杠杆参数

```bash
./spotcli params \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回所有杠杆参数（杠杆倍数、保证金率、利率模型等）

#### 1.2 查询借贷池列表

```bash
./spotcli pools \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回所有借贷池信息（denom、总供应量、总借款量、利率等）

#### 1.3 查询单个借贷池

```bash
./spotcli pool --denom USDT \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回 USDT 借贷池的详细信息

#### 1.4 查询利率历史（如果有历史数据）

```bash
./spotcli rate-history --denom USDT --limit 10 \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回最近的利率快照记录

---

### 阶段 2：账户管理

#### 2.1 查询账户状态（启用前）

```bash
# 获取你的 subaccount_id（通常是 0x... 格式）
SUBACCOUNT_ID="0x..."  # 替换为实际值

./spotcli account --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 可能返回账户不存在或 `enabled: false`

#### 2.2 启用杠杆账户

```bash
./spotcli enable --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回交易哈希，交易成功后账户启用

#### 2.3 再次查询账户状态（启用后）

```bash
./spotcli account --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** `enabled: true`，`status` 为正常状态

#### 2.4 查询风险指标

```bash
./spotcli risk --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回风险指标（资产价值、借款价值、保证金率、风险等级等）

---

### 阶段 3：借贷池操作

#### 3.1 存款到借贷池

```bash
./spotcli supply --denom USDT --amount 1000 \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回交易哈希，成功后借贷池总供应量增加

**验证：**

```bash
./spotcli pool --denom USDT  # 查看总供应量变化
./spotcli supply-record --supplier <your-address> --denom USDT  # 查看存款记录
```

#### 3.2 从借贷池提取（可选）

```bash
# 注意：shares 是份额，不是金额
# 需要先查询 supply-record 获取 share_amount
./spotcli withdraw --denom USDT --shares 500 \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

---

### 阶段 4：杠杆交易

#### 4.1 准备市场信息

```bash
# 获取市场 ID（例如：0x...）
MARKET_ID="0x..."  # 替换为实际市场 ID
```

#### 4.2 杠杆限价买入

```bash
./spotcli limit \
  --market-id $MARKET_ID \
  --price 10.5 \
  --qty 1 \
  --side buy \
  --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**预期：** 返回交易哈希，订单创建成功

**说明：**

- 如果账户余额不足，系统会自动从借贷池借款
- 订单成交后，会形成杠杆持仓

#### 4.3 查询账户状态（下单后）

```bash
./spotcli account --subaccount-id $SUBACCOUNT_ID
./spotcli risk --subaccount-id $SUBACCOUNT_ID
```

**预期：**

- `account` 显示 `borrows`（借款记录）和 `positions`（持仓）
- `risk` 显示借款价值、资产价值、保证金率等

#### 4.4 杠杆限价卖出

```bash
./spotcli limit \
  --market-id $MARKET_ID \
  --price 11.0 \
  --qty 0.5 \
  --side sell \
  --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

#### 4.5 杠杆市价单（可选）

```bash
# price 作为滑点保护价（可选）
./spotcli market \
  --market-id $MARKET_ID \
  --qty 0.5 \
  --side buy \
  --price 10.8 \
  --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

#### 4.6 批量下单（可选）

```bash
# 创建 orders.json 文件
cat > orders.json <<EOF
[
  {
    "market_id": "$MARKET_ID",
    "price": "10.5",
    "qty": "1",
    "side": "buy"
  },
  {
    "market_id": "$MARKET_ID",
    "price": "11.0",
    "qty": "0.5",
    "side": "sell"
  }
]
EOF

./spotcli batch-limit --orders-json orders.json \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

---

### 阶段 5：订单管理

#### 5.1 取消订单（通过 order_hash）

```bash
# 从订单创建返回的交易中获取 order_hash
ORDER_HASH="0x..."  # 替换为实际订单哈希

./spotcli cancel \
  --market-id $MARKET_ID \
  --order-hash $ORDER_HASH \
  --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

#### 5.2 取消订单（通过 CID）

```bash
# 如果下单时指定了 --cid
./spotcli cancel \
  --market-id $MARKET_ID \
  --cid "my-order-001" \
  --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

#### 5.3 批量撤单（可选）

```bash
# 创建 cancel_items.json 文件
cat > cancel_items.json <<EOF
[
  {
    "market_id": "$MARKET_ID",
    "order_hash": "0x...",
    "subaccount_id": "$SUBACCOUNT_ID"
  },
  {
    "market_id": "$MARKET_ID",
    "cid": "my-order-001",
    "subaccount_id": "$SUBACCOUNT_ID"
  }
]
EOF

./spotcli batch-cancel --items-json cancel_items.json \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

---

### 阶段 6：风险监控与清算测试

#### 6.1 持续监控风险指标

```bash
# 定期查询风险指标，观察保证金率变化
./spotcli risk --subaccount-id $SUBACCOUNT_ID
```

**关键指标：**

- `margin_ratio`：保证金率（低于 `warning_risk_threshold` 会触发警告）
- `risk_level`：风险等级（0=安全, 1=正常, 2=警告, 3=危险）
- `account_equity`：账户权益

#### 6.2 触发清算测试（高级）

**前提条件：**

- 账户有杠杆持仓和借款
- 保证金率接近或低于清算阈值
- 市场有足够流动性

**测试步骤：**

1. 创建杠杆持仓（买入）
2. 等待价格波动或手动触发清算条件
3. 观察清算是否自动执行
4. 查询账户状态，确认借款是否被部分/全部清算

**注意：** 清算通常由链上自动触发，客户端无法直接调用清算函数。

---

### 阶段 7：还款测试（通过平仓）

杠杆账户的还款通常通过以下方式：

1. **卖出持仓**：卖出杠杆买入的资产，会自动偿还部分借款
2. **自动还款**：当账户有盈余时，系统可能自动还款

**测试步骤：**

```bash
# 1. 查询当前借款
./spotcli account --subaccount-id $SUBACCOUNT_ID

# 2. 卖出部分或全部持仓
./spotcli limit \
  --market-id $MARKET_ID \
  --price 11.0 \
  --qty 1 \
  --side sell \
  --subaccount-id $SUBACCOUNT_ID

# 3. 等待订单成交后，再次查询账户
./spotcli account --subaccount-id $SUBACCOUNT_ID
# 预期：borrows 减少或消失
```

---

### 阶段 8：禁用杠杆账户（可选）

```bash
./spotcli disable --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint <endpoint> \
  --chain-id <chain-id> \
  --private-key <private-key>
```

**注意：** 禁用前需要：

- 平仓所有杠杆持仓
- 偿还所有借款
- 否则可能失败

---

## 三、测试检查清单

### 功能覆盖

- [ ] 查询参数
- [ ] 查询借贷池（列表/单个）
- [ ] 查询账户状态
- [ ] 查询风险指标
- [ ] 查询利率历史
- [ ] 查询存款记录
- [ ] 启用/禁用杠杆账户
- [ ] 存款到借贷池
- [ ] 从借贷池提取
- [ ] 杠杆限价单（买入/卖出）
- [ ] 杠杆市价单（买入/卖出）
- [ ] 批量下单
- [ ] 取消订单（order_hash/CID）
- [ ] 批量撤单
- [ ] 风险监控
- [ ] 清算场景（如可触发）

### 边界情况

- [ ] 余额不足时的错误处理
- [ ] 市场不存在时的错误处理
- [ ] 订单参数无效时的错误处理
- [ ] 杠杆账户未启用时的错误处理
- [ ] 保证金不足时的错误处理

---

## 四、常见问题

### Q1: 订单创建失败，提示余额不足

**A:** 检查账户余额，或确认借贷池是否有足够资金可借。

### Q2: 杠杆账户启用失败

**A:** 检查 subaccount_id 格式是否正确（0x... 格式），确认账户有足够余额支付 gas。

### Q3: 清算没有触发

**A:** 确认账户保证金率是否低于清算阈值，检查市场是否有流动性，确认链参数 `atomic_market_order_access_level` 是否允许清算。

### Q4: 跨币种清算失败

**A:** 确保目标市场（用于卖出资产的市场）有足够的流动性（maker 订单）。

---

## 五、测试环境变量设置（可选）

创建 `.env` 文件（在 `sdk-python` 根目录）：

```bash
INJECTIVE_PRIVATE_KEY=88cbead91aee890d27bf06e003ade3d4e952427e88f88d31d61d3ef5e5d54305
INJECTIVE_GRPC_ENDPOINT=123.58.219.178:9900
INJECTIVE_CHAIN_ID=injective-1
INJECTIVE_NETWORK=custom
```

这样就不需要在每个命令中重复指定这些参数。

---

## 六、测试脚本示例

可以创建一个测试脚本自动化部分流程：

```bash
#!/bin/bash
# test_spot_leverage.sh

ENDPOINT="123.58.219.178:9900"
CHAIN_ID="injective-1"
PRIVATE_KEY="88cbead91aee890d27bf06e003ade3d4e952427e88f88d31d61d3ef5e5d54305"
SUBACCOUNT_ID="0x..."  # 替换为实际值
MARKET_ID="0x..."      # 替换为实际值

echo "=== 1. 查询参数 ==="
./spotcli params --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY

echo "=== 2. 查询借贷池 ==="
./spotcli pools --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY

echo "=== 3. 启用杠杆账户 ==="
./spotcli enable --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY

echo "=== 4. 查询账户状态 ==="
./spotcli account --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY

echo "=== 5. 存款到借贷池 ==="
./spotcli supply --denom USDT --amount 1000 \
  --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY

echo "=== 6. 创建杠杆订单 ==="
./spotcli limit --market-id $MARKET_ID --price 10.5 --qty 1 --side buy \
  --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY

echo "=== 7. 查询风险指标 ==="
./spotcli risk --subaccount-id $SUBACCOUNT_ID \
  --grpc-endpoint $ENDPOINT --chain-id $CHAIN_ID --private-key $PRIVATE_KEY
```

---

**提示：** 建议按阶段逐步测试，每个阶段验证通过后再进入下一阶段。遇到问题时，先检查服务端配置和账户状态。
