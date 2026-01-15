"""
工具函数 - Utilities
功能：可视化、设备检测等辅助功能
"""

import torch
import numpy as np
import os

# 在服务器/多线程环境中使用非GUI后端，避免 macOS 上 NSWindow 主线程限制
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D


def get_device():
    """自动检测可用设备"""
    if torch.backends.mps.is_available():
        return torch.device("mps")
    elif torch.cuda.is_available():
        return torch.device("cuda")
    else:
        return torch.device("cpu")


def calculate_delivery_details(solution, instance):
    """
    计算详细的配送信息
    
    Returns:
        delivery_details: 包含每个顾客的配送信息
    """
    depot = instance['depot']
    customers = instance['customers']
    demands = instance['demands']
    classification = instance['classification']
    
    all_coords = np.vstack([depot.reshape(1, -1), customers])
    all_coords_2d = all_coords[:, :2]
    all_coords_3d = all_coords
    
    truck_velocity = instance['truck_config']['velocity']
    drone_velocities = instance['drone_config']['velocities']
    drone_names = instance['drone_config']['names']
    
    delivery_details = {
        'truck_deliveries': [],
        'drone_deliveries': [],
        'total_time': 0.0,
        'total_distance': 0.0
    }
    
    # 车辆配送详情
    if 'truck_path' in solution and len(solution['truck_path']) > 1:
        truck_path = solution['truck_path']
        current_time = 0.0
        current_distance = 0.0
        
        for i in range(len(truck_path) - 1):
            from_node = truck_path[i]
            to_node = truck_path[i + 1]
            
            if from_node == 0 and to_node == 0:
                continue
            
            # 计算距离（2D）
            from_pos = all_coords_2d[from_node]
            to_pos = all_coords_2d[to_node]
            distance = np.linalg.norm(to_pos - from_pos)
            
            # 计算时间（假设速度单位是 km/h，距离单位是 km）
            # 这里简化处理，假设坐标范围是0-1，需要转换为实际距离
            # 假设1单位 = 10km
            actual_distance = distance * 10.0  # 转换为km
            travel_time = actual_distance / truck_velocity if truck_velocity > 0 else 0
            
            current_time += travel_time
            current_distance += actual_distance
            
            if to_node > 0:  # 是顾客节点
                customer_idx = to_node - 1
                delivery_details['truck_deliveries'].append({
                    'customer_id': customer_idx + 1,
                    'customer_node': to_node,
                    'coordinates': customers[customer_idx].tolist(),
                    'demand': float(demands[customer_idx]),
                    'arrival_time': current_time,
                    'distance_from_prev': actual_distance,
                    'cumulative_distance': current_distance,
                    'service_type': 'Truck (2D)'
                })
        
        delivery_details['total_time'] = max(delivery_details['total_time'], current_time)
        delivery_details['total_distance'] += current_distance
    
    # 无人机配送详情
    if 'drone_paths' in solution:
        for k, drone_path in enumerate(solution['drone_paths']):
            if len(drone_path) <= 1:
                continue
            
            drone_velocity = drone_velocities[k]
            drone_name = drone_names[k] if k < len(drone_names) else f'Drone {k+1}'
            current_time = 0.0
            current_distance = 0.0
            
            for i in range(len(drone_path) - 1):
                from_node = drone_path[i]
                to_node = drone_path[i + 1]
                
                if from_node == 0 and to_node == 0:
                    continue
                
                # 计算距离（3D）
                from_pos = all_coords_3d[from_node]
                to_pos = all_coords_3d[to_node]
                distance = np.linalg.norm(to_pos - from_pos)
                
                # 计算时间（假设坐标范围是0-1，需要转换为实际距离）
                # 假设1单位 = 10km，高度单位是米
                actual_distance_xy = np.linalg.norm(to_pos[:2] - from_pos[:2]) * 10.0  # km
                actual_distance_z = abs(to_pos[2] - from_pos[2]) / 1000.0  # km
                actual_distance = np.sqrt(actual_distance_xy**2 + actual_distance_z**2)
                
                travel_time = actual_distance / drone_velocity if drone_velocity > 0 else 0
                
                current_time += travel_time
                current_distance += actual_distance
                
                if to_node > 0:  # 是顾客节点
                    customer_idx = to_node - 1
                    delivery_details['drone_deliveries'].append({
                        'customer_id': customer_idx + 1,
                        'customer_node': to_node,
                        'coordinates': customers[customer_idx].tolist(),
                        'demand': float(demands[customer_idx]),
                        'arrival_time': current_time,
                        'distance_from_prev': actual_distance,
                        'cumulative_distance': current_distance,
                        'service_type': f'{drone_name} (3D)',
                        'drone_id': k + 1
                    })
            
            delivery_details['total_time'] = max(delivery_details['total_time'], current_time)
            delivery_details['total_distance'] += current_distance
    
    return delivery_details


