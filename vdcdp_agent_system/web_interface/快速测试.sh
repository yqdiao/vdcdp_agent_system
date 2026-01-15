#!/bin/bash
# Web界面快速测试脚本

echo "=========================================="
echo "🔍 Web界面快速测试"
echo "=========================================="
echo ""

BASE_URL="http://localhost:5001"

# 测试1: 服务器连接
echo "测试1: 服务器连接..."
if curl -s "$BASE_URL" > /dev/null 2>&1; then
    echo "✅ 服务器连接成功"
else
    echo "❌ 服务器连接失败"
    echo "   请检查服务器是否正在运行"
    exit 1
fi
echo ""

# 测试2: 状态API
echo "测试2: /api/status..."
STATUS_RESPONSE=$(curl -s "$BASE_URL/api/status")
if [ $? -eq 0 ]; then
    echo "✅ 状态API正常"
    echo "   响应: $(echo $STATUS_RESPONSE | head -c 100)..."
else
    echo "❌ 状态API失败"
fi
echo ""

# 测试3: 生成实例API
echo "测试3: /api/generate_instance..."
INSTANCE_RESPONSE=$(curl -s "$BASE_URL/api/generate_instance")
if [ $? -eq 0 ]; then
    echo "✅ 生成实例API正常"
    HAS_INSTANCE=$(echo $INSTANCE_RESPONSE | grep -o '"instance"' | wc -l)
    if [ $HAS_INSTANCE -gt 0 ]; then
        echo "   ✅ 返回了实例数据"
    else
        echo "   ⚠️  响应格式可能不正确"
    fi
else
    echo "❌ 生成实例API失败"
fi
echo ""

# 测试4: 启动训练API
echo "测试4: /api/start_training..."
TRAIN_RESPONSE=$(curl -s -X POST "$BASE_URL/api/start_training" \
    -H "Content-Type: application/json" \
    -d '{"n_customers": 20, "num_epochs": 5, "batch_size": 2}')
if [ $? -eq 0 ]; then
    echo "✅ 启动训练API正常"
    echo "   响应: $TRAIN_RESPONSE"
    
    # 等待2秒后检查状态
    echo ""
    echo "等待2秒后检查训练状态..."
    sleep 2
    
    STATUS_AFTER=$(curl -s "$BASE_URL/api/status")
    IS_TRAINING=$(echo $STATUS_AFTER | grep -o '"is_training":true' | wc -l)
    if [ $IS_TRAINING -gt 0 ]; then
        echo "✅ 训练正在运行"
    else
        echo "⚠️  训练可能未启动或已结束"
    fi
else
    echo "❌ 启动训练API失败"
fi
echo ""

echo "=========================================="
echo "✅ 测试完成"
echo "=========================================="
echo ""
echo "💡 如果所有测试都通过，但浏览器中仍然无法交互，"
echo "   请检查："
echo "   1. 浏览器控制台是否有JavaScript错误"
echo "   2. 网络标签中请求是否正常发送"
echo "   3. 访问诊断工具: $BASE_URL/diagnostics"
echo ""

