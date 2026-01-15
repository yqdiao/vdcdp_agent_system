"""
模型定义 - Models
功能：定义GNN编码器、Transformer编码器、注意力解码器和完整Agent模型
支持2D/3D混合顾客的编码
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np


class GNNEncoder3D(nn.Module):
    """GNN编码器 - 提取混合2D/3D空间结构特征"""
    
    def __init__(self, input_dim=6, hidden_dim=128, num_layers=3, num_heads=4):
        super().__init__()
        self.num_layers = num_layers
        self.hidden_dim = hidden_dim
        
        # 输入投影
        self.input_proj = nn.Linear(input_dim, hidden_dim)
        
        # GAT层（使用MultiheadAttention模拟）
        self.gat_layers = nn.ModuleList([
            nn.MultiheadAttention(hidden_dim, num_heads, batch_first=True)
            for _ in range(num_layers)
        ])
        self.layer_norms = nn.ModuleList([
            nn.LayerNorm(hidden_dim) for _ in range(num_layers)
        ])
        self.ffns = nn.ModuleList([
            nn.Sequential(
                nn.Linear(hidden_dim, hidden_dim * 2),
                nn.ReLU(),
                nn.Linear(hidden_dim * 2, hidden_dim)
            ) for _ in range(num_layers)
        ])
    
    def forward(self, node_features, coords):
        """
        Args:
            node_features: [n+1, input_dim] 节点特征
            coords: [n+1, 3] 坐标（2D顾客z=0，3D顾客z>0）
        """
        # 投影
        h = self.input_proj(node_features)  # [n+1, hidden_dim]
        h = h.unsqueeze(0)  # [1, n+1, hidden_dim]
        
        # GAT层
        for i in range(self.num_layers):
            # 自注意力
            attn_out, _ = self.gat_layers[i](h, h, h)
            h = self.layer_norms[i](h + attn_out)
            
            # FFN
            ffn_out = self.ffns[i](h)
            h = self.layer_norms[i](h + ffn_out)
        
        return h.squeeze(0)  # [n+1, hidden_dim]


class TransformerEncoder(nn.Module):
    """Transformer编码器 - 全局特征提取"""
    
    def __init__(self, d_model=128, nhead=8, num_layers=3, dim_feedforward=512):
        super().__init__()
        self.num_layers = num_layers
        
        self.layers = nn.ModuleList([
            nn.TransformerEncoderLayer(
                d_model=d_model,
                nhead=nhead,
                dim_feedforward=dim_feedforward,
                batch_first=True
            ) for _ in range(num_layers)
        ])
    
    def forward(self, x):
        """
        Args:
            x: [batch, n+1, d_model]
        """
        for layer in self.layers:
            x = layer(x)
        return x


class AttentionDecoder(nn.Module):
    """注意力解码器 - 生成配送序列（区分2D/3D顾客）"""
    
    def __init__(self, d_model=128, nhead=8, K=3, demand_embed_dim=16):
        super().__init__()
        self.d_model = d_model
        self.K = K
        
        # 需求嵌入（双归一化策略）
        self.demand_embed_truck = nn.Linear(1, demand_embed_dim)
        self.demand_embed_drone = nn.ModuleList([
            nn.Linear(1, demand_embed_dim) for _ in range(K)
        ])
        
        # 无人机身份嵌入
        self.drone_id_embed = nn.Embedding(K, 8)
        
        # 注意力层
        self.attention = nn.MultiheadAttention(
            d_model, nhead, batch_first=True
        )
        
        # 输出投影（分别用于车辆和无人机）
        self.output_proj_truck = nn.Linear(d_model, 1)
        self.output_proj_drone = nn.Linear(d_model, 1)
    
    def forward(self, h_encoded, context, demands, C_truck, C_drone, 
                truck_mask, drone_mask):
        """
        Args:
            h_encoded: [n+1, d_model] 编码后的节点嵌入
            context: [d_model] 上下文向量
            demands: [n+1] 需求量
            C_truck: 车辆容量
            C_drone: [K] 无人机容量向量
            truck_mask: [n+1] bool，True表示2D顾客（车辆服务）
            drone_mask: [n+1] bool，True表示3D顾客（无人机服务）
        """
        # 双归一化需求
        delta_truck = demands / C_truck
        delta_drone = [demands / C_drone[k] for k in range(self.K)]
        
        # 计算每个节点的分数
        # 车辆节点分数
        truck_scores = self.output_proj_truck(h_encoded).squeeze(-1)  # [n+1]
        truck_scores = truck_scores * truck_mask.float()  # 只保留2D顾客
        
        # 无人机节点分数（每架无人机独立计算）
        drone_scores_list = []
        for k in range(self.K):
            scores_k = self.output_proj_drone(h_encoded).squeeze(-1)  # [n+1]
            scores_k = scores_k * drone_mask.float()  # 只保留3D顾客
            drone_scores_list.append(scores_k)
        
        return {
            'truck_scores': truck_scores,
            'drone_scores': drone_scores_list,
        }


class VDCDPAgent(nn.Module):
    """车辆-异质无人机协同配送Agent（支持2D/3D混合）"""
    
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.K = config['K']
        
        # GNN编码器
        self.gnn = GNNEncoder3D(
            input_dim=6,  # [x, y, z, delta, z_norm, |z-z0|]
            hidden_dim=config['d_model'],
            num_layers=config['gnn_num_layers'],
            num_heads=config['gnn_num_heads']
        )
        
        # Transformer编码器
        self.transformer = TransformerEncoder(
            d_model=config['d_model'],
            nhead=config['nhead'],
            num_layers=config['num_layers'],
            dim_feedforward=config['dim_feedforward']
        )
        
        # 解码器
        self.decoder = AttentionDecoder(
            d_model=config['d_model'],
            nhead=config['nhead'],
            K=self.K,
            demand_embed_dim=config['demand_embed_dim']
        )
        
        # 值函数头（Actor-Critic中的 Critic 部分）
        # 输入：图嵌入 h_graph ；输出：标量状态价值 V(s)
        self.value_head = nn.Sequential(
            nn.Linear(config['d_model'], config['d_model']),
            nn.ReLU(),
            nn.Linear(config['d_model'], 1)
        )
    
    def build_node_features(self, coords, demands, depot):
        """构建节点特征: [x, y, z, delta, z_norm, |z-z0|]"""
        n = len(coords)
        features = []
        
        for i in range(n):
            x, y, z = coords[i]
            delta = demands[i] if i > 0 else 0
            z_norm = z / 100.0  # 归一化高度
            z_diff = abs(z - depot[2])
            
            features.append([x, y, z, delta, z_norm, z_diff])
        
        return np.array(features)
    
    def forward(self, instance):
        """前向传播"""
        depot = instance['depot']
        customers = instance['customers']
        demands = instance['demands']
        classification = instance['classification']
        
        # 构建节点
        all_coords = np.vstack([depot.reshape(1, -1), customers])
        all_demands = np.concatenate([[0], demands])
        
        # 构建掩码（区分2D和3D顾客）
        truck_mask = np.zeros(len(all_coords), dtype=bool)
        drone_mask = np.zeros(len(all_coords), dtype=bool)
        
        truck_mask[0] = True  # depot由车辆访问
        truck_indices = [idx + 1 for idx in classification['truck_indices']]
        drone_indices = [idx + 1 for idx in classification['drone_indices']]
        
        truck_mask[truck_indices] = True
        drone_mask[drone_indices] = True
        
        # 节点特征
        node_features = self.build_node_features(
            all_coords, all_demands, depot
        )
        node_features = torch.FloatTensor(node_features).to(next(self.parameters()).device)
        truck_mask = torch.BoolTensor(truck_mask).to(node_features.device)
        drone_mask = torch.BoolTensor(drone_mask).to(node_features.device)
        
        # GNN编码
        h_gnn = self.gnn(node_features, all_coords)
        
        # Transformer编码
        h_encoded = self.transformer(h_gnn.unsqueeze(0)).squeeze(0)
        
        # 图嵌入（对所有节点取平均，得到全局状态表示）
        h_graph = h_encoded.mean(dim=0)
        
        # 解码（Actor：输出各节点的选择分数）
        context = h_graph
        scores = self.decoder(
            h_encoded,
            context,
            torch.FloatTensor(all_demands).to(node_features.device),
            instance['truck_config']['capacity'],
            torch.FloatTensor(instance['drone_config']['capacities']).to(node_features.device),
            truck_mask,
            drone_mask
        )
        
        # 值函数预测（Critic）：预测当前实例的价值 V(s)
        value = self.value_head(h_graph).squeeze(-1)  # 标量
        
        # 为保持兼容性，返回 (scores, h_encoded, value)
        return scores, h_encoded, value