def print_delivery_report(delivery_details, instance, save_path=None):
    """
    打印详细的配送报告
    """
    classification = instance['classification']
    customers = instance['customers']
    demands = instance['demands']
    
    lines = []
    lines.append("=" * 80)
    lines.append("📦 详细配送报告 - Delivery Report")
    lines.append("=" * 80)
    lines.append("")
    
    # 顾客分类
    lines.append("📊 顾客分类 (Customer Classification):")
    lines.append(f"  • 总顾客数: {len(customers)}")
    lines.append(f"  • 车辆服务顾客 (2D): {len(classification['truck_indices'])}")
    lines.append(f"  • 无人机服务顾客 (3D): {len(classification['drone_indices'])}")
    lines.append("")
    
    # 车辆配送
    lines.append("=" * 80)
    lines.append("🚚 车辆配送详情 (Truck Deliveries)")
    lines.append("=" * 80)
    if len(delivery_details['truck_deliveries']) > 0:
        lines.append(f"{'序号':<6} {'顾客ID':<8} {'坐标 (x,y,z)':<25} {'需求量(kg)':<12} {'到达时间(h)':<15} {'距离(km)':<12}")
        lines.append("-" * 80)
        for idx, delivery in enumerate(delivery_details['truck_deliveries'], 1):
            coords = delivery['coordinates']
            lines.append(
                f"{idx:<6} {delivery['customer_id']:<8} "
                f"({coords[0]:.3f},{coords[1]:.3f},{coords[2]:.1f}){'':<10} "
                f"{delivery['demand']:<12.2f} "
                f"{delivery['arrival_time']:<15.4f} "
                f"{delivery['cumulative_distance']:<12.4f}"
            )
        lines.append(f"\n车辆总配送时间: {max([d['arrival_time'] for d in delivery_details['truck_deliveries']], default=0):.4f} 小时")
        lines.append(f"车辆总配送距离: {sum([d['distance_from_prev'] for d in delivery_details['truck_deliveries']]):.4f} 公里")
    else:
        lines.append("  无车辆配送")
    lines.append("")
    
    # 无人机配送
    lines.append("=" * 80)
    lines.append("🚁 无人机配送详情 (Drone Deliveries)")
    lines.append("=" * 80)
    if len(delivery_details['drone_deliveries']) > 0:
        # 按无人机分组
        drones = {}
        for delivery in delivery_details['drone_deliveries']:
            drone_id = delivery.get('drone_id', 0)
            if drone_id not in drones:
                drones[drone_id] = []
            drones[drone_id].append(delivery)
        
        for drone_id in sorted(drones.keys()):
            drone_deliveries = drones[drone_id]
            service_type = drone_deliveries[0]['service_type']
            lines.append(f"\n{service_type}:")
            lines.append(f"{'序号':<6} {'顾客ID':<8} {'坐标 (x,y,z)':<25} {'需求量(kg)':<12} {'到达时间(h)':<15} {'距离(km)':<12}")
            lines.append("-" * 80)
            for idx, delivery in enumerate(drone_deliveries, 1):
                coords = delivery['coordinates']
                lines.append(
                    f"{idx:<6} {delivery['customer_id']:<8} "
                    f"({coords[0]:.3f},{coords[1]:.3f},{coords[2]:.1f}){'':<10} "
                    f"{delivery['demand']:<12.2f} "
                    f"{delivery['arrival_time']:<15.4f} "
                    f"{delivery['cumulative_distance']:<12.4f}"
                )
            lines.append(f"  该无人机总配送时间: {max([d['arrival_time'] for d in drone_deliveries], default=0):.4f} 小时")
            lines.append(f"  该无人机总配送距离: {sum([d['distance_from_prev'] for d in drone_deliveries]):.4f} 公里")
    else:
        lines.append("  无无人机配送")
    lines.append("")
    
    # 总结
    lines.append("=" * 80)
    lines.append("📈 配送总结 (Summary)")
    lines.append("=" * 80)
    lines.append(f"总配送时间: {delivery_details['total_time']:.4f} 小时")
    lines.append(f"总配送距离: {delivery_details['total_distance']:.4f} 公里")
    lines.append(f"车辆配送顾客数: {len(delivery_details['truck_deliveries'])}")
    lines.append(f"无人机配送顾客数: {len(delivery_details['drone_deliveries'])}")
    lines.append(f"总配送顾客数: {len(delivery_details['truck_deliveries']) + len(delivery_details['drone_deliveries'])}")
    lines.append("=" * 80)
    
    report_text = "\n".join(lines)
    
    # 打印到控制台
    print(report_text)
    
    # 保存到文件
    if save_path:
        os.makedirs(os.path.dirname(save_path) if os.path.dirname(save_path) else '.', exist_ok=True)
        with open(save_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"\n✅ 详细报告已保存: {save_path}")
    
    return report_text


