"""
训练器 - Trainer
功能：REINFORCE训练循环，支持2D/3D混合顾客的配送方案生成
"""

import torch
import torch.nn.functional as F
import numpy as np
from collision_checker import CollisionChecker3D
import sys
import os


class VDCDPTrainer:
    """训练器"""
    
    def __init__(self, model, config, device):
        self.model = model
        self.config = config
        self.device = device
        self.optimizer = torch.optim.Adam(
            model.parameters(),
            lr=config['learning_rate'],
            **config.get('optimizer_params', {})
        )
        self.collision_checker = CollisionChecker3D(
            d_safe=config['d_safe'],
            grid_resolution=config['grid_resolution']
        )
        
        # REINFORCE 收敛性增强相关参数
        # 移动平均 baseline，用于降低方差：advantage = reward - baseline
        self.reward_baseline = None
        # baseline 衰减系数（越接近1更新越慢）
        self.baseline_momentum = config.get('baseline_momentum', 0.9)
        # 熵正则系数，鼓励探索，防止过早收敛到差的策略
        self.entropy_coef = config.get('entropy_coef', 1e-3)
        # 最近一次训练步的价值估计，供外部（如Web端）记录
        self.last_value = None
        
        # 训练历史
        self.history = {
            'loss': [],
            'total_time': [],
            'constraint_violations': []
        }
    
    def calculate_truck_arrival_times(self, truck_path, all_coords_2d, truck_velocity):
        """
        计算车辆到达每个节点的时间
        
        Args:
            truck_path: 车辆路径 [node1, node2, ...]
            all_coords_2d: 所有节点的2D坐标
            truck_velocity: 车辆速度
        
        Returns:
            arrival_times: {node: time} 每个节点的到达时间
        """
        arrival_times = {}
        current_time = 0.0
        
        for i in range(len(truck_path)):
            node = truck_path[i]
            arrival_times[node] = current_time
            
            # 计算到下一个节点的时间
            if i < len(truck_path) - 1:
                next_node = truck_path[i + 1]
                pos1 = all_coords_2d[node]
                pos2 = all_coords_2d[next_node]
                distance = np.linalg.norm(pos2 - pos1)
                # 假设坐标单位是km，速度单位是km/h
                travel_time = distance / truck_velocity if truck_velocity > 0 else 0
                current_time += travel_time
        
        return arrival_times
    
    def calculate_drone_completion_time(self, drone_path, all_coords_3d, drone_velocity, launch_node):
        """
        计算无人机完成配送的时间（从发射点开始）
        
        Args:
            drone_path: 无人机路径 [launch_node, customer1, customer2, ..., recovery_node]
            all_coords_3d: 所有节点的3D坐标
            drone_velocity: 无人机速度
            launch_node: 发射点节点
        
        Returns:
            completion_time: 无人机完成配送的时间（从发射点开始）
        """
        if len(drone_path) <= 1:
            return 0.0
        
        total_time = 0.0
        last_pos = all_coords_3d[launch_node] if launch_node > 0 else all_coords_3d[0]
        
        # 计算从发射点到所有顾客再到收集点的总时间
        for i in range(1, len(drone_path)):
            node = drone_path[i]
            pos = all_coords_3d[node] if node > 0 else all_coords_3d[0]
            distance = np.linalg.norm(pos - last_pos)
            # 假设坐标单位是km，速度单位是km/h
            travel_time = distance / drone_velocity if drone_velocity > 0 else 0
            total_time += travel_time
            last_pos = pos
        
        return total_time
    
    def check_constraints(self, solution, instance):
        """
        检查约束：确保所有顾客都被访问且只访问一次
        
        Returns:
            is_valid: bool, 是否满足约束
            visited_customers: set, 已访问的顾客节点索引（不包括depot）
            missing_customers: list, 未访问的顾客索引
            duplicate_customers: list, 重复访问的顾客索引
        """
        classification = instance['classification']
        n_customers = instance['n_customers']
        
        # 收集所有已访问的顾客（不包括depot=0）
        visited_customers = set()
        duplicate_customers = []
        
        # 检查车辆路径
        truck_visited = set()
        if 'truck_path' in solution:
            truck_path = solution['truck_path']
            for node in truck_path[1:-1]:  # 排除起点和终点的depot
                if node > 0:  # 不是depot
                    if node in visited_customers:
                        duplicate_customers.append(node)
                    visited_customers.add(node)
                    truck_visited.add(node)
        
        # 检查无人机路径
        drone_visited = set()
        if 'drone_paths' in solution:
            for k, drone_path in enumerate(solution['drone_paths']):
                for node in drone_path[1:-1]:  # 排除起点和终点的depot
                    if node > 0:  # 不是depot
                        if node in visited_customers:
                            duplicate_customers.append(node)
                        visited_customers.add(node)
                        drone_visited.add(node)
        
        # 检查所有顾客是否都被访问
        all_customer_indices = set(range(1, n_customers + 1))  # 顾客节点索引从1开始
        missing_customers = list(all_customer_indices - visited_customers)
        
        # 检查2D和3D顾客的访问情况
        truck_indices = set([idx + 1 for idx in classification['truck_indices']])
        drone_indices = set([idx + 1 for idx in classification['drone_indices']])
        
        missing_truck = list(truck_indices - truck_visited)
        missing_drone = list(drone_indices - drone_visited)
        
        is_valid = len(missing_customers) == 0 and len(duplicate_customers) == 0
        
        # 添加详细信息到返回结果（用于调试）
        constraint_details = {
            'truck_visited': len(truck_visited),
            'truck_total': len(truck_indices),
            'missing_truck': missing_truck,
            'drone_visited': len(drone_visited),
            'drone_total': len(drone_indices),
            'missing_drone': missing_drone,
        }
        
        return is_valid, visited_customers, missing_customers, duplicate_customers, constraint_details
    
    def compute_reward(self, solution, instance):
        """
        计算奖励（负的总距离 + 约束惩罚）
        惩罚未访问的顾客和重复访问的顾客
        """
        total_dist = 0.0
        
        # 车辆路径（2D距离）
        if 'truck_path' in solution and len(solution['truck_path']) > 1:
            path = solution['truck_path']
            coords_2d = solution['coords_2d']
            for i in range(len(path) - 1):
                p1 = coords_2d[path[i]]
                p2 = coords_2d[path[i+1]]
                total_dist += np.linalg.norm(p2 - p1)
        
        # 无人机路径（3D距离）
        if 'drone_paths' in solution:
            for drone_path in solution['drone_paths']:
                if len(drone_path) > 1:
                    coords_3d = solution['coords_3d']
                    for i in range(len(drone_path) - 1):
                        p1 = coords_3d[drone_path[i]]
                        p2 = coords_3d[drone_path[i+1]]
                        total_dist += np.linalg.norm(p2 - p1)
        
        # 约束惩罚
        is_valid, visited_customers, missing_customers, duplicate_customers, constraint_details = self.check_constraints(solution, instance)
        
        # 惩罚未访问的顾客（每个未访问的顾客惩罚1000距离单位）
        penalty = len(missing_customers) * 1000.0
        
        # 惩罚重复访问的顾客（每个重复访问的顾客惩罚500距离单位）
        penalty += len(duplicate_customers) * 500.0
        
        reward = -(total_dist + penalty)
        
        return torch.tensor(reward, dtype=torch.float32, device=self.device)
    
    def train_step(self, instance):
        """训练一步"""
        self.model.train()
        self.optimizer.zero_grad()
        
        # 前向传播（兼容返回 (scores, h_encoded) 或 (scores, h_encoded, value)）
        try:
            model_outputs = self.model(instance)
            if isinstance(model_outputs, (list, tuple)) and len(model_outputs) == 3:
                scores, h_encoded, value_pred = model_outputs
            else:
                scores, h_encoded = model_outputs
                value_pred = None
        except Exception as e:
            print(f"❌ 模型前向传播失败: {e}")
            import traceback
            traceback.print_exc()
            return 0.0, torch.tensor(0.0, device=self.device)
        
        # 检查scores格式
        if not isinstance(scores, dict):
            print(f"❌ 错误: scores不是字典类型，实际类型: {type(scores)}")
            if hasattr(scores, 'keys'):
                print(f"   尝试转换...")
                # 如果scores有keys方法，可能是其他类型的字典
                scores = dict(scores) if hasattr(scores, 'items') else {'truck_scores': scores, 'drone_scores': [scores] * self.config['K']}
            else:
                print(f"   scores内容: {scores}")
                return 0.0, torch.tensor(0.0, device=self.device)
        
        if 'truck_scores' not in scores:
            print(f"❌ 错误: scores缺少'truck_scores'键")
            print(f"   scores的键: {list(scores.keys()) if isinstance(scores, dict) else 'N/A'}")
            # 尝试创建默认scores
            if hasattr(h_encoded, 'shape'):
                n_nodes = h_encoded.shape[0]
                scores = {
                    'truck_scores': torch.zeros(n_nodes, device=h_encoded.device),
                    'drone_scores': [torch.zeros(n_nodes, device=h_encoded.device) for _ in range(self.config['K'])]
                }
            else:
                return 0.0, torch.tensor(0.0, device=self.device)
        
        if 'drone_scores' not in scores:
            print(f"⚠️  警告: scores缺少'drone_scores'键，使用默认值")
            if hasattr(h_encoded, 'shape'):
                n_nodes = h_encoded.shape[0]
                scores['drone_scores'] = [torch.zeros(n_nodes, device=h_encoded.device) for _ in range(self.config['K'])]
        
        # 计算概率分布
        try:
            truck_log_probs = F.log_softmax(scores['truck_scores'], dim=0)
            drone_log_probs_list = [
                F.log_softmax(scores['drone_scores'][k], dim=0)
                for k in range(self.config['K'])
            ]
        except Exception as e:
            print(f"❌ 计算概率分布失败: {e}")
            print(f"   truck_scores类型: {type(scores.get('truck_scores'))}")
            print(f"   truck_scores形状: {scores.get('truck_scores').shape if hasattr(scores.get('truck_scores'), 'shape') else 'N/A'}")
            return 0.0, torch.tensor(0.0, device=self.device)
        
        # 使用贪婪解码生成当前策略下的解，并计算奖励
        # 注意：这里的解是确定性的，但我们仍然使用其对应的 log_prob 进行 REINFORCE / Actor-Critic 更新
        with torch.no_grad():
            solution = self.greedy_decode(scores, instance)
            reward = self.compute_reward(solution, instance)  # 标量 tensor，requires_grad=False
        
        # ====== Advantage（带 baseline）计算 ======
        # 优先使用 Critic 预测的 value 作为 baseline；若未提供，则退回到移动平均 baseline
        if value_pred is not None:
            # Actor-Critic：baseline = V(s)，advantage = R - V(s)
            baseline_tensor = value_pred.detach()
            advantage = reward - baseline_tensor
        else:
            # 退回到移动平均 baseline
            reward_scalar = reward.item()
            if self.reward_baseline is None:
                self.reward_baseline = reward_scalar
            else:
                beta = self.baseline_momentum
                self.reward_baseline = beta * self.reward_baseline + (1.0 - beta) * reward_scalar
            baseline_tensor = torch.tensor(self.reward_baseline, dtype=reward.dtype, device=self.device)
            advantage = reward - baseline_tensor
        
        # 简单的尺度归一化，避免数值过大/过小
        adv_denom = torch.clamp(advantage.abs().detach(), min=1.0)
        normalized_advantage = advantage / adv_denom
        
        # ====== REINFORCE / Actor-Critic 损失（带 advantage） ======
        loss = torch.tensor(0.0, device=self.device)
        
        # 车辆损失
        if 'truck_path' in solution and len(solution['truck_path']) > 2:
            selected_truck_nodes = torch.tensor(
                solution['truck_path'][1:-1],  # 排除起点和终点
                dtype=torch.long,
                device=self.device
            )
            if len(selected_truck_nodes) > 0:
                selected_log_probs = truck_log_probs[selected_truck_nodes]
                # REINFORCE: - E[log π(a|s) * A]
                loss += -(selected_log_probs.mean() * normalized_advantage)
        
        # 无人机损失
        for k in range(self.config['K']):
            if f'drone_{k}_path' in solution:
                drone_path = solution[f'drone_{k}_path']
                if len(drone_path) > 1:
                    selected_drone_nodes = torch.tensor(
                        drone_path[1:-1],
                        dtype=torch.long,
                        device=self.device
                    )
                    if len(selected_drone_nodes) > 0:
                        selected_log_probs = drone_log_probs_list[k][selected_drone_nodes]
                        loss += -(selected_log_probs.mean() * normalized_advantage)
        
        # ====== 值函数损失（Critic）：最小化 (V(s) - R)^2 ======
        if value_pred is not None:
            value_loss = F.mse_loss(value_pred, reward)
            # 一般会用一个较小的权重，这里采用 0.5 作为缺省，可根据需要在 config 中暴露
            critic_coef = self.config.get('critic_coef', 0.5)
            loss = loss + critic_coef * value_loss
        
        # ====== 熵正则（鼓励探索） ======
        try:
            # 车辆策略熵
            truck_probs = truck_log_probs.exp()
            truck_entropy = -(truck_log_probs * truck_probs).sum()
            
            # 无人机策略熵（对每架无人机求和）
            drone_entropy = torch.tensor(0.0, device=self.device)
            for k in range(self.config['K']):
                log_p_k = drone_log_probs_list[k]
                p_k = log_p_k.exp()
                drone_entropy = drone_entropy + (-(log_p_k * p_k).sum())
            
            total_entropy = truck_entropy + drone_entropy
            # 最大化熵 ⇔ 在损失中减去熵项
            loss = loss - self.entropy_coef * total_entropy
        except Exception as e:
            print(f"⚠️  熵计算失败，跳过熵正则: {e}")
        
        # 将当前价值估计保存在 trainer 上，方便外部访问（例如 Web 端记录曲线）
        try:
            if value_pred is not None:
                self.last_value = float(value_pred.detach().item())
            else:
                self.last_value = float(reward.item())
        except Exception:
            self.last_value = None
        
        # 反向传播
        loss.backward()
        torch.nn.utils.clip_grad_norm_(self.model.parameters(), self.config['grad_clip'])
        self.optimizer.step()
        
        return loss.item(), reward.item()
    
    def greedy_decode(self, scores, instance):
        """
        贪婪解码（区分2D/3D顾客）
        确保所有顾客都被访问且只访问一次
        """
        classification = instance['classification']
        depot = instance['depot']
        customers = instance['customers']
        demands = instance['demands']
        
        # 获取分数（添加错误处理）
        if not isinstance(scores, dict):
            print("⚠️  警告: scores格式不正确，返回空解")
            return {
                'truck_path': [0, 0],
                'drone_paths': [[] for _ in range(self.config['K'])],
                'coords_2d': np.vstack([depot.reshape(1, -1), customers])[:, :2],
                'coords_3d': np.vstack([depot.reshape(1, -1), customers]),
            }
        
        # 确保scores包含所需的键
        if 'truck_scores' not in scores or 'drone_scores' not in scores:
            print("⚠️  警告: scores缺少必要的键，返回空解")
            return {
                'truck_path': [0, 0],
                'drone_paths': [[] for _ in range(self.config['K'])],
                'coords_2d': np.vstack([depot.reshape(1, -1), customers])[:, :2],
                'coords_3d': np.vstack([depot.reshape(1, -1), customers]),
            }
        
        # 获取分数
        truck_scores = scores['truck_scores'].detach().cpu().numpy()
        drone_scores_list = [
            scores['drone_scores'][k].detach().cpu().numpy()
            for k in range(self.config['K'])
        ]
        
        # 构建坐标
        all_coords = np.vstack([depot.reshape(1, -1), customers])
        all_coords_2d = all_coords[:, :2]  # 2D坐标（用于车辆）
        all_coords_3d = all_coords  # 3D坐标（用于无人机）
        all_demands = np.concatenate([[0], demands])  # 包括depot的需求（为0）
        
        solution = {
            'truck_path': [0],  # 从depot开始
            'drone_paths': [[] for _ in range(self.config['K'])],
            'coords_2d': all_coords_2d,
            'coords_3d': all_coords_3d,
        }
        
        # 车辆路径（访问所有2D顾客）
        truck_indices = [idx + 1 for idx in classification['truck_indices']]
        visited_truck = set([0])  # depot已访问
        current_load = 0.0
        truck_capacity = instance['truck_config']['capacity']
        
        # 访问所有2D顾客
        unvisited_truck = set(truck_indices)
        while len(unvisited_truck) > 0:
            best_node = None
            best_score = -np.inf
            
            # 选择分数最高且满足容量约束的顾客
            for idx in unvisited_truck:
                if current_load + all_demands[idx] <= truck_capacity:
                    if truck_scores[idx] > best_score:
                        best_score = truck_scores[idx]
                        best_node = idx
            
            if best_node is not None:
                solution['truck_path'].append(best_node)
                visited_truck.add(best_node)
                unvisited_truck.remove(best_node)
                current_load += all_demands[best_node]
            else:
                # 如果无法继续（容量不足），返回depot重新装货
                if len(unvisited_truck) > 0:
                    solution['truck_path'].append(0)  # 返回depot
                    current_load = 0.0  # 重新装货
                else:
                    break
        
        # 返回depot
        if solution['truck_path'][-1] != 0:
            solution['truck_path'].append(0)
        
        # 无人机路径（访问所有3D顾客，支持多顾客路径）
        # 重要修改：无人机从车辆路径上的2D顾客位置发射，并返回车辆路径上的2D顾客位置
        drone_indices = [idx + 1 for idx in classification['drone_indices']]
        visited_drone = set()  # 已访问的3D顾客
        drone_capacities = instance['drone_config']['capacities']
        drone_max_ranges = instance['drone_config']['max_ranges']
        drone_velocities = instance['drone_config']['velocities']
        
        # 获取车辆路径上的2D顾客节点（不包括depot，但包括depot作为备选）
        truck_path_2d_nodes = [node for node in solution['truck_path'] if node in truck_indices or node == 0]
        
        # 计算车辆到达每个节点的时间（用于时间协调）
        truck_velocity = instance['truck_config']['velocity']
        truck_arrival_times = self.calculate_truck_arrival_times(
            solution['truck_path'], all_coords_2d, truck_velocity
        )
        
        # 为每架无人机分配3D顾客
        unvisited_drone = set(drone_indices)
        
        # 改进的分配策略：强制平衡分配，确保多架无人机都被使用
        # 第一阶段：为每架无人机至少分配一个顾客（轮询分配）
        n_drones = self.config['K']
        n_3d_customers = len(drone_indices)
        
        # 计算每架无人机应该分配的顾客数（尽量平均）
        customers_per_drone = n_3d_customers // n_drones
        remainder = n_3d_customers % n_drones
        
        # 存储每架无人机的发射点和收集点
        drone_launch_nodes = {}  # {k: launch_node}
        drone_recovery_nodes = {}  # {k: recovery_node}
        
        for k in range(n_drones):
            if len(unvisited_drone) == 0:
                break
            
            # 优化发射点选择：为每个3D顾客选择距离最近的2D顾客作为发射点
            # 策略：对于未访问的3D顾客，选择车辆路径上距离最近的2D顾客作为发射点
            best_launch_node = None
            min_avg_distance = np.inf
            
            # 获取车辆路径上的所有2D顾客节点（不包括depot）
            truck_2d_only = [node for node in solution['truck_path'] if node > 0 and node in truck_indices]
            
            if len(truck_2d_only) > 0:
                # 计算每个2D顾客到所有未访问3D顾客的平均距离
                for truck_node in truck_2d_only:
                    truck_pos_2d = all_coords_2d[truck_node]
                    truck_pos_3d = np.array([truck_pos_2d[0], truck_pos_2d[1], 0.0])
                    
                    # 计算到所有未访问3D顾客的平均距离
                    total_dist = 0.0
                    count = 0
                    for drone_idx in unvisited_drone:
                        drone_customer_pos = all_coords_3d[drone_idx]
                        dist = np.linalg.norm(drone_customer_pos - truck_pos_3d)
                        total_dist += dist
                        count += 1
                    
                    if count > 0:
                        avg_distance = total_dist / count
                        if avg_distance < min_avg_distance:
                            min_avg_distance = avg_distance
                            best_launch_node = truck_node
            else:
                # 如果没有2D顾客，使用depot作为备选
                best_launch_node = 0
            
            drone_launch_nodes[k] = best_launch_node
            launch_pos = all_coords_2d[best_launch_node] if best_launch_node > 0 else all_coords_3d[0]
            
            drone_path = [best_launch_node]  # 从车辆路径上的发射点开始
            current_load = 0.0
            current_range = 0.0
            last_pos = all_coords_3d[best_launch_node] if best_launch_node > 0 else all_coords_3d[0]
            
            # 计算这架无人机应该分配的顾客数
            target_customers = customers_per_drone + (1 if k < remainder else 0)
            assigned_count = 0
            
            # 为这架无人机分配目标数量的顾客
            while assigned_count < target_customers and len(unvisited_drone) > 0:
                best_node = None
                best_score = -np.inf
                
                for idx in unvisited_drone:
                    # 检查容量约束
                    if current_load + all_demands[idx] > drone_capacities[k]:
                        continue
                    
                    # 计算到该顾客的距离
                    customer_pos = all_coords_3d[idx]
                    dist_to_customer = np.linalg.norm(customer_pos - last_pos)
                    
                    # 计算从顾客到收集点的距离（不是depot，而是车辆路径上的收集点）
                    recovery_node = drone_recovery_nodes.get(k, best_recovery_node if 'best_recovery_node' in locals() else 0)
                    recovery_pos = all_coords_2d[recovery_node] if recovery_node > 0 else all_coords_3d[0]
                    # 将2D收集点位置转换为3D（z=0）
                    recovery_pos_3d = np.array([recovery_pos[0], recovery_pos[1], 0.0]) if recovery_node > 0 else all_coords_3d[0]
                    dist_back_to_recovery = np.linalg.norm(customer_pos - recovery_pos_3d)
                    total_dist = current_range + dist_to_customer + dist_back_to_recovery
                    
                    # 检查距离约束
                    if total_dist > drone_max_ranges[k]:
                        continue
                    
                    # 根据无人机特性调整分数
                    base_score = drone_scores_list[k][idx]
                    
                    # 快速无人机（速度>=2.0）：优先分配远距离顾客
                    if drone_velocities[k] >= 2.0:
                        adapt_score = base_score * (1.0 + dist_to_customer * 0.1)
                    # 重型无人机（容量>=15.0）：优先分配大需求顾客
                    elif drone_capacities[k] >= 15.0:
                        adapt_score = base_score * (1.0 + all_demands[idx] * 0.05)
                    # 标准无人机：平衡分配
                    else:
                        adapt_score = base_score
                    
                    if adapt_score > best_score:
                        best_score = adapt_score
                        best_node = idx
                
                if best_node is not None:
                    drone_path.append(best_node)
                    visited_drone.add(best_node)
                    unvisited_drone.remove(best_node)
                    current_load += all_demands[best_node]
                    customer_pos = all_coords_3d[best_node]
                    current_range += np.linalg.norm(customer_pos - last_pos)
                    last_pos = customer_pos
                    assigned_count += 1
                else:
                    # 如果找不到满足约束的顾客，尝试放宽约束
                    # 选择最接近约束的顾客
                    best_node = None
                    best_penalty = np.inf
                    
                    for idx in unvisited_drone:
                        customer_pos = all_coords_3d[idx]
                        dist_to_customer = np.linalg.norm(customer_pos - last_pos)
                        # 计算到收集点的距离
                        recovery_node = drone_recovery_nodes.get(k, best_recovery_node if 'best_recovery_node' in locals() else 0)
                        recovery_pos = all_coords_2d[recovery_node] if recovery_node > 0 else all_coords_3d[0]
                        recovery_pos_3d = np.array([recovery_pos[0], recovery_pos[1], 0.0]) if recovery_node > 0 else all_coords_3d[0]
                        dist_back_to_recovery = np.linalg.norm(customer_pos - recovery_pos_3d)
                        total_dist = current_range + dist_to_customer + dist_back_to_recovery
                        
                        # 计算违反约束的惩罚
                        capacity_penalty = max(0, current_load + all_demands[idx] - drone_capacities[k])
                        range_penalty = max(0, total_dist - drone_max_ranges[k])
                        total_penalty = capacity_penalty * 10 + range_penalty
                        
                        if total_penalty < best_penalty:
                            best_penalty = total_penalty
                            best_node = idx
                    
                    if best_node is not None:
                        drone_path.append(best_node)
                        visited_drone.add(best_node)
                        unvisited_drone.remove(best_node)
                        current_load += all_demands[best_node]
                        customer_pos = all_coords_3d[best_node]
                        current_range += np.linalg.norm(customer_pos - last_pos)
                        last_pos = customer_pos
                        assigned_count += 1
                    else:
                        break
            
            # 优化收集点选择：根据无人机完成时间动态选择收集点
            # 策略：选择车辆路径上发射点之后，且车辆到达时间 >= 无人机完成时间的2D顾客作为收集点
            best_recovery_node = None
            
            # 找到发射点在车辆路径中的位置
            launch_idx_in_truck_path = -1
            for i, node in enumerate(solution['truck_path']):
                if node == best_launch_node:
                    launch_idx_in_truck_path = i
                    break
            
            # 计算无人机完成配送的时间（临时路径，用于估算）
            temp_drone_path = drone_path.copy()
            if len(temp_drone_path) > 1:
                # 临时添加一个收集点候选，用于计算时间
                # 先使用发射点之后的下一个2D顾客作为临时收集点
                temp_recovery = None
                for i in range(launch_idx_in_truck_path + 1, len(solution['truck_path'])):
                    node = solution['truck_path'][i]
                    if node > 0 and node in truck_indices:
                        temp_recovery = node
                        break
                if temp_recovery is None:
                    temp_recovery = solution['truck_path'][-1]  # 使用最后一个节点
                
                temp_drone_path.append(temp_recovery)
                estimated_drone_time = self.calculate_drone_completion_time(
                    temp_drone_path, all_coords_3d, drone_velocities[k], best_launch_node
                )
            else:
                estimated_drone_time = 0.0
            
            # 计算发射时间（车辆到达发射点的时间）
            launch_time = truck_arrival_times.get(best_launch_node, 0.0)
            drone_completion_time = launch_time + estimated_drone_time
            
            # 选择收集点：车辆到达时间 >= 无人机完成时间
            best_recovery_node = None
            min_wait_time = np.inf
            
            if launch_idx_in_truck_path >= 0:
                # 从发射点之后开始查找
                for i in range(launch_idx_in_truck_path + 1, len(solution['truck_path'])):
                    node = solution['truck_path'][i]
                    if node > 0 and node in truck_indices:  # 是2D顾客
                        truck_arrival = truck_arrival_times.get(node, float('inf'))
                        if truck_arrival >= drone_completion_time:
                            # 找到满足时间约束的收集点
                            wait_time = truck_arrival - drone_completion_time
                            if wait_time < min_wait_time:
                                min_wait_time = wait_time
                                best_recovery_node = node
                    elif node == 0:  # 如果到达depot
                        truck_arrival = truck_arrival_times.get(node, float('inf'))
                        if truck_arrival >= drone_completion_time:
                            wait_time = truck_arrival - drone_completion_time
                            if wait_time < min_wait_time:
                                min_wait_time = wait_time
                                best_recovery_node = 0
            
            # 如果没有找到满足时间约束的收集点，选择车辆路径上发射点之后的下一个2D顾客
            if best_recovery_node is None:
                for i in range(launch_idx_in_truck_path + 1, len(solution['truck_path'])):
                    node = solution['truck_path'][i]
                    if node > 0 and node in truck_indices:
                        best_recovery_node = node
                        break
                    elif node == 0:
                        best_recovery_node = 0
                        break
            
            # 如果仍然没有找到，使用车辆路径的最后一个节点
            if best_recovery_node is None:
                best_recovery_node = solution['truck_path'][-1]
            
            drone_recovery_nodes[k] = best_recovery_node
            
            # 返回车辆路径上的收集点（不是depot，除非收集点就是depot）
            drone_path.append(best_recovery_node)
            solution['drone_paths'][k] = drone_path
        
        # 第二阶段：如果还有未访问的3D顾客，强制分配（确保所有顾客都被访问）
        if len(unvisited_drone) > 0:
            # 按分数对所有未访问的顾客排序
            unvisited_list = sorted(
                unvisited_drone,
                key=lambda idx: max(drone_scores_list[k][idx] for k in range(self.config['K'])),
                reverse=True
            )
            
            for idx in unvisited_list:
                # 找到最合适的无人机（容量剩余最多或距离最近）
                best_drone = None
                best_metric = -np.inf
                
                for k in range(self.config['K']):
                    # 计算当前路径的负载和距离
                    current_path = solution['drone_paths'][k]
                    if len(current_path) <= 1:  # 只有depot
                        path_load = 0.0
                        path_range = 0.0
                        last_pos_k = all_coords_3d[0]
                    else:
                        # 计算当前路径的负载和距离（排除最后的depot）
                        path_nodes = current_path[:-1]  # 排除最后的depot
                        path_load = sum(all_demands[n] for n in path_nodes if n > 0)
                        path_range = 0.0
                        # 从发射点开始计算
                        launch_node_k = path_nodes[0] if len(path_nodes) > 0 else drone_launch_nodes.get(k, solution['truck_path'][1] if len(solution['truck_path']) > 1 else 0)
                        last_pos_k = all_coords_3d[launch_node_k] if launch_node_k > 0 else all_coords_3d[0]
                        for i in range(1, len(path_nodes)):
                            if path_nodes[i] > 0:
                                path_range += np.linalg.norm(
                                    all_coords_3d[path_nodes[i]] - last_pos_k
                                )
                                last_pos_k = all_coords_3d[path_nodes[i]]
                    
                    # 检查是否可以添加（即使可能违反约束）
                    customer_pos = all_coords_3d[idx]
                    dist_to_customer = np.linalg.norm(customer_pos - last_pos_k)
                    # 计算到收集点的距离
                    recovery_node = drone_recovery_nodes.get(k, solution['truck_path'][-1] if len(solution['truck_path']) > 1 else 0)
                    recovery_pos = all_coords_2d[recovery_node] if recovery_node > 0 else all_coords_3d[0]
                    recovery_pos_3d = np.array([recovery_pos[0], recovery_pos[1], 0.0]) if recovery_node > 0 else all_coords_3d[0]
                    dist_back = np.linalg.norm(customer_pos - recovery_pos_3d)
                    new_total_range = path_range + dist_to_customer + dist_back
                    new_load = path_load + all_demands[idx]
                    
                    # 选择剩余容量最大的无人机（优先），如果容量相同，选择距离最近的
                    capacity_remaining = drone_capacities[k] - new_load
                    range_penalty = max(0, new_total_range - drone_max_ranges[k])
                    
                    # 综合指标：剩余容量 - 距离惩罚
                    metric = capacity_remaining - range_penalty * 10
                    
                    if metric > best_metric:
                        best_metric = metric
                        best_drone = k
                
                # 分配给最合适的无人机
                if best_drone is not None:
                    k = best_drone
                    if len(solution['drone_paths'][k]) > 1:
                        # 插入到返回收集点之前
                        recovery_node = drone_recovery_nodes.get(k, solution['truck_path'][-1] if len(solution['truck_path']) > 1 else 0)
                        # 找到收集点在路径中的位置
                        recovery_idx = -1
                        for i, node in enumerate(solution['drone_paths'][k]):
                            if node == recovery_node:
                                recovery_idx = i
                                break
                        if recovery_idx > 0:
                            solution['drone_paths'][k].insert(recovery_idx, idx)
                        else:
                            solution['drone_paths'][k].insert(-1, idx)
                    else:
                        # 如果路径为空，创建新路径：发射点 → 顾客 → 收集点
                        launch_node = drone_launch_nodes.get(k, solution['truck_path'][1] if len(solution['truck_path']) > 1 else 0)
                        recovery_node = drone_recovery_nodes.get(k, solution['truck_path'][-1] if len(solution['truck_path']) > 1 else 0)
                        solution['drone_paths'][k] = [launch_node, idx, recovery_node]
                    visited_drone.add(idx)
                    unvisited_drone.remove(idx)
        
        # 添加发射点和收集点信息到solution
        solution['drone_launch_nodes'] = drone_launch_nodes
        solution['drone_recovery_nodes'] = drone_recovery_nodes
        
        return solution

