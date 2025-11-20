#!/bin/bash
# 天坛神内CRF自动抽取系统 - 快速开始脚本

echo "======================================"
echo "  天坛神内CRF自动抽取系统"
echo "======================================"
echo ""

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到Python3，请先安装Python 3.8+"
    exit 1
fi

echo "✓ Python版本: $(python3 --version)"
echo ""

# 检查依赖
echo "[1/4] 检查依赖..."
if ! python3 -c "import requests" &> /dev/null; then
    echo "  安装依赖包..."
    pip3 install -r requirements.txt
else
    echo "  ✓ 依赖已安装"
fi
echo ""

# 运行系统测试
echo "[2/4] 运行系统测试..."
cd src
python3 test_system.py
echo ""

# 列出可用患者
echo "[3/4] 检查数据..."
python3 -c "
from utils.data_loader import DataLoader
loader = DataLoader()
patients = loader.get_all_patients()
if patients:
    print(f'  找到 {len(patients)} 个患者:')
    for p in patients:
        images = loader.list_patient_images(p)
        print(f'    - {p} ({len(images)} 张图片)')
else:
    print('  警告: 未找到患者数据')
    print('  请将数据放入 datasets/raw/ 目录')
"
echo ""

# 提供使用提示
echo "[4/4] 使用提示"
echo "======================================"
echo ""
echo "处理单个患者:"
echo "  python3 main.py --patient 汪国义LGI1"
echo ""
echo "处理所有患者:"
echo "  python3 main.py --all"
echo ""
echo "查看详细帮助:"
echo "  python3 main.py --help"
echo ""
echo "更多文档:"
echo "  - USAGE.md - 详细使用说明"
echo "  - PROJECT_SUMMARY.md - 项目总结"
echo ""
echo "======================================"
echo "✓ 系统就绪！"
echo "======================================"