def visualize_solution(instance, solution, save_path=None):
    """
    可视化三维配送方案
    车辆路径在2D平面，无人机路径在3D空间
    """
    fig = plt.figure(figsize=(18, 12))
    ax = fig.add_subplot(111, projection='3d')
    
    depot = instance['depot']
    customers = instance['customers']
    demands = instance['demands']
    classification = instance['classification']
    
    # 分离2D和3D顾客
    truck_customers = customers[classification['truck_indices']]
    drone_customers = customers[classification['drone_indices']]
    truck_demands = classification['truck_demands']
    drone_demands = classification['drone_demands']
    
    # 绘制depot
    ax.scatter(depot[0], depot[1], depot[2],
               c='red', s=300, marker='s', label='Depot', edgecolors='black', linewidths=3)
    
    # 绘制2D顾客（车辆服务，在地面上）
    if len(truck_customers) > 0:
        ax.scatter(
            truck_customers[:, 0], truck_customers[:, 1], truck_customers[:, 2],
            c=truck_demands, s=150, cmap='Blues', alpha=0.8,
            label='Truck Customers (2D)', edgecolors='blue', linewidths=2,
            marker='o'
        )
    
    # 绘制3D顾客（无人机服务，在空中）
    if len(drone_customers) > 0:
        scatter = ax.scatter(
            drone_customers[:, 0], drone_customers[:, 1], drone_customers[:, 2],
            c=drone_demands, s=180, cmap='Reds', alpha=0.8,
            label='Drone Customers (3D)', edgecolors='red', linewidths=2,
            marker='^'
        )
        plt.colorbar(scatter, ax=ax, label='Demand (kg)', pad=0.1)
    
    # 绘制车辆路径（2D，在XY平面）
    if 'truck_path' in solution and len(solution['truck_path']) > 1:
        path = solution['truck_path']
        coords_2d = solution['coords_2d']
        path_coords = coords_2d[path]
        # 添加z=0确保路径在地面
        path_coords_3d = np.zeros((len(path_coords), 3))
        path_coords_3d[:, :2] = path_coords
        ax.plot(
            path_coords_3d[:, 0], path_coords_3d[:, 1], path_coords_3d[:, 2],
            'g-', linewidth=4, label='Truck Path (2D)', alpha=0.9, zorder=1
        )
        # 标记路径节点
        for i, node in enumerate(path):
            if node > 0:
                ax.scatter(
                    path_coords_3d[i, 0], path_coords_3d[i, 1], path_coords_3d[i, 2],
                    c='green', s=100, marker='o', edgecolors='black', linewidths=1.5, zorder=2
                )
                # 添加节点编号
                ax.text(path_coords_3d[i, 0], path_coords_3d[i, 1], path_coords_3d[i, 2] + 2,
                       f'T{node}', fontsize=8, color='green', weight='bold')
    
    # 绘制无人机路径（3D）- 增强可见性，确保所有无人机都显示
    if 'drone_paths' in solution:
        # 使用更明显的颜色和标记
        colors = ['#FF6B35', '#4ECDC4', '#95E1D3']  # 橙色、青色、浅青色
        markers = ['*', '^', 'D']  # 星号、三角形、菱形
        drone_names = instance.get('drone_config', {}).get('names', [f'Drone {i+1}' for i in range(3)])
        
        total_drone_customers = 0
        active_drones = 0
        
        for k, drone_path in enumerate(solution['drone_paths']):
            # 检查路径是否有效（至少有一个顾客）
            drone_customers = [n for n in drone_path if n > 0]
            
            if len(drone_customers) > 0:  # 有顾客的无人机才绘制
                active_drones += 1
                coords_3d = solution['coords_3d']
                
                # 过滤掉重复的depot节点（连续的0）
                filtered_path = []
                for i, node in enumerate(drone_path):
                    if i == 0 or node != drone_path[i-1]:
                        filtered_path.append(node)
                
                if len(filtered_path) > 1:
                    path_coords = coords_3d[filtered_path]
                    total_drone_customers += len(drone_customers)
                    
                    # 获取无人机名称
                    drone_name = drone_names[k] if k < len(drone_names) else f'Drone {k+1}'
                    
                    # 绘制路径线（更粗、更明显，使用不同线型）
                    line_styles = ['--', '-.', ':']
                    ax.plot(
                        path_coords[:, 0], path_coords[:, 1], path_coords[:, 2],
                        line_styles[k % len(line_styles)], linewidth=5, 
                        label=f'{drone_name} ({len(drone_customers)} customers)',
                        color=colors[k % len(colors)], alpha=0.95, zorder=2
                    )
                    
                    # 标记无人机访问的顾客（更大、更明显，使用不同标记）
                    for idx, node in enumerate(drone_customers):
                        ax.scatter(
                            coords_3d[node, 0], coords_3d[node, 1], coords_3d[node, 2],
                            c=colors[k % len(colors)], s=350, marker=markers[k % len(markers)], 
                            edgecolors='black', linewidths=2.5, alpha=1.0, zorder=4
                        )
                        # 添加节点编号和顺序
                        ax.text(coords_3d[node, 0], coords_3d[node, 1], coords_3d[node, 2] + 8,
                               f'D{k+1}-{idx+1}\n({node})', fontsize=10, color=colors[k % len(colors)], 
                               weight='bold', ha='center',
                               bbox=dict(boxstyle='round,pad=0.4', 
                               facecolor='white', alpha=0.85, 
                               edgecolor=colors[k % len(colors)], linewidth=2))
            
            elif len(drone_path) > 1:  # 即使没有顾客，也显示路径（如果路径存在）
                coords_3d = solution['coords_3d']
                filtered_path = [n for n in drone_path if n != drone_path[0] or n == 0]
                if len(filtered_path) > 1:
                    path_coords = coords_3d[filtered_path]
                    drone_name = drone_names[k] if k < len(drone_names) else f'Drone {k+1}'
                    ax.plot(
                        path_coords[:, 0], path_coords[:, 1], path_coords[:, 2],
                        ':', linewidth=2, 
                        label=f'{drone_name} (0 customers)',
                        color=colors[k % len(colors)], alpha=0.5, zorder=1
                    )
        
        # 显示活跃无人机数量
        if active_drones > 0:
            ax.text2D(0.02, 0.98, f'Active Drones: {active_drones}/{len(solution["drone_paths"])}', 
                     transform=ax.transAxes, fontsize=12, weight='bold',
                     bbox=dict(boxstyle='round', facecolor='yellow', alpha=0.7))
        
        # 检查是否有未访问的3D顾客
        visited_3d = set()
        for drone_path in solution['drone_paths']:
            visited_3d.update([n for n in drone_path if n > 0])
        missing_3d = set(classification['drone_indices']) - set([idx - 1 for idx in visited_3d if idx > 0])
        if len(missing_3d) > 0:
            missing_3d_coords = customers[list(missing_3d)]
            ax.scatter(
                missing_3d_coords[:, 0], missing_3d_coords[:, 1], missing_3d_coords[:, 2],
                c='red', s=300, marker='X', 
                edgecolors='black', linewidths=3, alpha=1.0, zorder=5,
                label=f'Unvisited 3D Customers ({len(missing_3d)})'
            )
    
    ax.set_xlabel('X (km)', fontsize=14, fontweight='bold')
    ax.set_ylabel('Y (km)', fontsize=14, fontweight='bold')
    ax.set_zlabel('Z (m)', fontsize=14, fontweight='bold')
    ax.set_title('Vehicle-Drone 3D Collaborative Delivery\n(2D Customers: Truck, 3D Customers: Drones)', 
                 fontsize=16, fontweight='bold', pad=20)
    
    # 优化图例位置：智能布局，避免遮挡3D图形
    # 先创建图例以获取图例项数量
    handles, labels = ax.get_legend_handles_labels()
    num_items = len(handles)
    
    # 根据图例项数量决定布局
    if num_items <= 4:
        # 图例项少：放在右上角，单列
        legend_loc = 'upper right'
        ncol = 1
        bbox_anchor = (1.0, 1.0)
    elif num_items <= 8:
        # 图例项中等：放在右上角，2列
        legend_loc = 'upper right'
        ncol = 2
        bbox_anchor = (1.0, 1.0)
    else:
        # 图例项多：放在图外右侧，2列
        legend_loc = 'upper left'
        ncol = 2
        bbox_anchor = (1.15, 1.0)  # 放在图外
    
    # 创建图例对象，精细控制样式
    legend = ax.legend(
        handles=handles,
        labels=labels,
        loc=legend_loc,
        bbox_to_anchor=bbox_anchor,
        fontsize=9,                 # 字体大小
        framealpha=0.95,            # 背景不透明度
        fancybox=True,              # 圆角边框
        shadow=True,                # 阴影效果
        ncol=ncol,                  # 列数（根据图例项数量自动调整）
        columnspacing=0.8,          # 列间距
        labelspacing=0.4,           # 行间距
        handlelength=1.8,           # 图例标记长度
        handletextpad=0.6,          # 标记与文字间距
        borderpad=0.4,              # 边框内边距
        frameon=True                # 显示边框
    )
    
    # 调整图例框的样式
    if legend:
        legend_frame = legend.get_frame()
        legend_frame.set_facecolor('white')
        legend_frame.set_edgecolor('black')
        legend_frame.set_linewidth(1.5)
        legend_frame.set_boxstyle('round,pad=0.5')
    
    ax.grid(True, alpha=0.3)
    
    # 设置视角
    ax.view_init(elev=25, azim=45)
    
    # 如果图例在图外，需要调整布局以确保图例不被裁剪
    if num_items > 8:
        # 图例在图外，使用更宽松的布局
        plt.tight_layout(rect=[0, 0, 0.85, 1])  # 左侧留出空间给图例
    else:
        # 图例在图中，正常布局
        plt.tight_layout()
    
    if save_path:
        os.makedirs(os.path.dirname(save_path) if os.path.dirname(save_path) else '.', exist_ok=True)
        # 使用 bbox_inches='tight' 确保图例（包括图外的）都被保存
        plt.savefig(save_path, dpi=300, bbox_inches='tight', pad_inches=0.2)
        print(f"✅ Image saved: {save_path}")
    else:
        plt.show()
    plt.close()


def plot_training_history(trainer, save_path=None):
    """绘制训练历史"""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    
    # 损失曲线
    if trainer.history['loss']:
        axes[0].plot(trainer.history['loss'], 'b-', linewidth=2)
        axes[0].set_xlabel('Epoch', fontsize=12)
        axes[0].set_ylabel('Loss', fontsize=12)
        axes[0].set_title('Training Loss', fontsize=14, fontweight='bold')
        axes[0].grid(True, alpha=0.3)
    
    # 总时间曲线
    if trainer.history['total_time']:
        axes[1].plot(trainer.history['total_time'], 'r-', linewidth=2)
        axes[1].set_xlabel('Epoch', fontsize=12)
        axes[1].set_ylabel('Total Distance', fontsize=12)
        axes[1].set_title('Total Delivery Distance', fontsize=14, fontweight='bold')
        axes[1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    if save_path:
        os.makedirs(os.path.dirname(save_path) if os.path.dirname(save_path) else '.', exist_ok=True)
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"✅ Training curves saved: {save_path}")
    else:
        plt.show()
    plt.close()
