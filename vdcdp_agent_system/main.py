"""
主程序 - Main
功能：整合所有模块，运行完整的训练和测试流程
"""

import torch
import numpy as np
import os
import sys

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import *
from data_generator import VDCDPDataGenerator
from models import VDCDPAgent
from trainer import VDCDPTrainer
from utils import get_device, visualize_solution, plot_training_history, calculate_delivery_details, print_delivery_report


def load_config():
    """加载配置"""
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
        'num_epochs': TRAINING_CONFIG['num_epochs'],
        'batch_size': TRAINING_CONFIG['batch_size'],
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
    return config


def main():
    """主函数"""
    print("\n" + "="*80)
    print("车辆-异质无人机三维协同配送与避障 AI Agent System")
    print("Vehicle-Drone 3D Collaborative Delivery with 2D/3D Customer Classification")
    print("="*80)
    
    # 设备
    device = get_device()
    print(f"\n✅ Device: {device}")
    
    # 加载配置
    config = load_config()
    
    # 创建输出文件夹
    output_dir = OUTPUT_CONFIG['output_dir']
    os.makedirs(output_dir, exist_ok=True)
    print(f"📁 Output directory: {output_dir}/")
    
    # 数据生成器
    data_gen = VDCDPDataGenerator(config)
    
    # 显示配置信息
    print("\n" + "="*80)
    print("📊 System Configuration")
    print("="*80)
    print(f"Total Customers: {config['n_customers']}")
    print(f"  • Truck Customers (2D): ~{int(config['n_customers'] * config['truck_customer_ratio'])}")
    print(f"  • Drone Customers (3D): ~{int(config['n_customers'] * config['drone_customer_ratio'])}")
    print(f"\nDrones: {config['K']} heterogeneous drones")
    for k in range(config['K']):
        dt = config['drone_types'][k]
        print(f"  • Drone {k+1} - {dt['name']}:")
        print(f"    - Velocity: {dt['velocity']:.1f}")
        print(f"    - Capacity: {dt['capacity']:.1f} kg")
        print(f"    - Max Range: {dt['max_range']:.1f} km")
    print(f"\nTruck:")
    print(f"  • Velocity: {config['truck_velocity']:.1f}")
    print(f"  • Capacity: {config['truck_capacity']:.1f} kg")
    print(f"\nCollision Avoidance:")
    print(f"  • Safe Distance: {config['d_safe']:.1f} m")
    print(f"  • Grid Resolution: {config['grid_resolution']:.1f} m")
    
    # 模型
    model = VDCDPAgent(config).to(device)
    print("\n" + "="*80)
    print("✅ Model Created")
    print("="*80)
    print(f"Parameters: {sum(p.numel() for p in model.parameters()):,}")
    
    # 训练器
    trainer = VDCDPTrainer(model, config, device)
    
    # 训练循环
    print("\n" + "="*80)
    print(f"Training ({config['num_epochs']} epochs)...")
    print("="*80)
    
    for epoch in range(config['num_epochs']):
        epoch_losses = []
        epoch_rewards = []
        
        # 生成一批数据
        for batch_idx in range(config['batch_size']):
            instance = data_gen.generate_instance()
            loss, reward = trainer.train_step(instance)
            epoch_losses.append(loss)
            epoch_rewards.append(reward)
        
        avg_loss = np.mean(epoch_losses)
        avg_reward = np.mean(epoch_rewards)
        
        trainer.history['loss'].append(avg_loss)
        trainer.history['total_time'].append(-avg_reward)
        
        if (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/{config['num_epochs']}: "
                  f"Loss={avg_loss:.4f}, Reward={avg_reward:.4f}")
    
    print("\n✅ Training Complete!")
    
    # 测试实例
    print("\n" + "="*80)
    print("Testing Instance...")
    print("="*80)
    
    test_instance = data_gen.generate_instance()
    model.eval()
    with torch.no_grad():
        # 兼容返回 (scores, h_encoded) 或 (scores, h_encoded, value)
        model_outputs = model(test_instance)
        if isinstance(model_outputs, (list, tuple)) and len(model_outputs) == 3:
            scores, h_encoded, _ = model_outputs
        else:
            scores, h_encoded = model_outputs
        solution = trainer.greedy_decode(scores, test_instance)
    
    # 显示分类结果
    classification = test_instance['classification']
    print(f"\n✅ Customer Classification:")
    print(f"  • Truck Customers (2D): {len(classification['truck_indices'])}")
    print(f"  • Drone Customers (3D): {len(classification['drone_indices'])}")
    print(f"\n✅ Solution Generated:")
    print(f"  • Truck Path Length: {len(solution['truck_path'])} nodes")
    print(f"  • Truck Customers Visited: {len(solution['truck_path']) - 2}")
    print(f"  • Truck Path: {solution['truck_path']}")
    
    # 显示所有3D顾客的分配
    all_drone_customers_visited = set()
    for k in range(config['K']):
        if len(solution['drone_paths'][k]) > 0:
            drone_customers = [n for n in solution['drone_paths'][k] if n > 0]
            all_drone_customers_visited.update(drone_customers)
            print(f"  • Drone {k+1} Path: {len(solution['drone_paths'][k])} nodes ({len(drone_customers)} customers)")
            print(f"    Customers: {drone_customers}")
            print(f"    Full Path: {solution['drone_paths'][k]}")
    
    # 验证所有3D顾客是否都被访问
    drone_indices = set([idx + 1 for idx in classification['drone_indices']])
    missing_3d = drone_indices - all_drone_customers_visited
    if len(missing_3d) > 0:
        print(f"\n⚠️  WARNING: {len(missing_3d)} 3D customers not visited: {sorted(missing_3d)}")
    else:
        print(f"\n✅ All {len(drone_indices)} 3D customers visited by drones!")
    
    # 约束检查
    print("\n" + "="*80)
    print("🔍 Constraint Validation")
    print("="*80)
    is_valid, visited_customers, missing_customers, duplicate_customers, constraint_details = trainer.check_constraints(solution, test_instance)
    
    print(f"\n✅ Constraint Status: {'PASSED ✓' if is_valid else 'FAILED ✗'}")
    print(f"  • Total Customers: {test_instance['n_customers']}")
    print(f"  • Visited Customers: {len(visited_customers)}")
    print(f"  • Missing Customers: {len(missing_customers)}")
    if len(missing_customers) > 0:
        print(f"    ⚠️  Missing: {missing_customers[:10]}{'...' if len(missing_customers) > 10 else ''}")
    print(f"  • Duplicate Visits: {len(duplicate_customers)}")
    if len(duplicate_customers) > 0:
        print(f"    ⚠️  Duplicates: {duplicate_customers[:10]}{'...' if len(duplicate_customers) > 10 else ''}")
    
    # 显示2D/3D顾客访问详情
    print(f"\n📊 Customer Visit Details:")
    print(f"  • Truck Customers (2D): {constraint_details['truck_visited']}/{constraint_details['truck_total']} visited")
    if len(constraint_details['missing_truck']) > 0:
        print(f"    ⚠️  Missing 2D: {constraint_details['missing_truck']}")
    print(f"  • Drone Customers (3D): {constraint_details['drone_visited']}/{constraint_details['drone_total']} visited")
    if len(constraint_details['missing_drone']) > 0:
        print(f"    ⚠️  Missing 3D: {constraint_details['missing_drone']}")
    
    if not is_valid:
        print("\n⚠️  WARNING: Solution violates constraints!")
        print("   Some customers are not visited or visited multiple times.")
    else:
        print("\n✅ All customers visited exactly once!")
    
    # 计算详细配送信息
    print("\n" + "="*80)
    print("📦 Calculating Delivery Details...")
    print("="*80)
    
    delivery_details = calculate_delivery_details(solution, test_instance)
    
    # 打印详细配送报告
    print_delivery_report(
        delivery_details,
        test_instance,
        save_path=os.path.join(output_dir, 'delivery_report.txt')
    )
    
    # 可视化
    print("\n" + "="*80)
    print("Visualizing Results...")
    print("="*80)
    
    visualize_solution(
        test_instance,
        solution,
        save_path=os.path.join(output_dir, 'vdcdp_solution_3d.png')
    )
    
    plot_training_history(
        trainer,
        save_path=os.path.join(output_dir, 'vdcdp_training_curves.png')
    )
    
    print("\n" + "="*80)
    print("Demo Complete! 🎉")
    print("="*80)
    print(f"\n📁 All outputs saved to: {output_dir}/")
    print("  - vdcdp_solution_3d.png: 3D visualization")
    print("  - vdcdp_training_curves.png: Training curves")
    print("  - delivery_report.txt: Detailed delivery report")
    print("\n💡 Key Features:")
    print("  ✅ Automatic 2D/3D customer classification")
    print("  ✅ Truck serves 2D customers (ground level)")
    print("  ✅ Drones serve 3D customers (airborne)")
    print("  ✅ Collision detection for drones only")
    print("  ✅ Heterogeneous drone fleet")
    print("="*80)


if __name__ == '__main__':
    main()

