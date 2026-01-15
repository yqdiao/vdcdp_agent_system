"""
Flask Web应用 - 可视化界面
功能：提供Web界面进行实时训练监控和3D可视化
"""

from flask import Flask, render_template, jsonify, request, send_file
import sys
import os
import json
import numpy as np
import threading
import time
import socket

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import *
from data_generator import VDCDPDataGenerator
from models import VDCDPAgent
from trainer import VDCDPTrainer
from utils import get_device

app = Flask(__name__)
app.config['SECRET_KEY'] = 'vdcdp_agent_visualization'

# 添加CORS支持（如果需要）
@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response

# 全局变量
training_status = {
    'is_training': False,
    'current_epoch': 0,
    'total_epochs': 0,
    'loss_history': [],
    'reward_history': [],
    'value_history': [],
    'objective_history': [],  # 目标函数历史（总距离 + 惩罚）
    'current_solution': None,
    'current_instance': None,
    'message': 'Ready to start training...'
}

model = None
trainer = None
data_gen = None
device = None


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


def train_model_async(config_dict):
    """异步训练模型"""
    global training_status, model, trainer, data_gen, device
    
    try:
        print(f"\n{'='*60}")
        print("开始异步训练...")
        print(f"配置: {config_dict}")
        print(f"线程: {threading.current_thread().name}")
        print(f"{'='*60}\n")
        
        # 立即更新状态
        training_status['is_training'] = True
        training_status['message'] = 'Initializing...'
        training_status['current_epoch'] = 0
        training_status['total_epochs'] = 0
        print(f"✅ 训练状态已更新: is_training={training_status['is_training']}")
        
        # 初始化
        device = get_device()
        print(f"✅ 设备: {device}")
        config = load_config()
        print(f"✅ 配置加载完成")
        
        # 更新配置
        if 'num_epochs' in config_dict:
            config['num_epochs'] = int(config_dict['num_epochs'])
        if 'batch_size' in config_dict:
            config['batch_size'] = int(config_dict['batch_size'])
        if 'n_customers' in config_dict:
            config['n_customers'] = int(config_dict['n_customers'])
        
        training_status['total_epochs'] = config['num_epochs']
        training_status['loss_history'] = []
        training_status['reward_history'] = []
        training_status['value_history'] = []
        training_status['objective_history'] = []  # 目标函数历史
        
        # 数据生成器
        data_gen = VDCDPDataGenerator(config)
        training_status['message'] = 'Data generator created'
        
        # 模型
        model = VDCDPAgent(config).to(device)
        training_status['message'] = f'Model created ({sum(p.numel() for p in model.parameters()):,} parameters)'
        
        # 训练器
        trainer = VDCDPTrainer(model, config, device)
        training_status['message'] = 'Trainer initialized'
        
        # 训练循环
        print(f"\n开始训练循环 ({config['num_epochs']} epochs)...")
        for epoch in range(config['num_epochs']):
            training_status['current_epoch'] = epoch + 1
            training_status['message'] = f'Training epoch {epoch + 1}/{config["num_epochs"]}...'
            
            if (epoch + 1) % 5 == 0:
                print(f"Epoch {epoch + 1}/{config['num_epochs']}: {training_status['message']}")
            
            epoch_losses = []
            epoch_rewards = []
            epoch_values = []
            epoch_objectives = []  # 目标函数值（总距离 + 惩罚）
            
            for batch_idx in range(config['batch_size']):
                instance = data_gen.generate_instance()
                loss, reward = trainer.train_step(instance)
                epoch_losses.append(loss)
                epoch_rewards.append(reward)
                
                # 计算目标函数值：目标函数 = -reward（因为reward = -(total_dist + penalty)）
                objective = -float(reward)  # 目标函数 = 总距离 + 惩罚
                epoch_objectives.append(objective)
                
                # 记录当前批次的价值估计（Actor-Critic 中的 V(s)）
                if hasattr(trainer, 'last_value') and trainer.last_value is not None:
                    epoch_values.append(float(trainer.last_value))
                else:
                    epoch_values.append(float(reward))
            
            avg_loss = np.mean(epoch_losses)
            avg_reward = np.mean(epoch_rewards)
            avg_value = np.mean(epoch_values) if len(epoch_values) > 0 else avg_reward
            avg_objective = np.mean(epoch_objectives)  # 平均目标函数值
            
            training_status['loss_history'].append(float(avg_loss))
            training_status['reward_history'].append(float(avg_reward))
            training_status['value_history'].append(float(avg_value))
            training_status['objective_history'].append(float(avg_objective))  # 存储目标函数值
            
            # 每10个epoch生成一个测试实例
            if (epoch + 1) % 10 == 0 or epoch == config['num_epochs'] - 1:
                test_instance = data_gen.generate_instance()
                model.eval()
                import torch
                with torch.no_grad():
                    # 兼容 (scores, h_encoded) 或 (scores, h_encoded, value) 返回形式
                    model_outputs = model(test_instance)
                    if isinstance(model_outputs, (list, tuple)) and len(model_outputs) == 3:
                        scores, h_encoded, _ = model_outputs
                    else:
                        scores, h_encoded = model_outputs
                    solution = trainer.greedy_decode(scores, test_instance)
                
                training_status['current_instance'] = instance_to_dict(test_instance)
                training_status['current_solution'] = solution_to_dict(solution, test_instance)
                training_status['message'] = f'Epoch {epoch + 1}/{config["num_epochs"]} completed'
                print(f"✅ Epoch {epoch + 1} 完成，已更新可视化")
            
            time.sleep(0.1)  # 短暂延迟以便前端更新
        
        training_status['message'] = 'Training completed!'
        training_status['is_training'] = False
        
    except Exception as e:
        error_msg = f'Error: {str(e)}'
        print(f"\n❌ 训练出错: {error_msg}")
        training_status['message'] = error_msg
        training_status['is_training'] = False
        import traceback
        traceback.print_exc()
        print(f"{'='*60}\n")


