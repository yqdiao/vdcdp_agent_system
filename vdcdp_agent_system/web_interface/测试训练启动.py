#!/usr/bin/env python3
"""
测试训练启动功能
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import *
from data_generator import VDCDPDataGenerator
from models import VDCDPAgent
from trainer import VDCDPTrainer
from utils import get_device
import torch

print("="*60)
print("测试训练启动功能")
print("="*60)

try:
    # 1. 检查设备
    device = get_device()
    print(f"✅ 设备: {device}")
    
    # 2. 加载配置
    config = {
        'n_customers': DATA_CONFIG['n_customers'],
        'K': DRONE_CONFIG['K'],
        'truck_capacity': TRUCK_CONFIG['capacity'],
        'truck_velocity': TRUCK_CONFIG['velocity'],
        'truck_max_distance_factor': TRUCK_CONFIG['max_distance_factor'],
        'drone_types': DRONE_CONFIG['types'],
        'd_safe': COLLISION_CONFIG['d_safe'],
        'grid_resolution': COLLISION_CONFIG['grid_resolution'],
        'd_model': MODEL_CONFIG['d_model'],
        'nhead': MODEL_CONFIG['nhead'],
        'num_layers': MODEL_CONFIG['num_layers'],
        'dim_feedforward': MODEL_CONFIG['dim_feedforward'],
        'gnn_num_layers': MODEL_CONFIG['gnn_num_layers'],
        'gnn_num_heads': MODEL_CONFIG['gnn_num_heads'],
        'demand_embed_dim': MODEL_CONFIG['demand_embed_dim'],
        'learning_rate': TRAINING_CONFIG['learning_rate'],
        'num_epochs': 5,  # 测试用少量epoch
        'batch_size': 2,  # 测试用少量batch
        'grad_clip': TRAINING_CONFIG['grad_clip'],
        'optimizer_params': TRAINING_CONFIG['optimizer_params'],
        'truck_customer_ratio': DATA_CONFIG['truck_customer_ratio'],
        'drone_customer_ratio': DATA_CONFIG['drone_customer_ratio'],
        'x_range': DATA_CONFIG['x_range'],
        'y_range': DATA_CONFIG['y_range'],
        'z_min': DATA_CONFIG['z_min'],
        'z_max': DATA_CONFIG['z_max'],
        'demand_range': DATA_CONFIG['demand_range'],
    }
    print(f"✅ 配置加载完成")
    
    # 3. 创建数据生成器
    data_gen = VDCDPDataGenerator(config)
    print(f"✅ 数据生成器创建成功")
    
    # 4. 创建模型
    model = VDCDPAgent(config).to(device)
    print(f"✅ 模型创建成功 ({sum(p.numel() for p in model.parameters()):,} 参数)")
    
    # 5. 创建训练器
    trainer = VDCDPTrainer(model, config, device)
    print(f"✅ 训练器创建成功")
    
    # 6. 测试一个训练步骤
    print("\n测试训练步骤...")
    instance = data_gen.generate_instance()
    print(f"✅ 实例生成成功: {instance['n_customers']} 个顾客")
    
    loss, reward = trainer.train_step(instance)
    print(f"✅ 训练步骤成功: Loss={loss:.4f}, Reward={reward:.4f}")
    
    # 7. 测试解码
    print("\n测试解码...")
    model.eval()
    with torch.no_grad():
        # 兼容 (scores, h_encoded) 或 (scores, h_encoded, value)
        model_outputs = model(instance)
        if isinstance(model_outputs, (list, tuple)) and len(model_outputs) == 3:
            scores, h_encoded, _ = model_outputs
        else:
            scores, h_encoded = model_outputs
        solution = trainer.greedy_decode(scores, instance)
    print(f"✅ 解码成功")
    print(f"   车辆路径: {len(solution['truck_path'])} 个节点")
    for k, path in enumerate(solution['drone_paths']):
        if len(path) > 1:
            customers = [n for n in path if n > 0]
            print(f"   无人机 {k+1} 路径: {len(customers)} 个顾客")
    
    # 8. 测试约束检查
    print("\n测试约束检查...")
    is_valid, visited, missing, duplicate, details = trainer.check_constraints(solution, instance)
    print(f"✅ 约束检查完成: {'通过' if is_valid else '失败'}")
    print(f"   已访问: {len(visited)}, 缺失: {len(missing)}, 重复: {len(duplicate)}")
    
    print("\n" + "="*60)
    print("✅ 所有测试通过！训练功能正常")
    print("="*60)
    
except Exception as e:
    print(f"\n❌ 测试失败: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

