#!/usr/bin/env python3
"""
测试代码 - 检查错误
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("="*60)
print("代码测试")
print("="*60)
print()

# 1. 测试导入
print("1. 测试模块导入...")
try:
    from config import *
    print("   ✅ config导入成功")
except Exception as e:
    print(f"   ❌ config导入失败: {e}")
    sys.exit(1)

try:
    from data_generator import VDCDPDataGenerator
    print("   ✅ data_generator导入成功")
except Exception as e:
    print(f"   ❌ data_generator导入失败: {e}")
    sys.exit(1)

try:
    from models import VDCDPAgent
    print("   ✅ models导入成功")
except Exception as e:
    print(f"   ❌ models导入失败: {e}")
    sys.exit(1)

try:
    from trainer import VDCDPTrainer
    print("   ✅ trainer导入成功")
except Exception as e:
    print(f"   ❌ trainer导入失败: {e}")
    sys.exit(1)

print()

# 2. 测试数据生成
print("2. 测试数据生成...")
try:
    config = {
        'n_customers': 10,
        'K': 3,
        'truck_capacity': 50.0,
        'truck_velocity': 1.0,
        'truck_max_distance_factor': 2.0,
        'drone_types': [
            {'name': 'Fast', 'velocity': 2.5, 'capacity': 5.0, 'max_range': 30.0},
            {'name': 'Standard', 'velocity': 1.5, 'capacity': 10.0, 'max_range': 20.0},
            {'name': 'Heavy', 'velocity': 1.0, 'capacity': 20.0, 'max_range': 15.0},
        ],
        'd_safe': 5.0,
        'grid_resolution': 2.5,
        'truck_customer_ratio': 0.6,
        'drone_customer_ratio': 0.4,
        'x_range': (0, 1),
        'y_range': (0, 1),
        'z_min': 20,
        'z_max': 80,
        'demand_range': (1, 9),
    }
    data_gen = VDCDPDataGenerator(config)
    instance = data_gen.generate_instance()
    print("   ✅ 数据生成成功")
    print(f"      2D顾客: {len(instance['classification']['truck_indices'])}")
    print(f"      3D顾客: {len(instance['classification']['drone_indices'])}")
except Exception as e:
    print(f"   ❌ 数据生成失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()

# 3. 测试模型
print("3. 测试模型创建和前向传播...")
try:
    model_config = {
        'K': 3,
        'd_model': 128,
        'nhead': 8,
        'num_layers': 3,
        'dim_feedforward': 512,
        'gnn_num_layers': 3,
        'gnn_num_heads': 4,
        'demand_embed_dim': 16,
    }
    import torch
    device = torch.device("cpu")  # 使用CPU测试
    model = VDCDPAgent(model_config).to(device)
    print("   ✅ 模型创建成功")
    
    # 测试前向传播
    model.eval()
    with torch.no_grad():
        # 兼容 (scores, h_encoded) 或 (scores, h_encoded, value) 的返回形式
        model_outputs = model(instance)
        if isinstance(model_outputs, (list, tuple)) and len(model_outputs) == 3:
            scores, h_encoded, _ = model_outputs
        else:
            scores, h_encoded = model_outputs
    
    print(f"   ✅ 前向传播成功")
    print(f"      scores类型: {type(scores)}")
    if isinstance(scores, dict):
        print(f"      scores键: {list(scores.keys())}")
        if 'truck_scores' in scores:
            print(f"      truck_scores形状: {scores['truck_scores'].shape}")
        if 'drone_scores' in scores:
            print(f"      drone_scores数量: {len(scores['drone_scores'])}")
    else:
        print(f"      ⚠️  scores不是字典!")
        print(f"      scores内容: {scores}")
        
except Exception as e:
    print(f"   ❌ 模型测试失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()

# 4. 测试训练器
print("4. 测试训练器...")
try:
    trainer_config = {
        'K': 3,
        'learning_rate': 1e-4,
        'grad_clip': 1.0,
        'd_safe': 5.0,
        'grid_resolution': 2.5,
    }
    trainer = VDCDPTrainer(model, trainer_config, device)
    print("   ✅ 训练器创建成功")
    
    # 测试训练步骤
    loss, reward = trainer.train_step(instance)
    print(f"   ✅ 训练步骤成功")
    print(f"      损失: {loss:.4f}")
    print(f"      奖励: {reward:.4f}")
    
except Exception as e:
    print(f"   ❌ 训练器测试失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()
print("="*60)
print("✅ 所有测试通过！代码可以正常运行")
print("="*60)