def instance_to_dict(instance):
    """将实例转换为字典（可JSON序列化）"""
    result = {
        'depot': instance['depot'].tolist() if isinstance(instance['depot'], np.ndarray) else instance['depot'],
        'customers': instance['customers'].tolist() if isinstance(instance['customers'], np.ndarray) else instance['customers'],
        'demands': instance['demands'].tolist() if isinstance(instance['demands'], np.ndarray) else instance['demands'],
        'classification': {
            'truck_indices': instance['classification']['truck_indices'],
            'drone_indices': instance['classification']['drone_indices'],
            'truck_coords': instance['classification']['truck_coords'].tolist() if isinstance(instance['classification']['truck_coords'], np.ndarray) else instance['classification']['truck_coords'],
            'drone_coords': instance['classification']['drone_coords'].tolist() if isinstance(instance['classification']['drone_coords'], np.ndarray) else instance['classification']['drone_coords'],
            'truck_demands': instance['classification']['truck_demands'].tolist() if isinstance(instance['classification']['truck_demands'], np.ndarray) else instance['classification']['truck_demands'],
            'drone_demands': instance['classification']['drone_demands'].tolist() if isinstance(instance['classification']['drone_demands'], np.ndarray) else instance['classification']['drone_demands'],
        }
    }
    
    # 添加无人机配置信息
    if 'drone_config' in instance:
        result['drone_config'] = {
            'K': instance['drone_config'].get('K', 3),
            'names': instance['drone_config'].get('names', []),
            'velocities': instance['drone_config'].get('velocities', []).tolist() if isinstance(instance['drone_config'].get('velocities'), np.ndarray) else instance['drone_config'].get('velocities', []),
            'capacities': instance['drone_config'].get('capacities', []).tolist() if isinstance(instance['drone_config'].get('capacities'), np.ndarray) else instance['drone_config'].get('capacities', []),
            'max_ranges': instance['drone_config'].get('max_ranges', []).tolist() if isinstance(instance['drone_config'].get('max_ranges'), np.ndarray) else instance['drone_config'].get('max_ranges', []),
        }
    
    return result


def solution_to_dict(solution, instance):
    """将解决方案转换为字典（包含约束检查）"""
    # 约束检查
    constraint_info = {
        'is_valid': True,
        'visited_count': 0,
        'missing_count': 0,
        'duplicate_count': 0,
        'missing_customers': [],
        'duplicate_customers': []
    }
    
    # 如果有trainer，进行约束检查
    if trainer is not None:
        try:
            is_valid, visited_customers, missing_customers, duplicate_customers, constraint_details = trainer.check_constraints(solution, instance)
            constraint_info = {
                'is_valid': is_valid,
                'visited_count': len(visited_customers),
                'missing_count': len(missing_customers),
                'duplicate_count': len(duplicate_customers),
                'missing_customers': list(missing_customers)[:20],  # 限制数量
                'duplicate_customers': list(duplicate_customers)[:20]
            }
        except Exception as e:
            print(f"Warning: Constraint check failed: {e}")
    
    # 获取无人机名称
    drone_names = []
    if instance and 'drone_config' in instance:
        drone_names = instance['drone_config'].get('names', [])
    
    return {
        'truck_path': solution.get('truck_path', []),
        'drone_paths': solution.get('drone_paths', []),
        'coords_2d': solution.get('coords_2d', []).tolist() if isinstance(solution.get('coords_2d'), np.ndarray) else solution.get('coords_2d', []),
        'coords_3d': solution.get('coords_3d', []).tolist() if isinstance(solution.get('coords_3d'), np.ndarray) else solution.get('coords_3d', []),
        'constraints': constraint_info,
        'drone_names': drone_names
    }


@app.route('/')
def index():
    """主页"""
    return render_template('index.html')


@app.route('/diagnostics')
def diagnostics():
    """诊断页面"""
    try:
        # 获取文件路径
        current_dir = os.path.dirname(os.path.abspath(__file__))
        diagnostics_path = os.path.join(current_dir, '诊断工具.html')
        
        # 调试信息
        print(f"[诊断工具] 当前目录: {current_dir}")
        print(f"[诊断工具] 文件路径: {diagnostics_path}")
        print(f"[诊断工具] 文件存在: {os.path.exists(diagnostics_path)}")
        
        if os.path.exists(diagnostics_path):
            # 读取文件内容
            with open(diagnostics_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return content, 200, {'Content-Type': 'text/html; charset=utf-8'}
        else:
            # 文件不存在，返回错误信息
            error_html = f"""
            <!DOCTYPE html>
            <html lang="zh-CN">
            <head>
                <meta charset="UTF-8">
                <title>诊断工具 - 文件未找到</title>
            </head>
            <body>
                <h1>诊断工具文件未找到</h1>
                <p><strong>文件路径:</strong> {diagnostics_path}</p>
                <p><strong>当前目录:</strong> {current_dir}</p>
                <p><strong>目录中的HTML文件:</strong></p>
                <ul>
            """
            try:
                html_files = [f for f in os.listdir(current_dir) if f.endswith('.html')]
                for f in html_files:
                    error_html += f"<li>{f}</li>"
            except:
                error_html += "<li>无法列出文件</li>"
            error_html += """
                </ul>
                <p><a href="/">返回主页</a> | <a href="/test">测试页面</a></p>
            </body>
            </html>
            """
            return error_html, 404
    except Exception as e:
        import traceback
        error_html = f"""
        <!DOCTYPE html>
        <html lang="zh-CN">
        <head>
            <meta charset="UTF-8">
            <title>诊断工具 - 错误</title>
        </head>
        <body>
            <h1>诊断工具加载错误</h1>
            <pre>{str(e)}\n\n{traceback.format_exc()}</pre>
            <p><a href="/">返回主页</a></p>
        </body>
        </html>
        """
        return error_html, 500


@app.route('/test')
def test_page():
    """测试页面"""
    test_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '测试页面.html')
    if os.path.exists(test_path):
        return send_file(test_path)
    else:
        return f"测试页面文件不存在: {test_path}", 404


@app.route('/debug')
def debug_page():
    """调试工具页面"""
    try:
        debug_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '调试工具.html')
        if os.path.exists(debug_path):
            with open(debug_path, 'r', encoding='utf-8') as f:
                return f.read()
        else:
            return "调试工具文件不存在", 404
    except Exception as e:
        import traceback
        return f"错误: {str(e)}\n\n{traceback.format_exc()}", 500


@app.route('/api/status')
def get_status():
    """获取训练状态"""
    return jsonify(training_status)


@app.route('/api/start_training', methods=['POST'])
def start_training():
    """开始训练"""
    global training_status
    
    try:
        if training_status['is_training']:
            return jsonify({'error': 'Training already in progress'}), 400
        
        config_dict = request.json or {}
        print(f"\n{'='*60}")
        print(f"收到训练请求: {config_dict}")
        print(f"{'='*60}\n")
        
        # 重置状态
        training_status['is_training'] = False
        training_status['current_epoch'] = 0
        training_status['total_epochs'] = 0
        training_status['loss_history'] = []
        training_status['reward_history'] = []
        training_status['value_history'] = []
        training_status['current_solution'] = None
        training_status['current_instance'] = None
        training_status['message'] = 'Starting training...'
        
        # 在新线程中启动训练
        thread = threading.Thread(target=train_model_async, args=(config_dict,), name='TrainingThread')
        thread.daemon = True
        thread.start()
        
        print(f"✅ 训练线程已启动: {thread.name}, 线程ID: {thread.ident}")
        
        # 等待一小段时间确保线程启动并更新状态
        time.sleep(0.2)
        
        # 检查线程是否还在运行
        if thread.is_alive():
            print(f"✅ 训练线程运行正常")
        else:
            print(f"⚠️  警告: 训练线程可能已结束")
        
        # 返回状态信息
        return jsonify({
            'message': 'Training started',
            'status': {
                'is_training': training_status['is_training'],
                'current_epoch': training_status['current_epoch'],
                'total_epochs': training_status['total_epochs'],
                'message': training_status['message']
            }
        })
    except Exception as e:
        print(f"启动训练时出错: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/export_image', methods=['POST'])
def export_image():
    """导出高清3D可视化图片"""
    try:
        data = request.json
        instance = data.get('instance')
        solution = data.get('solution')
        
        if not instance or not solution:
            return jsonify({'error': 'Missing instance or solution data'}), 400
        
        # 转换数据格式
        from utils import visualize_solution
        import tempfile
        import base64
        
        # 创建临时文件
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp_file:
            tmp_path = tmp_file.name
        
        # 转换instance格式
        instance_dict = {
            'depot': np.array(instance['depot']),
            'customers': np.array(instance['customers']),
            'demands': np.array(instance['demands']),
            'classification': instance['classification'],
            'truck_config': instance.get('truck_config', {}),
            'drone_config': instance.get('drone_config', {}),
            'n_customers': instance.get('n_customers', len(instance['customers']))
        }
        
        # 转换solution格式，如果coords缺失则重新生成
        depot = instance_dict['depot']
        customers = instance_dict['customers']
        
        # 检查并生成coords_2d和coords_3d
        coords_2d = solution.get('coords_2d', [])
        coords_3d = solution.get('coords_3d', [])
        
        # 如果coords是列表，转换为numpy数组
        if isinstance(coords_2d, list):
            if len(coords_2d) == 0:
                # 重新生成：depot + customers的2D坐标
                all_coords = np.vstack([depot.reshape(1, -1), customers])
                coords_2d = all_coords[:, :2]
            else:
                coords_2d = np.array(coords_2d)
        else:
            coords_2d = np.array(coords_2d)
        
        if isinstance(coords_3d, list):
            if len(coords_3d) == 0:
                # 重新生成：depot + customers的3D坐标
                all_coords = np.vstack([depot.reshape(1, -1), customers])
                coords_3d = all_coords
            else:
                coords_3d = np.array(coords_3d)
        else:
            coords_3d = np.array(coords_3d)
        
        solution_dict = {
            'truck_path': solution.get('truck_path', []),
            'drone_paths': solution.get('drone_paths', []),
            'coords_2d': coords_2d,
            'coords_3d': coords_3d
        }
        
        print(f"📷 导出图片: truck_path长度={len(solution_dict['truck_path'])}, drone_paths数量={len(solution_dict['drone_paths'])}")
        print(f"   coords_2d形状: {coords_2d.shape}, coords_3d形状: {coords_3d.shape}")
        
        # 生成高清图片（dpi=300，与主程序一致）
        visualize_solution(instance_dict, solution_dict, save_path=tmp_path)
        
        # 读取图片并转换为base64
        with open(tmp_path, 'rb') as f:
            image_data = f.read()
        image_base64 = base64.b64encode(image_data).decode('utf-8')
        
        # 删除临时文件
        os.unlink(tmp_path)
        
        return jsonify({
            'success': True,
            'image': f'data:image/png;base64,{image_base64}',
            'filename': 'vdcdp_solution_3d.png'
        })
        
    except Exception as e:
        import traceback
        error_msg = f"导出图片失败: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        return jsonify({'error': str(e), 'details': error_msg}), 500


@app.route('/api/generate_instance')
def generate_instance():
    """生成新的测试实例"""
    global data_gen, model, trainer
    
    if data_gen is None or model is None or trainer is None:
        # 初始化
        device = get_device()
        config = load_config()
        data_gen = VDCDPDataGenerator(config)
        model = VDCDPAgent(config).to(device)
        trainer = VDCDPTrainer(model, config, device)
    
    # 生成实例
    instance = data_gen.generate_instance()
    model.eval()
    import torch
    with torch.no_grad():
        # 兼容 (scores, h_encoded) 或 (scores, h_encoded, value) 返回形式
        model_outputs = model(instance)
        if isinstance(model_outputs, (list, tuple)) and len(model_outputs) == 3:
            scores, h_encoded, _ = model_outputs
        else:
            scores, h_encoded = model_outputs
        solution = trainer.greedy_decode(scores, instance)
    
    return jsonify({
        'instance': instance_to_dict(instance),
        'solution': solution_to_dict(solution, instance)
    })


@app.route('/api/config')
def get_config():
    """获取配置"""
    config = load_config()
    return jsonify({
        'n_customers': config['n_customers'],
        'num_epochs': config['num_epochs'],
        'batch_size': config['batch_size'],
        'K': config['K'],
        'drone_types': config['drone_types'],
    })


if __name__ == '__main__':
    """
    固定使用 5005 端口启动 Web 服务。
    之后请始终使用 http://localhost:5005 访问页面。
    """
    port = 5005
    
    print("\n" + "="*80)
    print("车辆-异质无人机协同配送系统 - Web可视化界面")
    print("="*80)
    print(f"\n✅ 服务器启动成功!")
    print(f"📱 访问地址: http://localhost:{port}")
    print(f"🌐 局域网访问: http://0.0.0.0:{port}")
    print("\n💡 提示: 端口已固定为 5005，如被占用请先关闭占用该端口的程序。")
    print("\n按 Ctrl+C 停止服务器\n")
    
    # 关闭 reloader，避免多进程导致端口混乱
    import warnings
    warnings.filterwarnings("ignore", message=".*development server.*")
    app.run(debug=True, host='0.0.0.0', port=port, use_reloader=False)

